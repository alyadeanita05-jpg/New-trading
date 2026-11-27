from datetime import date

import numpy as np
import pandas as pd
import pytest

from conftest import make_ohlcv, with_breakout
from idx_analyst.analysis import analyze_stock
from idx_analyst.backtest import metrics, simulate_trade
from idx_analyst.calendar_idx import is_trading_day
from idx_analyst.config import load_config
from idx_analyst.indicators import add_indicators, rsi
from idx_analyst.levels import swing_pivots
from idx_analyst.risk import position_size
from idx_analyst.scoring import combine, fundamental_score, technical_score
from idx_analyst.ticks import round_to_tick, tick_size


def test_tick_sizes():
    assert [tick_size(p) for p in (150, 300, 1000, 3000, 8000)] == [1, 2, 5, 10, 25]
    assert round_to_tick(1003, "down") == 1000 and round_to_tick(1003, "up") == 1005
    assert round_to_tick(8010, "nearest") == 8000


def test_config_weights_sum():
    c = load_config(None)
    assert abs(sum(c["weights"].values()) - 1) < 1e-9
    assert c["weights"]["technical"] == 0.30 and c["weights"]["news"] == 0.15


def test_weekend_not_trading_day():
    assert not is_trading_day(date(2026, 11, 28), set())  # Sabtu
    assert is_trading_day(date(2026, 11, 27), set())       # Jumat
    assert not is_trading_day(date(2026, 11, 27), {date(2026, 11, 27)})


def test_rsi_bounds(ohlcv):
    r = rsi(ohlcv["close"]).dropna()
    assert ((r >= 0) & (r <= 100)).all()


def test_indicators_causal(ohlcv):
    """Nilai indikator di bar t sama baik dihitung dari data penuh maupun terpotong (tanpa look-ahead)."""
    full = add_indicators(ohlcv)
    cut = add_indicators(ohlcv.iloc[:300])
    cols = ["sma20", "sma200", "rsi", "macd_hist", "atr", "bb_up", "vol_ratio", "obv", "ad", "cp_hammer", "cp_bull_engulf"]
    pd.testing.assert_frame_equal(full[cols].iloc[:300], cut[cols], check_dtype=False)


def test_pivots_need_confirmation(ohlcv):
    hi, lo = swing_pivots(ohlcv, 3)
    n = len(ohlcv)
    assert all(i < n - 3 for i, _ in hi + lo)


def test_analysis_future_independent(cfg):
    """Mengubah data setelah t tidak boleh mengubah hasil analisis pada t."""
    raw = make_ohlcv(seed=5)
    t = 350
    a1 = analyze_stock("TST", add_indicators(raw).iloc[: t + 1], cfg)
    raw2 = raw.copy()
    raw2.iloc[t + 1:, :4] *= 3
    a2 = analyze_stock("TST", add_indicators(raw2).iloc[: t + 1], cfg)
    assert a1["decision"] == a2["decision"] and a1["last"] == a2["last"] and a1.get("plan") == a2.get("plan")


def _find_plan(cfg):
    for seed in range(60):
        raw = with_breakout(make_ohlcv(seed=seed, drift=0.0012))
        a = analyze_stock("TST", add_indicators(raw), cfg)
        if a["plan"] and a["plan"].get("valid"):
            return a, raw
    pytest.skip("tidak ada plan valid pada seed sintetik")


def test_plan_invariants(cfg):
    a, _ = _find_plan(cfg)
    p = a["plan"]
    assert p["stop"] < p["entry"] < p["tp1"] < p["tp2"]
    for k in ("entry", "stop", "tp1", "tp2"):
        assert p[k] % tick_size(p[k]) == 0
    assert p["rr_tp1"] > 1 and p["rr_tp2"] > p["rr_tp1"]
    assert a["decision"] in ("BUY", "WAIT", "AVOID")
    assert "invalidation" in p


def test_buy_requires_min_rr(cfg):
    a, _ = _find_plan(cfg)
    if a["decision"] == "BUY":
        assert a["plan"]["rr_tp2"] >= cfg["setup"]["min_rr_tp2"]


def test_no_plan_when_data_short(cfg):
    raw = make_ohlcv(n=120)
    a = analyze_stock("TST", add_indicators(raw), cfg)
    assert a["plan"] is None and a["decision"] == "AVOID"


def test_illiquid_filtered():
    c = load_config(None)  # ambang default Rp5M; volume kecil
    raw = make_ohlcv(base_volume=1000)
    a = analyze_stock("TST", add_indicators(raw), c)
    assert a["filter_fail"] and a["decision"] in ("AVOID", "NO_SETUP")


def test_score_na_renormalized():
    w = load_config(None)["weights"]
    comps = {"technical": (80, []), "fundamental": (None, ["n/a"]), "flow": (None, []), "macro": (None, []), "news": (None, [])}
    r = combine(comps, w)
    assert r["score"] == 80 and r["coverage_pct"] == 30
    comps["fundamental"] = (40, [])
    r = combine(comps, w)
    assert r["score"] == pytest.approx((80 * .3 + 40 * .2) / .5, abs=0.1) and r["coverage_pct"] == 50


def test_fundamental_missing_and_bank_der():
    assert fundamental_score(None)[0] is None
    f = {"revenue_growth_pct": 10, "net_profit_growth_pct": 12, "roe_pct": 18, "per": 12, "pbv": 2, "der": 9, "sector": "Banking"}
    s, notes = fundamental_score(f)
    assert s is not None and not any("DER" in n for n in notes)


def test_technical_score_range(cfg, ohlcv):
    d = add_indicators(ohlcv)
    a = analyze_stock("TST", d, cfg)
    s, notes = technical_score(d, a)
    assert 0 <= s <= 100 and notes


def test_position_size():
    p = position_size(1000, 950, 100_000_000, 1.0, 20.0, 100)
    assert p["shares"] % 100 == 0 and p["max_loss_if_stopped"] <= 1_000_000
    assert p["position_value"] <= 20_000_000
    assert position_size(1000, 1000, 1e8, 1, 20)["shares"] == 0


def _bars(rows):
    idx = pd.bdate_range("2026-01-05", periods=len(rows))
    return pd.DataFrame(rows, index=idx, columns=["open", "high", "low", "close", "volume"])


def test_sim_stop_first_when_both_hit(cfg):
    # bar0 sinyal; bar1 terisi di 100 dan menyentuh stop 95 sekaligus TP1 110 -> stop lebih dulu
    d = _bars([[100, 101, 99, 100, 1e6], [100, 112, 94, 100, 1e6], [100, 100, 100, 100, 1e6]])
    tr = simulate_trade(d, 0, {"entry": 100, "stop": 95, "tp1": 110, "tp2": 120}, cfg)
    assert tr["exit_reason"] == "stop_loss" and tr["ret_pct"] < 0


def test_sim_tp_path_and_costs(cfg):
    d = _bars([[100, 101, 99, 100, 1e6], [101, 103, 99.5, 102, 1e6], [102, 111, 101, 110, 1e6], [110, 121, 109, 120, 1e6]])
    tr = simulate_trade(d, 0, {"entry": 100, "stop": 95, "tp1": 110, "tp2": 120}, cfg)
    assert tr["exit_reason"] == "tp2" and tr["ret_pct"] > 0
    gross = 0.5 * 110 + 0.5 * 120
    assert tr["ret_pct"] < (gross / 100 - 1) * 100  # biaya + slippage mengurangi return


def test_sim_not_filled(cfg):
    d = _bars([[100, 101, 99, 100, 1e6]] + [[105, 106, 104, 105, 1e6]] * 5)
    assert simulate_trade(d, 0, {"entry": 100, "stop": 95, "tp1": 110, "tp2": 120}, cfg) is None


def test_metrics():
    tr = [{"ret_pct": 5, "r_multiple": 2, "exit_date": pd.Timestamp("2026-02-01"), "days": 5, "exit_reason": "tp2"},
          {"ret_pct": -2, "r_multiple": -1, "exit_date": pd.Timestamp("2026-02-05"), "days": 3, "exit_reason": "stop_loss"}]
    m = metrics(tr)
    assert m["win_rate_pct"] == 50 and m["profit_factor"] == 2.5 and m["max_drawdown_pct"] < 0
