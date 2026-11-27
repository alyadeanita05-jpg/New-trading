"""Integrasi Claude (Anthropic Messages API) untuk narasi laporan dan skor sentimen berita.

Claude HANYA menerima data terstruktur hasil perhitungan Python dan dilarang menambah angka/fakta baru.
Perlu env ANTHROPIC_API_KEY. Tanpa key, fungsi mengembalikan None dan laporan tetap dibuat tanpa narasi.
"""
from __future__ import annotations

import json
import os

import requests

API = "https://api.anthropic.com/v1/messages"
SYSTEM = (
    "Kamu analis saham BEI. Kamu hanya boleh memakai data JSON yang diberikan. Dilarang mengarang harga, volume, "
    "broker summary, berita, atau angka lain, dan dilarang mengubah level entry/TP/SL. Jika suatu komponen bernilai "
    "N/A atau null, katakan terus terang bahwa datanya tidak tersedia. Skor bukan probabilitas profit. "
    "Tulis dalam Bahasa Indonesia, ringkas, netral, dan sertakan risiko. Ini bukan nasihat investasi."
)


def _call(user: str, cfg: dict, system: str = SYSTEM) -> str | None:
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key or not cfg["ai"]["enabled"]:
        return None
    r = requests.post(API, timeout=120, headers={"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
                      json={"model": cfg["ai"]["model"], "max_tokens": cfg["ai"]["max_tokens"], "system": system,
                            "messages": [{"role": "user", "content": user}]})
    r.raise_for_status()
    return "".join(b.get("text", "") for b in r.json()["content"] if b.get("type") == "text")


def compact(result: dict, top_n: int = 10) -> dict:
    def row(a):
        p = a.get("plan") or {}
        return {"code": a["code"], "data_as_of": a["as_of"], "last": a["last"], "decision": a["decision"], "setup": a["setup"],
                "trend": a["trend"], "weekly": a["weekly"], "tags": a["tags"], "rsi": a.get("rsi"), "vol_ratio": a.get("vol_ratio"),
                "supports": a.get("supports"), "resistances": a.get("resistances"), "notes": a.get("notes"),
                "plan": {k: p.get(k) for k in ("entry", "tp1", "tp2", "stop", "rr_tp1", "rr_tp2", "holding_days", "invalidation")} if p.get("valid") else None,
                "score": a["score"]}
    return {"run_date": result["as_of_run"], "candidates": [row(a) for a in result["candidates"][:top_n]],
            "bearish_watchlist": [row(a) for a in result["bearish"][:5]], "tag_counts": result["tag_counts"]}


def narrative(result: dict, session: str, cfg: dict) -> str | None:
    payload = json.dumps(compact(result, cfg["report"]["top_n"]), ensure_ascii=False, default=str)
    user = (f"Sesi: {session}. Berikut hasil screening (JSON). Tulis: (1) ringkasan kondisi dan setup yang menonjol, "
            f"(2) untuk tiap kandidat 2-3 kalimat alasan dan risiko utama berdasarkan data, (3) catatan keterbatasan data. "
            f"Jangan mengulang tabel.\n\n{payload}")
    return _call(user, cfg)


def score_news(code: str, items: list[dict], cfg: dict) -> dict | None:
    """items: [{date, source, title, url, text?}] yang sudah Anda kumpulkan dari sumber terverifikasi (IDX/OJK/BI/media).
    Mengembalikan {'score': 0-100, 'summary': str} atau None."""
    if not items:
        return None
    sys = SYSTEM + ' Balas HANYA JSON: {"score": <0-100, 50 netral>, "summary": "<=2 kalimat"}.'
    out = _call(f"Saham {code}. Item berita:\n{json.dumps(items, ensure_ascii=False)}", cfg, sys)
    if not out:
        return None
    try:
        s = out[out.index("{"): out.rindex("}") + 1]
        j = json.loads(s)
        return {"score": float(j["score"]), "summary": j.get("summary", "")}
    except (ValueError, KeyError):
        return None
