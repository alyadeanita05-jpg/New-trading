"""Indikator teknikal. Semua kausal: nilai di baris t hanya memakai data sampai t (tanpa look-ahead)."""
from __future__ import annotations

import numpy as np
import pandas as pd


def sma(s: pd.Series, n: int) -> pd.Series:
    return s.rolling(n, min_periods=n).mean()


def ema(s: pd.Series, n: int) -> pd.Series:
    return s.ewm(span=n, adjust=False, min_periods=n).mean()


def rsi(close: pd.Series, n: int = 14) -> pd.Series:
    d = close.diff()
    up, dn = d.clip(lower=0), -d.clip(upper=0)
    au = up.ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    ad = dn.ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    rs = au / ad.replace(0, np.nan)
    out = 100 - 100 / (1 + rs)
    return out.where(ad != 0, 100.0).where(au.notna())


def macd(close: pd.Series, fast=12, slow=26, sig=9):
    m = ema(close, fast) - ema(close, slow)
    s = m.ewm(span=sig, adjust=False, min_periods=sig).mean()
    return m, s, m - s


def bollinger(close: pd.Series, n=20, k=2.0):
    mid = sma(close, n)
    sd = close.rolling(n, min_periods=n).std(ddof=0)
    return mid - k * sd, mid, mid + k * sd


def atr(df: pd.DataFrame, n: int = 14) -> pd.Series:
    pc = df["close"].shift(1)
    tr = pd.concat([df["high"] - df["low"], (df["high"] - pc).abs(), (df["low"] - pc).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / n, adjust=False, min_periods=n).mean()


def obv(df: pd.DataFrame) -> pd.Series:
    return (np.sign(df["close"].diff()).fillna(0) * df["volume"]).cumsum()


def accum_dist(df: pd.DataFrame) -> pd.Series:
    rng = (df["high"] - df["low"]).replace(0, np.nan)
    mfm = ((df["close"] - df["low"]) - (df["high"] - df["close"])) / rng
    return (mfm.fillna(0) * df["volume"]).cumsum()


def candle_patterns(df: pd.DataFrame) -> pd.DataFrame:
    """Pola candlestick sederhana (boolean per bar). Hanya memakai bar t dan t-1."""
    o, h, l, c = df["open"], df["high"], df["low"], df["close"]
    body = (c - o).abs()
    rng = (h - l).replace(0, np.nan)
    upper = h - np.maximum(o, c)
    lower = np.minimum(o, c) - l
    po, pc = o.shift(1), c.shift(1)
    out = pd.DataFrame(index=df.index)
    out["doji"] = (body / rng) < 0.1
    out["hammer"] = (lower >= 2 * body) & (upper <= 0.3 * body.where(body > 0, rng)) & ((body / rng) > 0.05) & (c >= o * 0.995)
    out["shooting_star"] = (upper >= 2 * body) & (lower <= 0.3 * body.where(body > 0, rng)) & ((body / rng) > 0.05)
    out["bull_engulf"] = (pc < po) & (c > o) & (c >= po) & (o <= pc)
    out["bear_engulf"] = (pc > po) & (c < o) & (c <= po) & (o >= pc)
    out["bull_candle"] = (c > o) & ((c - o) / rng > 0.5)
    out["bear_candle"] = (c < o) & ((o - c) / rng > 0.5)
    return out.fillna(False)


def add_indicators(df: pd.DataFrame) -> pd.DataFrame:
    d = df.copy()
    c = d["close"]
    for n in (20, 50, 100, 200):
        d[f"sma{n}"] = sma(c, n)
    d["ema20"] = ema(c, 20)
    d["rsi"] = rsi(c)
    d["macd"], d["macd_sig"], d["macd_hist"] = macd(c)
    d["bb_lo"], d["bb_mid"], d["bb_up"] = bollinger(c)
    d["atr"] = atr(d)
    d["atr_pct"] = d["atr"] / c * 100
    d["vol_avg20"] = d["volume"].rolling(20, min_periods=20).mean()
    d["vol_ratio"] = d["volume"] / d["vol_avg20"].replace(0, np.nan)
    d["value_avg20"] = (c * d["volume"]).rolling(20, min_periods=20).mean()
    d["roc20"] = c.pct_change(20) * 100
    d["obv"] = obv(d)
    d["ad"] = accum_dist(d)
    for col, s in candle_patterns(d).items():
        d[f"cp_{col}"] = s
    return d


def resample_weekly(df: pd.DataFrame) -> pd.DataFrame:
    w = df.resample("W-FRI").agg({"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"})
    return w.dropna(subset=["close"])
