"""Penyedia data harga OHLCV harian.

Semua provider mengembalikan DataFrame berindeks tanggal (naik) dengan kolom
open, high, low, close, volume, atau None jika data tidak tersedia. Tidak pernah
mengarang data.

PERHATIAN: YahooProvider memakai endpoint tidak resmi (tanpa SLA, ketentuan layanan Yahoo
berlaku). Untuk penggunaan serius, tulis provider berlisensi (mis. API data BEI/vendor)
dengan antarmuka PriceProvider yang sama.
"""
from __future__ import annotations

import time
from abc import ABC, abstractmethod
from pathlib import Path

import pandas as pd
import requests

COLS = ["open", "high", "low", "close", "volume"]


class PriceProvider(ABC):
    name = "base"

    @abstractmethod
    def get_history(self, code: str, days: int) -> pd.DataFrame | None: ...


def _clean(df: pd.DataFrame) -> pd.DataFrame | None:
    if df is None or df.empty:
        return None
    df = df[COLS].apply(pd.to_numeric, errors="coerce")
    df = df.dropna(subset=["open", "high", "low", "close"])
    df = df[~df.index.duplicated(keep="last")].sort_index()
    df["volume"] = df["volume"].fillna(0)
    return df if len(df) else None


class CsvProvider(PriceProvider):
    """Baca <csv_dir>/<KODE>.csv dengan kolom date,open,high,low,close,volume."""

    name = "csv"

    def __init__(self, csv_dir: str):
        self.dir = Path(csv_dir)

    def get_history(self, code: str, days: int = 500) -> pd.DataFrame | None:
        p = self.dir / f"{code.upper()}.csv"
        if not p.exists():
            return None
        df = pd.read_csv(p)
        df.columns = [c.strip().lower() for c in df.columns]
        df["date"] = pd.to_datetime(df["date"])
        return _clean(df.set_index("date"))


class YahooProvider(PriceProvider):
    """Harga harian saham BEI dari Yahoo Finance chart API (kode: BBCA -> BBCA.JK). Dengan cache CSV."""

    name = "yahoo"
    URL = "https://query1.finance.yahoo.com/v8/finance/chart/{sym}"

    def __init__(self, cache_dir: str = "data/cache", timeout: int = 20, retries: int = 2):
        self.cache = Path(cache_dir)
        self.cache.mkdir(parents=True, exist_ok=True)
        self.timeout, self.retries = timeout, retries
        self.s = requests.Session()
        self.s.headers["User-Agent"] = "Mozilla/5.0 (idx-analyst research tool)"

    def get_history(self, code: str, days: int = 500) -> pd.DataFrame | None:
        sym = code.upper() if code.startswith("^") else f"{code.upper()}.JK"  # ^JKSE = IHSG
        rng = "2y" if days > 400 else "1y"
        last_err = None
        for i in range(self.retries + 1):
            try:
                r = self.s.get(self.URL.format(sym=sym), params={"range": rng, "interval": "1d", "events": "div,splits"},
                               timeout=self.timeout)
                if r.status_code == 404:
                    return None
                r.raise_for_status()
                res = r.json()["chart"]["result"]
                if not res:
                    return None
                res = res[0]
                q = res["indicators"]["quote"][0]
                idx = pd.to_datetime(res["timestamp"], unit="s", utc=True).tz_convert("Asia/Jakarta").tz_localize(None).normalize()
                df = pd.DataFrame({c: q[c] for c in COLS}, index=idx)
                df = _clean(df)
                if df is not None:
                    df.to_csv(self.cache / f"{code.upper()}.csv", index_label="date")
                return df
            except Exception as e:  # noqa: BLE001
                last_err = e
                time.sleep(1.5 * (i + 1))
        # fallback ke cache lama (ditandai lewat atribut stale agar pemanggil bisa mengetahui)
        p = self.cache / f"{code.upper()}.csv"
        if p.exists():
            df = _clean(pd.read_csv(p, parse_dates=["date"]).set_index("date"))
            if df is not None:
                df.attrs["stale_cache"] = True
                df.attrs["error"] = str(last_err)
                return df
        return None


def get_provider(cfg: dict) -> PriceProvider:
    d = cfg["data"]
    if d["provider"] == "csv":
        return CsvProvider(d["csv_dir"])
    if d["provider"] == "yahoo":
        return YahooProvider(d["cache_dir"])
    raise ValueError(f"Provider tidak dikenal: {d['provider']}")
