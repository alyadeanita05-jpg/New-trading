"""CLI: python -m idx_analyst.cli <screen|monitor|backtest|evaluate|check-day> ..."""
from __future__ import annotations

import argparse
import json
import logging
import sys
from datetime import date
from pathlib import Path

from . import ai, history
from .calendar_idx import is_trading_day, now_wib
from .config import load_config
from .data import get_provider, load_foreign_flow, load_json_input
from .pipeline import run_screen
from .report import build_report

SESSIONS = {"premarket": "Pre-market (07.00 WIB)", "intraday": "Monitoring intraday (12.00 WIB)", "closing": "Analisis penutupan (16.30 WIB)"}


def _index(provider, cfg):
    try:
        return provider.get_history("^JKSE", cfg["data"]["history_days"])
    except Exception:  # noqa: BLE001
        return None


def cmd_screen(a, cfg):
    today = now_wib().date()
    if not a.force and not is_trading_day(today):
        print(f"{today} bukan hari bursa BEI; dilewati. (--force untuk memaksa)")
        return 0
    provider = get_provider(cfg)
    codes = [c.strip().upper() for c in a.codes.split(",")] if a.codes else None
    res = run_screen(cfg, codes, today, provider)
    inp = cfg["data"]
    narrative = None
    if not a.no_ai:
        try:
            narrative = ai.narrative(res, SESSIONS[a.session], cfg)
        except Exception as e:  # noqa: BLE001
            print(f"[peringatan] narasi AI gagal: {e}", file=sys.stderr)
    md = build_report(res, SESSIONS[a.session], cfg, _index(provider, cfg), load_json_input(inp["macro_file"]),
                      load_foreign_flow(inp["foreign_flow_file"]), narrative)
    out = Path(cfg["report"]["output_dir"])
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"{today.isoformat()}_{a.session}.md"
    path.write_text(md, encoding="utf-8")
    con = history.connect(cfg["history"]["db_path"])
    n = history.save_run(con, res, a.session)
    print(f"Laporan: {path} | kandidat tersimpan: {n} | error data: {len(res['errors'])}")
    return 0


def cmd_monitor(a, cfg):
    """Cek rekomendasi terakhir terhadap harga terbaru (data harian; bukan intraday)."""
    today = now_wib().date()
    if not a.force and not is_trading_day(today):
        print("Bukan hari bursa; dilewati.")
        return 0
    con = history.connect(cfg["history"]["db_path"])
    rows = con.execute("SELECT code, decision, entry, tp1, tp2, stop FROM recommendations WHERE run_date=(SELECT MAX(run_date) FROM recommendations) "
                       "AND decision IN ('BUY','WAIT') AND entry IS NOT NULL GROUP BY code").fetchall()
    provider, lines = get_provider(cfg), ["# Monitoring (data harian terbaru; bukan intraday)", ""]
    for code, dec, entry, tp1, tp2, stop in rows:
        d = provider.get_history(code, 60)
        if d is None:
            lines.append(f"- {code}: data tidak tersedia")
            continue
        px, hi, lo = float(d["close"].iloc[-1]), float(d["high"].iloc[-1]), float(d["low"].iloc[-1])
        st = "SL tersentuh: skenario batal" if lo <= stop else "TP2 tersentuh" if hi >= tp2 else "TP1 tersentuh" if hi >= tp1 else \
            "di zona entry" if lo <= entry <= hi else "menunggu"
        lines.append(f"- {code} [{dec}] harga {px:,.0f} ({d.index[-1].date()}) | entry {entry:,.0f} SL {stop:,.0f} TP1 {tp1:,.0f} TP2 {tp2:,.0f} -> {st}")
    out = Path(cfg["report"]["output_dir"])
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{today.isoformat()}_intraday.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))
    return 0


def cmd_evaluate(a, cfg):
    con = history.connect(cfg["history"]["db_path"])
    done = history.evaluate_pending(con, get_provider(cfg), cfg)
    print(json.dumps({"evaluated_now": done, "summary": history.summary(con)}, indent=2, default=str))
    return 0


def cmd_backtest(a, cfg):
    provider = get_provider(cfg)
    from .backtest import run_backtest
    from .data import load_universe
    codes = [c.strip().upper() for c in a.codes.split(",")] if a.codes else load_universe(cfg["data"]["universe_file"])
    data = {c: provider.get_history(c, a.days) for c in codes}
    res = run_backtest(cfg, {k: v for k, v in data.items() if v is not None}, _index(provider, cfg))
    out = Path(cfg["report"]["output_dir"])
    out.mkdir(parents=True, exist_ok=True)
    trades = res.pop("trades")
    (out / "backtest_summary.json").write_text(json.dumps(res, indent=2, default=str), encoding="utf-8")
    import pandas as pd
    pd.DataFrame(trades).to_csv(out / "backtest_trades.csv", index=False)
    print(json.dumps(res, indent=2, default=str))
    return 0


def cmd_check_day(a, cfg):
    d = now_wib().date()
    ok = is_trading_day(d)
    print(f"{d} {'hari bursa' if ok else 'BUKAN hari bursa'}")
    return 0 if ok else 3


def main(argv=None):
    p = argparse.ArgumentParser(prog="idx_analyst")
    p.add_argument("--config", default="config.yaml")
    p.add_argument("-v", "--verbose", action="store_true")
    sp = p.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("screen"); s.add_argument("--session", choices=SESSIONS, default="closing")
    s.add_argument("--codes"); s.add_argument("--no-ai", action="store_true"); s.add_argument("--force", action="store_true"); s.set_defaults(fn=cmd_screen)
    m = sp.add_parser("monitor"); m.add_argument("--force", action="store_true"); m.set_defaults(fn=cmd_monitor)
    e = sp.add_parser("evaluate"); e.set_defaults(fn=cmd_evaluate)
    b = sp.add_parser("backtest"); b.add_argument("--codes"); b.add_argument("--days", type=int, default=1500); b.set_defaults(fn=cmd_backtest)
    c = sp.add_parser("check-day"); c.set_defaults(fn=cmd_check_day)
    a = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO if a.verbose else logging.WARNING)
    return a.fn(a, load_config(a.config))


if __name__ == "__main__":
    sys.exit(main())
