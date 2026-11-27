"""Pembuat laporan harian Markdown (A. Market Overview ... E. Final Recommendation). Deterministik; narasi AI opsional."""
from __future__ import annotations

import pandas as pd

from .analysis import trend_state
from .indicators import add_indicators

DISCLAIMER = ("> **Disclaimer:** Alat bantu riset otomatis, bukan nasihat investasi. Skor bukan probabilitas profit. "
              "Verifikasi data dan putuskan sendiri; tidak ada eksekusi order otomatis.")


def fmt(x, nd=0):
    return "-" if x is None else f"{x:,.{nd}f}"


def action_summary(result: dict) -> list[str]:
    """Ringkasan paling atas: apa yang dilakukan hari ini (BUY / WAIT / tidak ada)."""
    L = ["## Ringkasan Aksi Hari Ini", ""]
    buys = [a for a in result["candidates"] if a["decision"] == "BUY" and a.get("plan") and a["plan"].get("valid")]
    waits = [a for a in result["candidates"] if a["decision"] == "WAIT"]
    if buys:
        L += ["**BUY: pasang limit order mulai 09.15 (bukan di pembukaan)**", "",
              "| Kode | Beli di | Lot | SL | TP1 | TP2 | R/R | Holding | Skor |", "|------|---------|-----|----|-----|-----|-----|---------|------|"]
        for a in buys[:3]:
            p, pos = a["plan"], a.get("position") or {}
            L.append(f"| **{a['code']}** | {fmt(p['entry'])} | {pos.get('lots', '-')} | {fmt(p['stop'])} | {fmt(p['tp1'])} | {fmt(p['tp2'])} | "
                     f"{p['rr_tp2']:.1f} | {p['holding_days'][0]}-{p['holding_days'][1]} hari | {a['score']['score']:.0f} ({a['score']['coverage_pct']}%) |")
        L.append("")
    else:
        L += ["**Tidak ada setup BUY yang terkonfirmasi hari ini. Tidak masuk posisi baru.**", ""]
    if waits:
        L += ["**WAIT: belum masuk, pantau saja**", ""]
        for a in waits[:6]:
            p = a.get("plan") if a.get("plan") and a["plan"].get("valid") else None
            cond = f"masuk jika close harian > {fmt(p['entry'])}" if p else "level belum memadai, tunggu setup lebih jelas"
            L.append(f"- {a['code']} ({a['setup']}): {cond}")
        L.append("")
    L += ["**Checklist:** (1) cek lot sesuai modal Anda, (2) setelah terisi pasang limit TP1/TP2 dan catat SL, (3) SL dinilai dari close harian, (4) jangan kejar harga di atas zona entry.", ""]
    return L


def market_overview(index_df: pd.DataFrame | None, result: dict, macro: dict, ff: dict) -> list[str]:
    L = ["## A. Market Overview", ""]
    if index_df is not None and len(index_df) > 210:
        d = add_indicators(index_df)
        r, p = d.iloc[-1], d.iloc[-2]
        L += [f"- **IHSG** (data {d.index[-1].date()}): {r['close']:,.2f} ({(r['close']/p['close']-1)*100:+.2f}% harian)",
              f"- **Tren pasar:** {trend_state(d)} (vs SMA20 {r['sma20']:,.0f} / SMA50 {r['sma50']:,.0f} / SMA200 {r['sma200']:,.0f}); RSI {r['rsi']:.0f}"]
    else:
        L.append("- **IHSG:** data indeks tidak tersedia.")
    tc = result.get("tag_counts", {})
    n = max(result["analyzed"], 1)
    L.append(f"- **Breadth universe ({result['analyzed']} saham lolos filter):** bullish {tc.get('bullish',0)}, bearish {tc.get('bearish',0)}, "
             f"breakout {tc.get('breakout',0)}, volume tidak biasa {tc.get('unusual_volume',0)} "
             f"({tc.get('bullish',0)/n*100:.0f}% uptrend)")
    # sektor
    sectors: dict[str, list[float]] = {}
    for a in result["all"]:
        sec = a.get("sector")
        if sec and a.get("roc20") is not None:
            sectors.setdefault(sec, []).append(a["roc20"])
    if sectors:
        s = sorted(((k, sum(v) / len(v)) for k, v in sectors.items()), key=lambda x: x[1])
        L.append(f"- **Sektor terkuat:** {s[-1][0]} ({s[-1][1]:+.1f}% 20h); **terlemah:** {s[0][0]} ({s[0][1]:+.1f}% 20h)")
    else:
        L.append("- **Sektor terkuat/terlemah:** N/A (kolom sektor belum ada di data/inputs/fundamentals.csv).")
    L.append(f"- **Sentimen global:** {macro.get('global_sentiment', 'N/A (isi data/inputs/macro.json)')}" +
             (f" (as_of {macro['as_of']})" if macro.get("global_sentiment") and macro.get("as_of") else ""))
    if ff:
        tot = sum(float((g['foreign_buy'] - g['foreign_sell']).iloc[-1]) for g in ff.values())
        L.append(f"- **Net foreign (agregat hari terakhir data, {len(ff)} saham):** Rp {tot/1e9:,.1f} M")
    else:
        L.append("- **Foreign flow:** N/A (data tidak tersedia).")
    return L + [""]


def top_table(cands: list[dict], n: int) -> list[str]:
    L = ["## B. Top Swing Trading Candidates", ""]
    if not cands:
        return L + ["Tidak ada kandidat dengan setup valid hari ini.", ""]
    L += ["| # | Kode | Harga (data) | Skor (cakupan data) | Tren | Entry | TP1 | TP2 | SL | R/R TP2 | Holding | Status |",
          "|---|------|--------------|---------------------|------|-------|-----|-----|----|---------|---------|--------|"]
    for i, a in enumerate(cands[:n], 1):
        p = a.get("plan") if a.get("plan") and a["plan"].get("valid") else None
        if p:
            row = [fmt(p["entry"]), fmt(p["tp1"]), fmt(p["tp2"]), fmt(p["stop"]), f"{p['rr_tp2']:.1f}", f"{p['holding_days'][0]}-{p['holding_days'][1]} hari"]
        else:
            row = ["-"] * 6
        L.append(f"| {i} | **{a['code']}** | {fmt(a['last'])} ({a['as_of']}) | {a['score']['score']:.0f} ({a['score']['coverage_pct']}%) | {a['trend']} | " + " | ".join(row) + f" | **{a['decision']}** |")
    return L + [""]


SESI_BEI = ("Jam perdagangan BEI (verifikasi di idx.co.id): Senin-Kamis sesi 1 09.00-12.00, sesi 2 13.30-15.49; "
            "Jumat sesi 1 09.00-11.30, sesi 2 14.00-15.49; pra-penutupan 15.50-16.00.")


def execution_plan(a: dict) -> list[str]:
    """Panduan waktu eksekusi berbasis aturan (bukan prediksi jam harga tercapai)."""
    p = a.get("plan")
    if not (p and p.get("valid")):
        return []
    lo, hi = p["holding_days"]
    if a["decision"] == "BUY":
        buy = ("Pasang **limit buy** di entry (zona alternatif sebagai batas bawah). Hindari 15 menit pertama (09.00-09.15, spread dan gejolak tinggi); "
               "waktu wajar: 09.15-11.30 atau 13.30-15.30. Jika harga pembukaan sudah lebih dari 0.5 ATR di atas entry, **jangan dikejar**.")
    else:
        buy = ("**Belum masuk.** Tunggu konfirmasi: close harian di atas entry (dengan volume). Cek setelah penutupan 16.00, "
               "lalu pasang limit buy di hari bursa berikutnya mulai 09.15.")
    return [f"- **Waktu masuk:** {buy}",
            f"- **Waktu keluar:** target ditentukan **harga, bukan jam**. Setelah terisi, pasang limit jual TP1 (jual sebagian) dan TP2; order BEI berlaku harian, jadi pasang ulang tiap pagi kecuali broker punya order otomatis. "
            f"Stop loss dinilai dari **close harian**: jika close < {fmt(p['stop'])}, jual di hari berikutnya setelah 09.15 (atau pakai stop/conditional order broker). "
            f"Jika belum kena TP/SL, evaluasi keluar paling lambat di hari bursa ke-{hi} setelah masuk (estimasi {lo}-{hi} hari).",
            f"- _{SESI_BEI}_"]


def detail(a: dict) -> list[str]:
    L = [f"### {a['code']}: {a['decision']} ({a['setup']})", "",
         f"- **Harga terakhir:** {fmt(a['last'])} (data {a['as_of']}); tren {a['trend']}, mingguan {a['weekly']}; RSI {a.get('rsi', 0):.0f}; volume {a.get('vol_ratio', 0):.1f}x rata-rata",
         f"- **Support:** {', '.join(fmt(x) for x in a.get('supports', [])) or '-'} | **Resistance:** {', '.join(fmt(x) for x in a.get('resistances', [])) or '-'}"]
    p = a.get("plan")
    if p and p.get("valid"):
        z = p["entry_zone"]
        L += [f"- **Entry ideal:** {fmt(p['entry'])} | **Zona alternatif:** {fmt(z[0])}-{fmt(z[1])}",
              f"- **TP1:** {fmt(p['tp1'])} (R/R {p['rr_tp1']:.1f}) | **TP2:** {fmt(p['tp2'])} (R/R {p['rr_tp2']:.1f}) | **SL:** {fmt(p['stop'])} (risiko/saham {fmt(p['risk_per_share'])}, ATR {p['atr']:.0f})",
              f"- **Holding:** {p['holding_days'][0]}-{p['holding_days'][1]} hari bursa",
              f"- **Dasar level:** stop di bawah support {fmt(p['nearest_support'])} dikurangi buffer ATR; target kelipatan risiko (1.5R/2.5R)",
              f"- **Pembatalan:** {p.get('invalidation', '-')}"]
        L += execution_plan(a)
        pos = a.get("position")
        if pos and pos["shares"]:
            L.append(f"- **Contoh ukuran posisi:** {pos['lots']} lot (Rp {pos['position_value']:,.0f}); rugi maks bila SL {pos['max_loss_if_stopped']:,.0f} ({pos['risk_pct_of_capital']:.2f}% modal)")
    else:
        L.append("- **Rencana entry:** tidak diberikan (level/data belum memadai atau R/R tidak layak).")
    for n in a.get("notes", []):
        L.append(f"- Catatan: {n}")
    s = a["score"]
    L += ["", f"**Skor {s['score']:.0f}/100** (cakupan data {s['coverage_pct']}%)", ""]
    names = {"technical": "Teknikal 30%", "fundamental": "Fundamental 20%", "flow": "Broker & Foreign flow 20%", "macro": "Makro & Sektor 15%", "news": "Berita & Sentimen 15%"}
    for k, v in s["components"].items():
        sc = "N/A" if v["score"] is None else f"{v['score']:.0f}"
        L.append(f"- {names[k]}: **{sc}**")
        for b in v["basis"][:6]:
            L.append(f"  - {b}")
    return L + [""]


def build_report(result: dict, session: str, cfg: dict, index_df=None, macro=None, ff=None, narrative: str | None = None) -> str:
    top = cfg["report"]["top_n"]
    L = [f"# Laporan Saham BEI: {session}", "", f"Tanggal run: {result['as_of_run']} | Universe {result['universe_size']} | Dianalisis {result['analyzed']} | "
         f"Tidak lolos filter {len(result['filtered_out'])} | Error data {len(result['errors'])}", "", DISCLAIMER, ""]
    if result["stale_cache"]:
        L += [f"> Peringatan: {len(result['stale_cache'])} saham memakai cache lama karena sumber data gagal: {', '.join(result['stale_cache'][:10])}", ""]
    L += action_summary(result)
    L += market_overview(index_df, result, macro or {}, ff or {})
    L += top_table(result["candidates"], top)
    L += ["## C. Detailed Stock Analysis", ""]
    for a in result["candidates"][:top]:
        L += detail(a)
    if narrative:
        L += ["### Narasi AI (Claude)", "", "_Dihasilkan dari data JSON di atas; periksa terhadap tabel._", "", narrative, ""]
    L += ["## D. Bearish Watchlist", "", "_Informasi risiko koreksi; BEI tidak mendukung short selling ritel._", ""]
    if result["bearish"]:
        L += ["| Kode | Harga (data) | Tren | Alasan |", "|------|--------------|------|--------|"]
        for a in result["bearish"][:10]:
            why = []
            if "breakdown" in a["tags"]:
                why.append("breakdown di bawah low 20 hari dengan volume tinggi")
            if a["trend"] == "DOWNTREND":
                why.append("close < SMA50, SMA20 < SMA50 < SMA200")
            if a.get("macd_hist", 0) < 0:
                why.append("histogram MACD negatif")
            L.append(f"| {a['code']} | {fmt(a['last'])} ({a['as_of']}) | {a['trend']} | {'; '.join(why)} |")
    else:
        L.append("Tidak ada.")
    L += ["", "## E. Final Recommendation", ""]
    buys = [a for a in result["candidates"] if a["decision"] == "BUY"]
    buys.sort(key=lambda a: (-(a["score"]["score"]), -a["plan"]["rr_tp2"]))
    if not buys:
        L.append("**Tidak ada setup berstatus BUY yang terkonfirmasi hari ini.** Kandidat WAIT dipantau menunggu konfirmasi; lebih baik tidak masuk daripada memaksa.")
    else:
        others = [a for a in result["candidates"] if a not in buys[:3]]
        for a in buys[:3]:
            p = a["plan"]
            L.append(f"- **{a['code']}** (skor {a['score']['score']:.0f}, {a['setup']}): entry {fmt(p['entry'])}, SL {fmt(p['stop'])}, TP1 {fmt(p['tp1'])}, TP2 {fmt(p['tp2'])}, R/R TP2 {p['rr_tp2']:.1f}. "
                     f"Unggul karena setup terkonfirmasi (volume {a['vol_ratio']:.1f}x, tren {a['trend']}/{a['weekly']}) dengan skor dan R/R tertinggi di antara {len(buys)} kandidat BUY.")
        if others:
            L.append(f"\nKandidat lain ({', '.join(a['code'] for a in others[:6])}) belum berstatus BUY atau skornya lebih rendah.")
    L += ["", "## Keterbatasan data", "",
          "- Broker summary / flow broker: tidak tersedia kecuali Anda menyediakan data berlisensi; kesimpulan 'akumulasi' dari harga-volume hanyalah proksi.",
          "- Komponen N/A dikeluarkan dari skor; lihat 'cakupan data' tiap saham.",
          "- Harga memakai data harian (EOD); tidak ada data 4H/intraday pada konfigurasi default.", ""]
    return "\n".join(L)
