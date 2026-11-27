"""Konfigurasi: default di kode, dapat ditimpa oleh config.yaml."""
from __future__ import annotations

import copy
from pathlib import Path

import yaml

DEFAULTS: dict = {
    "data": {
        "provider": "yahoo",          # yahoo | csv
        "csv_dir": "data/prices",     # untuk provider csv: <KODE>.csv
        "cache_dir": "data/cache",
        "history_days": 500,          # kalender hari; cukup untuk MA200
        "universe_file": "data/universe.csv",
        "fundamentals_file": "data/inputs/fundamentals.csv",
        "foreign_flow_file": "data/inputs/foreign_flow.csv",
        "macro_file": "data/inputs/macro.json",
        "news_file": "data/inputs/news.json",
    },
    "filters": {
        "min_bars": 210,
        "min_price": 100,                   # Rp; hindari saham gocap/harga sangat rendah
        "min_avg_value_idr": 5_000_000_000,  # rata-rata nilai transaksi 20 hari
        "max_zero_volume_days_20": 2,        # indikasi tidak likuid / suspensi
        "max_staleness_days": 5,             # kalender hari dari bar terakhir ke hari ini
        "max_atr_pct": 8.0,                  # terlalu liar -> risiko tinggi
    },
    "setup": {
        "breakout_lookback": 20,
        "breakout_volume_ratio": 1.5,
        "pullback_atr_tolerance": 1.0,
        "sl_atr_buffer": 0.5,
        "max_risk_atr": 3.0,        # jarak SL maksimum dalam ATR
        "min_rr_tp2": 2.0,          # R/R minimum ke TP2 untuk status BUY
        "max_holding_days": 20,
        "pivot_window": 3,
    },
    "weights": {
        "technical": 0.30,
        "fundamental": 0.20,
        "flow": 0.20,
        "macro": 0.15,
        "news": 0.15,
    },
    "risk": {
        "capital_idr": 100_000_000,
        "risk_per_trade_pct": 1.0,
        "max_position_pct": 20.0,
        "lot_size": 100,
    },
    "costs": {
        "buy_fee_pct": 0.15,
        "sell_fee_pct": 0.25,   # termasuk pajak penjualan final; sesuaikan dengan broker Anda
        "slippage_pct": 0.10,
    },
    "backtest": {
        "entry_valid_days": 3,
        "partial_at_tp1": 0.5,
        "step_days": 1,
    },
    "ai": {
        "enabled": True,
        "model": "claude-sonnet-5-5",
        "max_tokens": 3000,
    },
    "report": {"output_dir": "reports", "top_n": 10},
    "history": {"db_path": "data/history.sqlite"},
}


def _merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def load_config(path: str | Path | None = "config.yaml") -> dict:
    over: dict = {}
    if path and Path(path).exists():
        over = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    cfg = _merge(DEFAULTS, over)
    w = cfg["weights"]
    if abs(sum(w.values()) - 1.0) > 1e-9:
        raise ValueError(f"Bobot skor harus berjumlah 1.0, saat ini {sum(w.values())}")
    return cfg
