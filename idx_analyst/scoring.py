"""Skor 0-100 dengan bobot: Teknikal 30, Fundamental 20, Broker/Foreign 20, Makro/Sektor 15, Berita 15.

Komponen yang datanya tidak tersedia bernilai None (N/A) dan dikeluarkan dari rata-rata berbobot
(bobot dinormalisasi ulang). Cakupan data dilaporkan. Skor BUKAN probabilitas keuntungan.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def _clamp(x, lo=0.0, hi=1.0):
    return max(lo, min(hi, x))


def _lin(x, a, b):
    """0 di a, 1 di b (linear, di-clamp)."""
    return _clamp((x - a) / (b - a)) if b != a else 0.0


def technical_score(d: pd.DataFrame, analysis: dict) -> tuple[float, list[str]]:
    r, p = d.iloc[-1], d.iloc[-2]
    parts: list[tuple[str, float, float, str]] = []

    t = sum(r["close"] > r[k] for k in ("sma20", "sma50", "sma100", "sma200") if not np.isnan(r[k]))
    parts.append(("Tren (posisi vs MA20/50/100/200)", t / 4 * 30, 30, f"{t}/4 MA di bawah harga"))
    w = {"UP": 1.0, "MIXED": 0.5, "N/A": 0.5, "DOWN": 0.0}[analysis["weekly"]]
    parts.append(("Konfirmasi mingguan", w * 10, 10, f"tren mingguan {analysis['weekly']}"))

    rsi_pts = 1.0 if 50 <= r["rsi"] <= 68 else 0.6 if 40 <= r["rsi"] < 50 else 0.4 if 68 < r["rsi"] <= 78 else 0.1
    macd_pts = (0.5 if r["macd_hist"] > 0 else 0) + (0.5 if r["macd_hist"] > p["macd_hist"] else 0)
    parts.append(("Momentum (RSI + MACD)", (rsi_pts * 0.5 + macd_pts * 0.5) * 20, 20, f"RSI {r['rsi']:.0f}, hist MACD {r['macd_hist']:.2f}"))

    obv_up = d["obv"].iloc[-1] > d["obv"].iloc[-11]
    v = (_lin(r["vol_ratio"], 0.8, 2.0) * 0.6 + (0.4 if obv_up else 0.0))
    parts.append(("Volume (rasio + OBV)", v * 15, 15, f"vol {r['vol_ratio']:.1f}x, OBV {'naik' if obv_up else 'turun'}"))

    q = 0.0
    note = "tidak ada setup"
    if analysis.get("setup") and analysis.get("plan") and analysis["plan"].get("valid"):
        q = 0.5 + 0.5 * _lin(analysis["plan"]["rr_tp2"], 1.5, 3.0)
        note = f"setup {analysis['setup']}, R/R TP2 {analysis['plan']['rr_tp2']:.1f}"
    elif analysis.get("setup"):
        q, note = 0.2, f"setup {analysis['setup']} tanpa rencana valid"
    parts.append(("Kualitas setup / R-R", q * 15, 15, note))

    bb = _lin((r["close"] - r["bb_lo"]) / max(r["bb_up"] - r["bb_lo"], 1e-9), 0.3, 0.8)
    parts.append(("Posisi Bollinger", bb * 10, 10, f"%B≈{(r['close']-r['bb_lo'])/max(r['bb_up']-r['bb_lo'],1e-9):.2f}"))

    total = sum(x[1] for x in parts)
    return total, [f"{n}: {pts:.1f}/{mx:.0f} ({nt})" for n, pts, mx, nt in parts]


def fundamental_score(f: dict | None) -> tuple[float | None, list[str]]:
    if not f:
        return None, ["data fundamental tidak tersedia"]
    g = lambda k: (None if f.get(k) is None or (isinstance(f.get(k), float) and np.isnan(f.get(k))) else float(f[k]))  # noqa: E731
    items: list[tuple[str, float]] = []
    spec = [
        ("Pertumbuhan pendapatan", g("revenue_growth_pct"), lambda x: _lin(x, -5, 20)),
        ("Pertumbuhan laba bersih", g("net_profit_growth_pct"), lambda x: _lin(x, -10, 25)),
        ("ROE", g("roe_pct"), lambda x: _lin(x, 5, 20)),
        ("ROA", g("roa_pct"), lambda x: _lin(x, 1, 10)),
        ("PER (rendah lebih baik)", g("per"), lambda x: 0.0 if x <= 0 else 1 - _lin(x, 8, 30)),
        ("PBV (rendah lebih baik)", g("pbv"), lambda x: 1 - _lin(x, 1, 5)),
        ("Arus kas operasi positif", g("operating_cf"), lambda x: 1.0 if x > 0 else 0.0),
        ("Free cash flow positif", g("free_cf"), lambda x: 1.0 if x > 0 else 0.0),
        ("Dividend yield", g("dividend_yield_pct"), lambda x: _lin(x, 0, 6)),
    ]
    sector = str(f.get("sector") or "").lower()
    if not any(k in sector for k in ("bank", "keuangan", "financ")):  # DER tidak bermakna untuk bank
        spec.append(("DER (rendah lebih baik)", g("der"), lambda x: 1 - _lin(x, 0.3, 2.5)))
    notes = []
    for n, v, fn in spec:
        if v is not None:
            sc = fn(v)
            items.append((n, sc))
            notes.append(f"{n}: {v:g} -> {sc*100:.0f}")
    if len(items) < 4:
        return None, [f"data fundamental terlalu sedikit ({len(items)} metrik)"]
    return float(np.mean([s for _, s in items]) * 100), notes + [f"as_of: {f.get('as_of', 'tidak dicantumkan')}"]


def flow_score(ff: pd.DataFrame | None, avg_value: float | None) -> tuple[float | None, list[str]]:
    if ff is None or len(ff) < 5 or not avg_value:
        return None, ["data broker/foreign flow tidak tersedia (broker summary memerlukan sumber berlisensi)"]
    net = (ff["foreign_buy"] - ff["foreign_sell"])
    n5, n20 = net.iloc[-5:].sum(), net.iloc[-20:].sum()
    s5 = _clamp(0.5 + n5 / (5 * avg_value) * 5)      # net 5 hari relatif terhadap nilai transaksi harian
    s20 = _clamp(0.5 + n20 / (20 * avg_value) * 10)
    pos_days = (net.iloc[-10:] > 0).mean()
    sc = (s5 * 0.4 + s20 * 0.4 + pos_days * 0.2) * 100
    return float(sc), [f"net foreign 5h {n5/1e9:.2f} M, 20h {n20/1e9:.2f} M, hari net-beli {pos_days*100:.0f}% (10h)",
                       f"data s/d {ff.index[-1].date()}"]


def macro_score(code: str, sector: str | None, macro: dict) -> tuple[float | None, list[str]]:
    if not macro:
        return None, ["data makro/sektor tidak tersedia"]
    sc = (macro.get("stock_scores") or {}).get(code)
    src = "skor saham"
    if sc is None and sector:
        sc = (macro.get("sector_scores") or {}).get(sector)
        src = f"skor sektor {sector}"
    if sc is None:
        return None, ["tidak ada skor makro untuk saham/sektor ini"]
    return float(sc), [f"{src}: {sc}", f"as_of: {macro.get('as_of', 'tidak dicantumkan')}"]


def news_score(code: str, news: dict) -> tuple[float | None, list[str]]:
    e = (news or {}).get(code)
    if not e or e.get("score") is None:
        return None, ["tidak ada berita/sentimen terverifikasi"]
    items = e.get("items") or []
    return float(e["score"]), [f"{it.get('date','?')} | {it.get('source','?')} | {it.get('title','')}" for it in items[:5]] or ["tanpa rincian item"]


def combine(components: dict[str, tuple[float | None, list[str]]], weights: dict[str, float]) -> dict:
    avail = {k: v[0] for k, v in components.items() if v[0] is not None}
    wsum = sum(weights[k] for k in avail)
    total = sum(avail[k] * weights[k] for k in avail) / wsum if wsum else 0.0
    return {
        "score": round(total, 1),
        "coverage_pct": round(wsum * 100),
        "components": {k: {"score": (None if v[0] is None else round(v[0], 1)), "weight": weights[k], "basis": v[1]} for k, v in components.items()},
        "note": "Skor adalah ringkasan faktor, bukan probabilitas profit. Komponen N/A dikeluarkan dan bobot dinormalisasi ulang.",
    }
