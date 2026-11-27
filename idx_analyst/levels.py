"""Support/resistance dari swing pivot yang SUDAH terkonfirmasi, serta Fibonacci retracement."""
from __future__ import annotations

import numpy as np
import pandas as pd


def swing_pivots(df: pd.DataFrame, window: int = 3) -> tuple[list[tuple[int, float]], list[tuple[int, float]]]:
    """Pivot high/low dengan window k kiri-kanan. Pivot di indeks i baru terkonfirmasi di i+k,
    jadi bar terakhir k tidak pernah dihitung sebagai pivot (kausal)."""
    h, l = df["high"].to_numpy(), df["low"].to_numpy()
    highs, lows = [], []
    for i in range(window, len(df) - window):
        if h[i] == h[i - window:i + window + 1].max() and h[i] > h[i - 1]:
            highs.append((i, float(h[i])))
        if l[i] == l[i - window:i + window + 1].min() and l[i] < l[i - 1]:
            lows.append((i, float(l[i])))
    return highs, lows


def _cluster(levels: list[float], tol_pct: float = 1.0) -> list[float]:
    """Gabungkan level berdekatan (rata-rata) agar zona tidak berulang."""
    out: list[list[float]] = []
    for v in sorted(levels):
        if out and abs(v - np.mean(out[-1])) / np.mean(out[-1]) * 100 <= tol_pct:
            out[-1].append(v)
        else:
            out.append([v])
    return [float(np.mean(g)) for g in out]


def support_resistance(df: pd.DataFrame, window: int = 3, lookback: int = 180) -> dict:
    d = df.iloc[-lookback:]
    highs, lows = swing_pivots(d, window)
    price = float(df["close"].iloc[-1])
    res = _cluster([p for _, p in highs])
    sup = _cluster([p for _, p in lows])
    supports = sorted([s for s in sup if s < price], reverse=True)
    resistances = sorted([r for r in res if r > price])
    return {"supports": supports, "resistances": resistances}


def fib_retracement(df: pd.DataFrame, lookback: int = 90) -> dict | None:
    """Retracement dari swing low ke swing high terakhir (tren naik). None jika bukan konfigurasi naik."""
    d = df.iloc[-lookback:]
    hi_i = int(np.argmax(d["high"].to_numpy()))
    seg = d.iloc[: hi_i + 1]
    if len(seg) < 10:
        return None
    lo_i = int(np.argmin(seg["low"].to_numpy()))
    lo, hi = float(seg["low"].iloc[lo_i]), float(d["high"].iloc[hi_i])
    if hi <= lo or (hi - lo) / lo < 0.08:
        return None
    return {"low": lo, "high": hi, **{f"r{int(r*1000)}": hi - (hi - lo) * r for r in (0.382, 0.5, 0.618)}}
