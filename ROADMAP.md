# Roadmap

## Fase 1: selesai (v0.1)
Pipeline harian, indikator, screening, rencana entry/TP/SL, skor, laporan A-E, riwayat, backtest, jadwal, narasi Claude, tes.

## Fase 2: validasi dengan data nyata (prioritas tertinggi)
1. Jalankan `backtest` pada universe luas (idealnya termasuk saham delisting) dan simpan hasilnya. Ubah parameter hanya dengan validasi out-of-sample.
2. Verifikasi `data/idx_holidays.txt` terhadap kalender resmi IDX.
3. Bandingkan harga provider dengan sumber resmi untuk beberapa saham (cek penyesuaian split/dividen).

## Fase 3: data yang belum ada
1. Provider berlisensi untuk harga + broker summary + foreign flow (adapter `PriceProvider` dan loader `foreign_flow`).
2. Fundamental otomatis dari laporan keuangan (IDX/vendor) ke `fundamentals.csv`.
3. Fetcher berita: keterbukaan informasi IDX, siaran pers BI/OJK, RSS media; hasil masuk `news.json`, lalu `ai.score_news`.
4. Data makro otomatis (BI Rate, USD/IDR, Fed, komoditas) ke `macro.json`.

## Fase 4: peningkatan analisis
- Data 4H/intraday untuk multi-timeframe sebenarnya.
- Deteksi aksi korporasi/suspensi/UMA dari pengumuman IDX untuk filter risiko.
- Backtest portofolio (batas posisi bersamaan, kapasitas modal) dan walk-forward optimization.
- Dashboard (mis. Streamlit) dan notifikasi.
