"""Fraksi harga (tick size) BEI untuk papan reguler dan helper pembulatan."""
from __future__ import annotations

import math


def tick_size(price: float) -> int:
    if price < 200:
        return 1
    if price < 500:
        return 2
    if price < 2000:
        return 5
    if price < 5000:
        return 10
    return 25


def round_to_tick(price: float, mode: str = "nearest") -> float:
    t = tick_size(price)
    q = price / t
    q = {"nearest": round(q), "down": math.floor(q + 1e-9), "up": math.ceil(q - 1e-9)}[mode]
    return float(q * t)
