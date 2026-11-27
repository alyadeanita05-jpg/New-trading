"""Kalender hari bursa BEI.

Akhir pekan otomatis libur. Hari libur bursa (libur nasional, cuti bersama, dan
hari libur khusus BEI) dibaca dari data/idx_holidays.txt (satu tanggal YYYY-MM-DD per baris).
File itu HARUS Anda verifikasi terhadap kalender resmi BEI, karena kami tidak mengarang tanggalnya.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from pathlib import Path

WIB = timezone(timedelta(hours=7))
_DEFAULT_FILE = Path(__file__).resolve().parent.parent / "data" / "idx_holidays.txt"


def load_holidays(path: str | Path | None = None) -> set[date]:
    p = Path(path) if path else _DEFAULT_FILE
    out: set[date] = set()
    if not p.exists():
        return out
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if line:
            out.add(date.fromisoformat(line))
    return out


def is_trading_day(d: date, holidays: set[date] | None = None) -> bool:
    if d.weekday() >= 5:
        return False
    hol = load_holidays() if holidays is None else holidays
    return d not in hol


def previous_trading_day(d: date, holidays: set[date] | None = None) -> date:
    d -= timedelta(days=1)
    while not is_trading_day(d, holidays):
        d -= timedelta(days=1)
    return d


def now_wib() -> datetime:
    return datetime.now(WIB)
