"""Orkestrasi: ambil data -> indikator -> analisis -> skor -> peringkat."""
from __future__ import annotations

import logging
from datetime import date

import pandas as pd

from .analysis import analyze_stock
from .data import get_provider, load_foreign_flow, load_fundamentals, load_json_input, load_universe
from .indicators import add_indicators
from .risk import position_size
from .scoring import combine, flow_score, fundamental_score, macro_score, news_score, technical_score

log = logging.getLogger("idx")
DECISION_RANK = {"BUY": 0, "WAIT": 1, "AVOID": 2, "NO_SETUP": 3}


def score_stock(code, d, a, cfg, fundamentals, ff, macro, news) -> dict:
    f = fundamentals.get(code)
    comps = {
        "technical": technical_score(d, a),
        "fundamental": fundamental_score(f),
        "flow": flow_score(ff.get(code), float(d["value_avg20"].iloc[-1])),
        "macro": macro_score(code, (f or {}).get("sector"), macro),
        "news": news_score(code, news),
    }
    comps["technical"] = (comps["technical"][0], comps["technical"][1])
    return combine(comps, cfg["weights"])


def run_screen(cfg: dict, codes: list[str] | None = None, today: date | None = None, provider=None) -> dict:
    today = today or date.today()
    inp = cfg["data"]
    provider = provider or get_provider(cfg)
    codes = codes or load_universe(inp["universe_file"])
    if not codes:
        raise SystemExit("Universe kosong. Isi data/universe.csv (kolom 'code') atau berikan --codes.")
    fundamentals = load_fundamentals(inp["fundamentals_file"])
    ff = load_foreign_flow(inp["foreign_flow_file"])
    macro = load_json_input(inp["macro_file"])
    news = load_json_input(inp["news_file"])

    results, errors, filtered, stale = [], [], [], []
    for code in codes:
        try:
            raw = provider.get_history(code, inp["history_days"])
            if raw is None:
                errors.append((code, "data tidak tersedia"))
                continue
            if raw.attrs.get("stale_cache"):
                stale.append(code)
            d = add_indicators(raw)
            if len(d) < cfg["filters"]["min_bars"]:
                errors.append((code, f"data kurang ({len(d)} bar)"))
                continue
            a = analyze_stock(code, d, cfg, fundamentals.get(code), today)
            a["score"] = score_stock(code, d, a, cfg, fundamentals, ff, macro, news)
            a["value_avg20"] = float(d["value_avg20"].iloc[-1])
            a["roc20"] = float(d["roc20"].iloc[-1])
            a["sector"] = (fundamentals.get(code) or {}).get("sector")
            if a["plan"] and a["plan"].get("valid"):
                r = cfg["risk"]
                a["position"] = position_size(a["plan"]["entry"], a["plan"]["stop"], r["capital_idr"],
                                              r["risk_per_trade_pct"], r["max_position_pct"], r["lot_size"])
            (filtered if a["filter_fail"] else results).append(a)
        except Exception as e:  # noqa: BLE001
            log.exception("gagal menganalisis %s", code)
            errors.append((code, f"error: {e}"))

    ranked = sorted([x for x in results if x["decision"] != "NO_SETUP"],
                    key=lambda x: (DECISION_RANK[x["decision"]], -x["score"]["score"]))
    return {
        "as_of_run": today.isoformat(), "universe_size": len(codes), "analyzed": len(results),
        "all": results, "candidates": ranked, "filtered_out": filtered, "errors": errors, "stale_cache": stale,
        "bearish": sorted([x for x in results if "bearish" in x["tags"] or "breakdown" in x["tags"]], key=lambda x: x["score"]["score"])[:10],
        "tag_counts": pd.Series([t for x in results for t in x["tags"]]).value_counts().to_dict() if results else {},
    }
