"""Backtest walk-forward tanpa look-ahead.

Aturan:
- Sinyal dihitung hanya dari data sampai penutupan hari t (indikator kausal, pivot terkonfirmasi).
- Order limit buy dipasang untuk hari t+1 ... t+entry_valid_days; terisi bila low <= entry
  (harga isi = min(open, entry) jika gap turun). Dibatalkan jika close menembus stop sebelum terisi.
- Jika stop dan target tersentuh di hari yang sama, diasumsikan STOP lebih dulu (konservatif).
- Partial exit di TP1 (default 50%), stop sisa dipindah ke breakeven, sisa ke TP2 / stop / batas holding.
- Biaya: fee beli/jual + slippage per sisi.
Keterbatasan (tidak dapat dihilangkan oleh kode): survivorship bias bila universe hanya berisi saham yang masih
terdaftar; ketepatan hasil bergantung pada kualitas data (harga disesuaikan split/dividen).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .analysis import analyze_stock
from .indicators import add_indicators


def _exit_cost_adjust(px: float, cfg: dict, side: str) -> float:
    c = cfg["costs"]
    if side == "buy":
        return px * (1 + c["slippage_pct"] / 100) * (1 + c["buy_fee_pct"] / 100)
    return px * (1 - c["slippage_pct"] / 100) * (1 - c["sell_fee_pct"] / 100)


def simulate_trade(d: pd.DataFrame, t: int, plan: dict, cfg: dict) -> dict | None:
    """d: DataFrame penuh; sinyal pada bar t. Mengembalikan dict trade atau None jika order tidak terisi."""
    bt, setup = cfg["backtest"], cfg["setup"]
    entry, stop, tp1, tp2 = plan["entry"], plan["stop"], plan["tp1"], plan["tp2"]
    n = len(d)
    fill_i, fill_px = None, None
    for u in range(t + 1, min(t + 1 + bt["entry_valid_days"], n)):
        o, h, l, c = d["open"].iloc[u], d["high"].iloc[u], d["low"].iloc[u], d["close"].iloc[u]
        if l <= entry:
            fill_px = float(min(o, entry)) if o <= entry else float(entry)
            fill_i = u
            break
        if c < stop:
            return None
    if fill_i is None:
        return None

    frac_tp1 = bt["partial_at_tp1"]
    remaining, realized, cur_stop, tp1_done = 1.0, 0.0, stop, False
    entry_cost = _exit_cost_adjust(fill_px, cfg, "buy")
    exit_i, reason = None, None
    last_i = min(fill_i + setup["max_holding_days"], n - 1)
    u = fill_i
    while u <= last_i:
        o, h, l, c = (float(d[k].iloc[u]) for k in ("open", "high", "low", "close"))
        # pada hari isi hanya low/high setelah pembelian yang relevan; konservatif: stop dicek lebih dulu
        if l <= cur_stop:
            px = min(o, cur_stop) if u > fill_i else cur_stop
            realized += remaining * _exit_cost_adjust(px, cfg, "sell")
            exit_i, reason, remaining = u, ("stop_breakeven" if tp1_done else "stop_loss"), 0.0
            break
        if not tp1_done and h >= tp1:
            px = max(o, tp1) if u > fill_i else tp1
            realized += frac_tp1 * _exit_cost_adjust(px, cfg, "sell")
            remaining -= frac_tp1
            tp1_done, cur_stop = True, max(cur_stop, fill_px)
        if tp1_done and h >= tp2:
            px = max(o, tp2) if u > fill_i else tp2
            realized += remaining * _exit_cost_adjust(px, cfg, "sell")
            exit_i, reason, remaining = u, "tp2", 0.0
            break
        if u == last_i:
            realized += remaining * _exit_cost_adjust(c, cfg, "sell")
            exit_i, reason, remaining = u, "time_exit" if u - fill_i >= setup["max_holding_days"] else "end_of_data", 0.0
            break
        u += 1
    risk_cost = entry_cost - _exit_cost_adjust(stop, cfg, "sell")  # risiko per saham termasuk biaya
    ret = realized / entry_cost - 1
    return {
        "signal_date": d.index[t], "entry_date": d.index[fill_i], "exit_date": d.index[exit_i],
        "entry": fill_px, "stop": stop, "tp1": tp1, "tp2": tp2, "exit_reason": reason,
        "ret_pct": ret * 100, "r_multiple": (realized - entry_cost) / max(risk_cost, 1e-9),
        "days": int(exit_i - fill_i), "exit_index": exit_i,
    }


def backtest_ticker(code: str, raw: pd.DataFrame, cfg: dict, regime: pd.Series | None = None) -> list[dict]:
    d = add_indicators(raw)
    trades: list[dict] = []
    start = cfg["filters"]["min_bars"]
    t, step = start, max(1, cfg["backtest"]["step_days"])
    while t < len(d) - 2:
        a = analyze_stock(code, d.iloc[: t + 1], cfg, None, None)
        if a["decision"] == "BUY" and a["plan"] and a["plan"].get("valid"):
            tr = simulate_trade(d, t, a["plan"], cfg)
            if tr:
                tr.update(code=code, setup=a["setup"], regime=(regime.asof(d.index[t]) if regime is not None else "n/a"))
                trades.append(tr)
                t = max(t + step, tr["exit_index"])  # satu posisi per saham pada satu waktu
                continue
        t += step
    return trades


def regime_series(index_df: pd.DataFrame) -> pd.Series:
    """Label rezim pasar dari indeks acuan (mis. IHSG): UP bila close>SMA50 dan SMA50 naik."""
    c = index_df["close"]
    ma = c.rolling(50).mean()
    lab = pd.Series("DOWN", index=c.index)
    lab[(c > ma) & (ma > ma.shift(10))] = "UP"
    lab[(c > ma) & ~(ma > ma.shift(10))] = "SIDEWAYS"
    lab[ma.isna()] = "n/a"
    return lab


def metrics(trades: list[dict], risk_per_trade_pct: float = 1.0) -> dict:
    if not trades:
        return {"n_trades": 0, "note": "tidak ada trade"}
    df = pd.DataFrame(trades).sort_values("exit_date")
    win, loss = df[df.ret_pct > 0], df[df.ret_pct <= 0]
    gp, gl = win.ret_pct.sum(), -loss.ret_pct.sum()
    eq = (1 + df.r_multiple * risk_per_trade_pct / 100).cumprod()
    dd = (eq / eq.cummax() - 1).min() * 100
    return {
        "n_trades": int(len(df)), "win_rate_pct": round(len(win) / len(df) * 100, 1),
        "avg_profit_pct": round(win.ret_pct.mean(), 2) if len(win) else 0.0,
        "avg_loss_pct": round(loss.ret_pct.mean(), 2) if len(loss) else 0.0,
        "profit_factor": round(gp / gl, 2) if gl > 0 else float("inf"),
        "avg_r": round(df.r_multiple.mean(), 2), "expectancy_r": round(df.r_multiple.mean(), 2),
        "avg_rr_realized": round(win.r_multiple.mean() / abs(loss.r_multiple.mean()), 2) if len(win) and len(loss) and loss.r_multiple.mean() != 0 else None,
        "net_return_pct_sum": round(df.ret_pct.sum(), 2),
        "equity_return_pct": round((eq.iloc[-1] - 1) * 100, 2),
        "max_drawdown_pct": round(float(dd), 2), "avg_hold_days": round(df.days.mean(), 1),
        "exit_reasons": df.exit_reason.value_counts().to_dict(),
    }


def run_backtest(cfg: dict, data: dict[str, pd.DataFrame], index_df: pd.DataFrame | None = None) -> dict:
    regime = regime_series(index_df) if index_df is not None else None
    trades: list[dict] = []
    for code, raw in data.items():
        if raw is not None and len(raw) > cfg["filters"]["min_bars"] + 5:
            trades += backtest_ticker(code, raw, cfg, regime)
    rp = cfg["risk"]["risk_per_trade_pct"]
    out = {"overall": metrics(trades, rp), "by_setup": {}, "by_regime": {}, "trades": trades,
           "warnings": ["Survivorship bias: pastikan universe mencakup saham yang sudah delisting bila tersedia.",
                        "Equity curve mengasumsikan risiko tetap per trade dan mengabaikan tumpang tindih posisi."]}
    for key, grp in pd.DataFrame(trades).groupby("setup") if trades else []:
        out["by_setup"][key] = metrics(grp.to_dict("records"), rp)
    if regime is not None and trades:
        for key, grp in pd.DataFrame(trades).groupby("regime"):
            out["by_regime"][key] = metrics(grp.to_dict("records"), rp)
    return out
