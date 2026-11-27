"""End-to-end dengan data SINTETIK (bukan data pasar)."""
from datetime import date

import pytest

from conftest import make_ohlcv, with_breakout
from idx_analyst import history
from idx_analyst.backtest import run_backtest
from idx_analyst.data import CsvProvider
from idx_analyst.pipeline import run_screen
from idx_analyst.report import build_report


@pytest.fixture
def csv_cfg(tmp_path, cfg):
    d = tmp_path / "prices"
    d.mkdir()
    codes = []
    for i in range(12):
        raw = make_ohlcv(seed=i, drift=0.0010)
        if i % 3 == 0:
            raw = with_breakout(raw)
        raw.to_csv(d / f"S{i:02d}.csv", index_label="date")
        codes.append(f"S{i:02d}")
    cfg["data"].update(provider="csv", csv_dir=str(d), universe_file=str(tmp_path / "none.csv"),
                       fundamentals_file=str(tmp_path / "f.csv"), foreign_flow_file=str(tmp_path / "ff.csv"),
                       macro_file=str(tmp_path / "m.json"), news_file=str(tmp_path / "n.json"))
    cfg["history"]["db_path"] = str(tmp_path / "h.sqlite")
    return cfg, codes


def test_screen_report_history(csv_cfg):
    cfg, codes = csv_cfg
    res = run_screen(cfg, codes, date(2026, 11, 27))
    assert res["analyzed"] + len(res["filtered_out"]) + len(res["errors"]) == len(codes)
    md = build_report(res, "Test", cfg)
    for h in ("## A. Market Overview", "## B.", "## C.", "## D. Bearish Watchlist", "## E. Final Recommendation"):
        assert h in md
    assert "N/A" in md  # komponen tanpa data harus ditandai, tidak dikarang
    for a in res["candidates"]:
        if a["decision"] == "BUY":
            p = a["plan"]
            assert p and p["valid"] and p["stop"] < p["entry"] < p["tp1"] < p["tp2"]
    con = history.connect(cfg["history"]["db_path"])
    assert history.save_run(con, res, "closing") == len(res["candidates"])
    done = history.evaluate_pending(con, CsvProvider(cfg["data"]["csv_dir"]), cfg)
    assert isinstance(done, list)


def test_backtest_runs(csv_cfg):
    cfg, codes = csv_cfg
    cfg["backtest"]["step_days"] = 3
    p = CsvProvider(cfg["data"]["csv_dir"])
    out = run_backtest(cfg, {c: p.get_history(c) for c in codes[:4]})
    assert "overall" in out and out["warnings"]
    if out["overall"]["n_trades"]:
        assert out["overall"]["max_drawdown_pct"] <= 0


def test_report_has_execution_plan(csv_cfg):
    cfg, codes = csv_cfg
    res = run_screen(cfg, codes, date(2026, 11, 27))
    md = build_report(res, "Test", cfg)
    if any(a.get("plan") and a["plan"].get("valid") for a in res["candidates"]):
        assert "Waktu masuk" in md and "Waktu keluar" in md and "bukan jam" in md


def test_report_action_summary_first(csv_cfg):
    cfg, codes = csv_cfg
    md = build_report(run_screen(cfg, codes, date(2026, 11, 27)), "Test", cfg)
    assert md.index("## Ringkasan Aksi Hari Ini") < md.index("## A. Market Overview")
