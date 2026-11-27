"""Analisis satu saham: tren, tag screening, setup (breakout/pullback/reversal) dan rencana trading.

Rencana (entry/TP/SL) hanya dibuat dari level nyata: swing pivot terkonfirmasi, ATR, SMA, Fibonacci.
Jika data tidak cukup, fungsi mengembalikan plan=None dan tidak ada rekomendasi entry.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

from .indicators import resample_weekly, sma
from .levels import fib_retracement, support_resistance
from .ticks import round_to_tick, tick_size


def _f(x) -> float | None:
    try:
        v = float(x)
        return None if math.isnan(v) else v
    except (TypeError, ValueError):
        return None


def liquidity_check(d: pd.DataFrame, cfg: dict, today=None) -> list[str]:
    """Daftar alasan saham tidak lolos filter (kosong = lolos)."""
    f = cfg["filters"]
    why = []
    if len(d) < f["min_bars"]:
        why.append(f"data kurang ({len(d)} bar < {f['min_bars']})")
        return why
    last = d.iloc[-1]
    if last["close"] < f["min_price"]:
        why.append(f"harga {last['close']:.0f} < {f['min_price']}")
    v = _f(last["value_avg20"])
    if v is None or v < f["min_avg_value_idr"]:
        why.append(f"nilai transaksi rata-rata 20h rendah ({(v or 0)/1e9:.2f} M)")
    if int((d["volume"].iloc[-20:] == 0).sum()) > f["max_zero_volume_days_20"]:
        why.append("banyak hari tanpa volume (indikasi tidak likuid/suspensi)")
    ap = _f(last["atr_pct"])
    if ap is not None and ap > f["max_atr_pct"]:
        why.append(f"volatilitas terlalu tinggi (ATR {ap:.1f}%)")
    if today is not None and (pd.Timestamp(today) - d.index[-1]).days > f["max_staleness_days"]:
        why.append(f"data usang (bar terakhir {d.index[-1].date()})")
    return why


def trend_state(d: pd.DataFrame) -> str:
    r = d.iloc[-1]
    long_ma = r["sma200"] if not np.isnan(r["sma200"]) else r["sma100"]
    if r["close"] > r["sma50"] and r["sma20"] > r["sma50"] and r["sma50"] > long_ma:
        return "UPTREND"
    if r["close"] < r["sma50"] and r["sma20"] < r["sma50"] and r["sma50"] < long_ma:
        return "DOWNTREND"
    return "SIDEWAYS"


def weekly_state(d: pd.DataFrame) -> str:
    w = resample_weekly(d)
    if len(w) < 32:
        return "N/A"
    c = w["close"]
    s10, s30 = sma(c, 10), sma(c, 30)
    if c.iloc[-1] > s10.iloc[-1] > s30.iloc[-1]:
        return "UP"
    if c.iloc[-1] < s10.iloc[-1] < s30.iloc[-1]:
        return "DOWN"
    return "MIXED"


def screen_tags(d: pd.DataFrame, cfg: dict, trend: str, fundamentals: dict | None = None) -> list[str]:
    r, s = d.iloc[-1], cfg["setup"]
    tags = []
    if trend == "UPTREND":
        tags.append("bullish")
    if trend == "DOWNTREND":
        tags.append("bearish")
    lb = s["breakout_lookback"]
    prior_hi = d["high"].iloc[-lb - 1:-1].max()
    prior_lo = d["low"].iloc[-lb - 1:-1].min()
    if r["close"] > prior_hi and r["vol_ratio"] >= s["breakout_volume_ratio"]:
        tags.append("breakout")
    if r["close"] < prior_lo and r["vol_ratio"] >= s["breakout_volume_ratio"]:
        tags.append("breakdown")
    if r["vol_ratio"] >= 2.0:
        tags.append("unusual_volume")
    obv_up = d["obv"].iloc[-1] > d["obv"].iloc[-21]
    ad_up = d["ad"].iloc[-1] > d["ad"].iloc[-21]
    chg20 = abs(float(d["close"].iloc[-1] / d["close"].iloc[-21] - 1) * 100)
    if obv_up and ad_up and chg20 < 6 and r["close"] >= r["sma50"] * 0.97:
        tags.append("accumulation_proxy")  # proksi harga-volume, BUKAN data broker
    if r["roc20"] > 10 and 55 <= r["rsi"] <= 75 and r["close"] > r["sma50"]:
        tags.append("strong_momentum")
    if fundamentals:
        per, pbv, roe = _f(fundamentals.get("per")), _f(fundamentals.get("pbv")), _f(fundamentals.get("roe_pct"))
        if per and pbv and roe and 0 < per < 12 and pbv < 1.5 and roe > 10:
            tags.append("undervalued")
    return tags


def _plan(d: pd.DataFrame, cfg: dict, setup: str, entry: float, level_ref: float, confirmed: bool, sr: dict) -> dict | None:
    s = cfg["setup"]
    r = d.iloc[-1]
    atr = float(r["atr"])
    entry = round_to_tick(entry)
    supports = [x for x in sr["supports"] if x < entry]
    stop_raw = (supports[0] - s["sl_atr_buffer"] * atr) if supports else entry - 2 * atr
    stop_raw = min(stop_raw, entry - 1.0 * atr)  # minimal 1 ATR agar tidak tersapu noise
    stop = round_to_tick(stop_raw, "down")
    risk = entry - stop
    if risk <= 0 or risk > s["max_risk_atr"] * atr:
        return {"valid": False, "reason": f"jarak stop {risk/atr:.1f} ATR melebihi batas {s['max_risk_atr']} ATR (R/R tidak layak)"}
    tp1 = round_to_tick(entry + 1.5 * risk, "down")
    tp2 = round_to_tick(entry + 2.5 * risk, "down")
    blockers = [x for x in sr["resistances"] if entry < x < tp1]
    plan = {
        "valid": True,
        "entry": entry,
        "entry_zone": (round_to_tick(entry - 0.5 * atr, "down"), entry),
        "tp1": tp1, "tp2": tp2, "stop": stop,
        "risk_per_share": risk,
        "rr_tp1": (tp1 - entry) / risk, "rr_tp2": (tp2 - entry) / risk,
        "atr": atr,
        "nearest_resistance": sr["resistances"][0] if sr["resistances"] else None,
        "nearest_support": supports[0] if supports else None,
        "blocked_by_resistance": blockers[0] if blockers else None,
    }
    days_tp2 = (tp2 - entry) / max(0.6 * atr, 1e-9)
    lo = max(3, int(math.ceil(days_tp2 * 0.6)))
    hi = min(s["max_holding_days"], max(lo + 2, int(math.ceil(days_tp2 * 1.3))))
    plan["holding_days"] = (lo, hi)
    return plan


def analyze_stock(code: str, d: pd.DataFrame, cfg: dict, fundamentals: dict | None = None, today=None) -> dict:
    """d: DataFrame OHLCV + indikator (add_indicators). Mengembalikan hasil analisis lengkap."""
    s = cfg["setup"]
    res: dict = {"code": code, "as_of": d.index[-1].date().isoformat(), "last": float(d["close"].iloc[-1])}
    why = liquidity_check(d, cfg, today)
    res["filter_fail"] = why
    if why and any(w.startswith("data kurang") for w in why):
        res.update(trend="N/A", weekly="N/A", tags=[], setup=None, decision="AVOID", plan=None)
        return res
    r, p = d.iloc[-1], d.iloc[-2]
    trend, wk = trend_state(d), weekly_state(d)
    tags = screen_tags(d, cfg, trend, fundamentals)
    res.update(trend=trend, weekly=wk, tags=tags, rsi=float(r["rsi"]), vol_ratio=float(r["vol_ratio"]),
               atr=float(r["atr"]), atr_pct=float(r["atr_pct"]), macd_hist=float(r["macd_hist"]))
    sr = support_resistance(d, s["pivot_window"])
    fib = fib_retracement(d)
    res.update(supports=sr["supports"][:3], resistances=sr["resistances"][:3], fib=fib)

    setup, entry, confirmed, ref, notes = None, None, False, None, []
    lb = s["breakout_lookback"]
    prior_hi = float(d["high"].iloc[-lb - 1:-1].max())
    atr = float(r["atr"])

    # --- breakout ---
    if trend != "DOWNTREND" and r["close"] > prior_hi:
        pos = (r["close"] - r["low"]) / max(r["high"] - r["low"], 1e-9)
        confirmed = bool(r["vol_ratio"] >= s["breakout_volume_ratio"] and pos >= 0.6 and r["rsi"] < 80
                         and (r["close"] - prior_hi) < 1.5 * atr)
        setup, ref = "breakout", prior_hi
        entry = min(float(r["close"]), prior_hi + 0.5 * atr)
        notes.append(f"close {r['close']:.0f} > high {lb} hari ({prior_hi:.0f}); volume {r['vol_ratio']:.1f}x rata-rata")
        if r["rsi"] >= 80 or (r["close"] - prior_hi) >= 1.5 * atr:
            notes.append("sudah terlalu jauh dari level breakout/overbought: tunggu retest")
            entry = prior_hi + 0.25 * atr
    # --- pullback ---
    elif trend == "UPTREND" and wk in ("UP", "MIXED", "N/A") and 35 <= r["rsi"] <= 58:
        tol = s["pullback_atr_tolerance"] * atr
        near_ma = abs(r["close"] - r["sma20"]) <= tol or abs(r["close"] - r["sma50"]) <= tol
        in_fib = bool(fib and fib["r618"] - 0.3 * atr <= r["close"] <= fib["r382"] + 0.3 * atr)
        if (near_ma or in_fib) and r["close"] < d["high"].iloc[-10:].max() - 0.8 * atr:
            setup, ref = "pullback", float(r["sma20"])
            bull = bool(r["cp_hammer"] or r["cp_bull_engulf"] or (r["cp_bull_candle"] and r["close"] > p["high"]))
            confirmed = bool(bull and r["close"] >= r["ema20"] * 0.99 and r["macd_hist"] >= p["macd_hist"])
            entry = float(r["close"]) if confirmed else max(float(r["sma20"]), float(r["close"]))
            notes.append("harga kembali ke area MA/Fibonacci dalam tren naik" + ("; ada candle konfirmasi" if confirmed else "; belum ada candle konfirmasi"))
    # --- reversal (counter-trend: hanya WAIT) ---
    elif trend in ("DOWNTREND", "SIDEWAYS") and r["cp_bull_engulf"] and r["rsi"] > 40 and p["rsi"] <= 45 and r["close"] > r["sma20"]:
        setup, ref, confirmed = "reversal", float(r["high"]), False
        entry = float(r["high"]) + tick_size(r["high"])
        notes.append("bullish engulfing + RSI naik dari area lemah; counter-trend sehingga hanya WAIT sampai tembus high candle")

    res["setup"] = setup
    res["notes"] = notes
    res["plan"] = None
    if setup is None:
        res["decision"] = "AVOID" if (trend == "DOWNTREND" or why) else "NO_SETUP"
        return res

    plan = _plan(d, cfg, setup, entry, ref, confirmed, sr)
    res["plan"] = plan
    if why:
        res["decision"] = "AVOID"
        res["notes"].append("gagal filter: " + "; ".join(why))
    elif not plan or not plan.get("valid"):
        res["decision"] = "WAIT" if setup != "reversal" else "WAIT"
        res["notes"].append("rencana ditahan: " + (plan or {}).get("reason", "data tidak cukup"))
        res["plan"] = None if not plan else plan
    else:
        ok_rr = plan["rr_tp2"] >= s["min_rr_tp2"]
        blocked = plan["blocked_by_resistance"] is not None
        if blocked:
            res["notes"].append(f"resistance {plan['blocked_by_resistance']:.0f} menghalangi sebelum TP1")
        res["decision"] = "BUY" if (confirmed and ok_rr and not blocked and setup != "reversal") else "WAIT"
    if res["plan"] and res["plan"].get("valid"):
        res["plan"]["invalidation"] = _invalidation(setup, res["plan"], ref)
    return res


def _invalidation(setup: str, plan: dict, ref: float) -> str:
    base = f"Skenario batal bila close harian < {plan['stop']:.0f} (stop loss)"
    if setup == "breakout":
        return base + f", atau close kembali di bawah level breakout {ref:.0f} dalam 3 hari tanpa pemulihan."
    if setup == "pullback":
        return base + ", atau close di bawah SMA50 dengan volume di atas rata-rata."
    return base + ", atau tidak ada penembusan high candle dalam 3 hari."
