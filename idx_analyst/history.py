"""Riwayat rekomendasi (SQLite) dan evaluasi hasil dengan aturan eksekusi yang sama seperti backtest."""
from __future__ import annotations

import sqlite3
from pathlib import Path

import pandas as pd

from .backtest import simulate_trade

SCHEMA = """
CREATE TABLE IF NOT EXISTS recommendations (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  run_date TEXT, session TEXT, code TEXT, data_as_of TEXT, decision TEXT, setup TEXT,
  last_price REAL, entry REAL, tp1 REAL, tp2 REAL, stop REAL, rr_tp2 REAL, score REAL, coverage_pct INTEGER,
  outcome TEXT, exit_reason TEXT, ret_pct REAL, r_multiple REAL, evaluated_at TEXT,
  UNIQUE(run_date, session, code)
);
"""


def connect(path: str) -> sqlite3.Connection:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path)
    con.executescript(SCHEMA)
    return con


def save_run(con, result: dict, session: str) -> int:
    n = 0
    for a in result["candidates"]:
        p = a.get("plan") or {}
        con.execute(
            "INSERT OR REPLACE INTO recommendations (run_date,session,code,data_as_of,decision,setup,last_price,entry,tp1,tp2,stop,rr_tp2,score,coverage_pct)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (result["as_of_run"], session, a["code"], a["as_of"], a["decision"], a["setup"], a["last"],
             p.get("entry"), p.get("tp1"), p.get("tp2"), p.get("stop"), p.get("rr_tp2"), a["score"]["score"], a["score"]["coverage_pct"]))
        n += 1
    con.commit()
    return n


def evaluate_pending(con, provider, cfg: dict, days: int = 500) -> list[dict]:
    rows = con.execute("SELECT id, code, data_as_of, entry, tp1, tp2, stop FROM recommendations "
                       "WHERE outcome IS NULL AND decision IN ('BUY','WAIT') AND entry IS NOT NULL").fetchall()
    done = []
    for rid, code, as_of, entry, tp1, tp2, stop in rows:
        d = provider.get_history(code, days)
        if d is None:
            continue
        idx = d.index.searchsorted(pd.Timestamp(as_of), side="right") - 1
        if idx < 0 or idx >= len(d) - 1:
            continue
        plan = {"entry": entry, "tp1": tp1, "tp2": tp2, "stop": stop}
        tr = simulate_trade(d, idx, plan, cfg)
        valid = cfg["backtest"]["entry_valid_days"]
        if tr is None:
            if len(d) - 1 >= idx + valid:
                con.execute("UPDATE recommendations SET outcome='not_filled', evaluated_at=date('now') WHERE id=?", (rid,))
                done.append({"code": code, "outcome": "not_filled"})
            continue
        still_open = tr["exit_reason"] == "end_of_data"
        if still_open:
            continue
        con.execute("UPDATE recommendations SET outcome='closed', exit_reason=?, ret_pct=?, r_multiple=?, evaluated_at=date('now') WHERE id=?",
                    (tr["exit_reason"], tr["ret_pct"], tr["r_multiple"], rid))
        done.append({"code": code, "outcome": tr["exit_reason"], "ret_pct": tr["ret_pct"], "r": tr["r_multiple"]})
    con.commit()
    return done


def summary(con) -> dict:
    df = pd.read_sql_query("SELECT * FROM recommendations WHERE outcome='closed'", con)
    if df.empty:
        return {"closed": 0}
    return {"closed": len(df), "win_rate_pct": round((df.ret_pct > 0).mean() * 100, 1),
            "avg_ret_pct": round(df.ret_pct.mean(), 2), "avg_r": round(df.r_multiple.mean(), 2)}
