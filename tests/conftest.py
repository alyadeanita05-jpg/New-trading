"""Data SINTETIK hanya untuk pengujian kode. Bukan data pasar dan tidak boleh dipakai untuk rekomendasi."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from idx_analyst.config import load_config  # noqa: E402


def make_ohlcv(n=420, seed=1, drift=0.0006, vol=0.015, start=1000.0, base_volume=5_000_000):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range(end="2026-11-26", periods=n)
    ret = rng.normal(drift, vol, n)
    close = start * np.exp(np.cumsum(ret))
    open_ = np.r_[close[0], close[:-1]] * (1 + rng.normal(0, 0.003, n))
    high = np.maximum(open_, close) * (1 + np.abs(rng.normal(0, 0.006, n)))
    low = np.minimum(open_, close) * (1 - np.abs(rng.normal(0, 0.006, n)))
    volume = base_volume * (1 + rng.normal(0, 0.25, n)).clip(0.3, None)
    df = pd.DataFrame({"open": open_, "high": high, "low": low, "close": close, "volume": volume}, index=idx)
    return df


def with_breakout(df):
    """Sisipkan breakout volume tinggi pada bar terakhir."""
    d = df.copy()
    prior_hi = d["high"].iloc[-21:-1].max()
    i = d.index[-1]
    d.loc[i, "open"] = prior_hi * 0.995
    d.loc[i, "close"] = prior_hi * 1.02
    d.loc[i, "high"] = prior_hi * 1.022
    d.loc[i, "low"] = prior_hi * 0.993
    d.loc[i, "volume"] = d["volume"].iloc[-21:-1].mean() * 2.5
    return d


@pytest.fixture
def cfg():
    c = load_config(None)
    c["filters"]["min_avg_value_idr"] = 1e8
    return c


@pytest.fixture
def ohlcv():
    return make_ohlcv()
