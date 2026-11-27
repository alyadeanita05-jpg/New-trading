"""Position sizing berbasis risiko per transaksi. Tidak ada eksekusi order otomatis."""
from __future__ import annotations

import math


def position_size(entry: float, stop: float, capital: float, risk_pct: float, max_position_pct: float, lot: int = 100) -> dict:
    risk_ps = entry - stop
    if risk_ps <= 0 or entry <= 0:
        return {"lots": 0, "shares": 0, "note": "stop >= entry"}
    max_loss = capital * risk_pct / 100
    shares = math.floor(max_loss / risk_ps / lot) * lot
    cap_shares = math.floor(capital * max_position_pct / 100 / entry / lot) * lot
    shares = max(0, min(shares, cap_shares))
    return {
        "lots": shares // lot, "shares": shares, "position_value": shares * entry,
        "max_loss_if_stopped": shares * risk_ps, "risk_pct_of_capital": shares * risk_ps / capital * 100,
        "capped_by_position_limit": shares == cap_shares and shares < math.floor(max_loss / risk_ps / lot) * lot,
    }
