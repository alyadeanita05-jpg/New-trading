# IDX Swing Trading Analyst

Sistem screening dan analisis swing trading (holding 3 hari sampai 4 minggu) untuk saham BEI. Python menghitung semua angka (indikator, level, skor, backtest); Claude hanya menulis narasi dari data yang sudah dihitung dan dilarang menambah fakta.

> Alat bantu riset, **bukan nasihat investasi**. Skor bukan probabilitas profit. Tidak ada auto-buy/auto-sell.

## Mulai cepat

```bash
pip install -r requirements.txt
cp config.example.yaml config.yaml          # sesuaikan modal, biaya, provider
python -m pytest -q                          # 21 tes (memakai data sintetik)
python -m idx_analyst screen --session closing --no-ai
python -m idx_analyst backtest --codes BBCA,BBRI,TLKM --days 1500
python -m idx_analyst evaluate               # evaluasi rekomendasi lama
python -m idx_analyst check-day              # hari bursa atau bukan
```

Laporan ditulis ke `reports/YYYY-MM-DD_<sesi>.md`, riwayat rekomendasi ke `data/history.sqlite`.
Untuk narasi AI: `export ANTHROPIC_API_KEY=...` (tanpa `--no-ai`).

## Apa yang sudah berfungsi

| Fitur | Status |
|---|---|
| Harga harian (Yahoo, tidak resmi) atau CSV, cache + fallback bertanda | Ada |
| MA 20/50/100/200, RSI, MACD, Bollinger, ATR, OBV, A/D, volume, candlestick, Fibonacci, pivot S/R | Ada |
| Tren harian + konfirmasi mingguan (resample dari harian) | Ada |
| Screening: bullish, bearish, breakout, pullback, volume tidak biasa, momentum kuat, proksi akumulasi, undervalued (butuh data fundamental) | Ada |
| Filter likuiditas, harga minimum, hari tanpa volume, volatilitas, data usang | Ada |
| Entry, zona alternatif, TP1, TP2, SL, R/R, holding, alasan, kondisi batal (pembulatan sesuai fraksi harga BEI) | Ada |
| Keputusan BUY / WAIT / AVOID dengan aturan eksplisit | Ada |
| Skor 0-100 (30/20/20/15/15) dengan N/A transparan dan normalisasi bobot | Ada |
| Laporan harian A-E, riwayat SQLite, evaluasi hasil | Ada |
| Backtest tanpa look-ahead, biaya + slippage, per setup dan per rezim IHSG | Ada |
| Position sizing berbasis risiko per transaksi (lot 100) | Ada |
| Jadwal 07.00 / 12.00 / 16.30 WIB via GitHub Actions, hanya hari bursa | Ada (perlu diaktifkan) |
| Narasi dan skor sentimen berita via Claude | Ada (perlu `ANTHROPIC_API_KEY`) |

## Keterbatasan yang harus Anda ketahui

- **Broker summary / flow broker: tidak tersedia.** Tidak ada sumber gratis yang legal dan andal. Komponen "Broker & Foreign Flow" bernilai N/A kecuali Anda mengisi `data/inputs/foreign_flow.csv` dari sumber berlisensi. "Proksi akumulasi" hanya dari harga-volume.
- **Fundamental, makro, berita:** diisi lewat `data/inputs/*` (lihat berkas `*.example.*`). Tanpa data, komponen N/A dan dikeluarkan dari skor (lihat "cakupan data" di laporan). Fetcher berita otomatis belum ada.
- **Yahoo Finance** memakai endpoint tidak resmi tanpa SLA. Untuk penggunaan serius, tulis provider berlisensi dengan antarmuka `PriceProvider` (`idx_analyst/data/providers.py`).
- **Data 4H/intraday** tidak ada; "monitoring 12.00 WIB" membandingkan harga harian terbaru dengan level rencana.
- **Kalender BEI:** `data/idx_holidays.txt` baru berisi libur tetap. Tambahkan libur keagamaan dan cuti bersama dari kalender resmi IDX.
- **Survivorship bias:** `data/universe.csv` hanya contoh saham likuid yang masih tercatat (perlu Anda verifikasi). Backtest dengan universe seperti itu cenderung terlalu optimistis; tambahkan saham yang sudah delisting bila punya datanya.
- Pengujian memakai **data sintetik**. Belum ada hasil backtest pada data pasar nyata; jalankan sendiri sebelum mempercayai strategi mana pun.

Detail desain: [ARCHITECTURE.md](ARCHITECTURE.md). Rencana lanjutan: [ROADMAP.md](ROADMAP.md).
