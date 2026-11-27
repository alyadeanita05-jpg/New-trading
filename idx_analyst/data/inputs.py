"""Loader input opsional: universe, fundamental, foreign flow, makro, berita.

Data yang tidak tersedia -> dikembalikan kosong, dan komponen skor terkait ditandai N/A.
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd


def load_universe(path: str) -> list[str]:
    p = Path(path)
    if not p.exists():
        return []
    df = pd.read_csv(p)
    col = "code" if "code" in df.columns else df.columns[0]
    return [str(c).strip().upper() for c in df[col].dropna() if str(c).strip()]


def load_fundamentals(path: str) -> dict[str, dict]:
    """CSV kolom: code, as_of, revenue_growth_pct, net_profit_growth_pct, eps, per, pbv, roe_pct, roa_pct,
    der, operating_cf, free_cf, dividend_yield_pct, sector. Sel kosong = tidak tersedia."""
    p = Path(path)
    if not p.exists():
        return {}
    df = pd.read_csv(p)
    out = {}
    for _, r in df.iterrows():
        out[str(r["code"]).strip().upper()] = {k: (None if pd.isna(v) else v) for k, v in r.items() if k != "code"}
    return out


def load_foreign_flow(path: str) -> dict[str, pd.DataFrame]:
    """CSV kolom: code, date, foreign_buy, foreign_sell (nilai Rp) [, broker_net_top3]. Per kode, urut tanggal."""
    p = Path(path)
    if not p.exists():
        return {}
    df = pd.read_csv(p, parse_dates=["date"])
    df["code"] = df["code"].str.upper()
    return {c: g.sort_values("date").set_index("date") for c, g in df.groupby("code")}


def load_json_input(path: str) -> dict:
    p = Path(path)
    if not p.exists():
        return {}
    return json.loads(p.read_text(encoding="utf-8"))
