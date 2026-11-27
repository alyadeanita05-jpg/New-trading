# Arsitektur

```
data/providers.py  ->  indicators.py  ->  analysis.py  ->  scoring.py  ->  pipeline.py  ->  report.py
 (OHLCV: yahoo/csv)    (kausal)          (tren, tag,        (0-100,          (ranking)        (Markdown)
                                          setup, plan)       N/A aware)            |
data/inputs.py (fundamental, foreign flow, makro, berita: CSV/JSON)                 +--> history.py (SQLite) --> evaluate
                                                                                    +--> ai.py (Claude: narasi/sentimen)
backtest.py: memakai analysis.analyze_stock pada irisan data sampai t (aturan yang sama dengan live)
cli.py: screen | monitor | backtest | evaluate | check-day;   .github/workflows/schedule.yml: penjadwalan
```

## Keputusan desain

- **Satu logika untuk live dan backtest.** `analyze_stock` dipanggil pada `d.iloc[:t+1]`, sehingga hasil backtest memakai kode yang sama dengan rekomendasi harian. Tes `test_analysis_future_independent` dan `test_indicators_causal` menjaga tidak ada look-ahead.
- **Pivot S/R terkonfirmasi.** Pivot di bar i baru dihitung setelah k bar berikutnya ada.
- **Level tidak asal.** Stop = support terdekat di bawah entry minus buffer ATR (minimal 1 ATR, maksimal 3 ATR; jika lebih jauh, tidak ada rencana/WAIT). TP1/TP2 = 1.5R dan 2.5R, dibulatkan ke fraksi harga BEI. Resistance di antara entry dan TP1 mencegah BUY.
- **Keputusan:** BUY hanya bila setup terkonfirmasi (breakout: close di atas high 20 hari + volume >= 1.5x + close di sepertiga atas bar, tidak overbought; pullback: tren naik + dekat MA/Fibonacci + candle konfirmasi), lolos filter, R/R TP2 >= 2, dan tidak terhalang resistance. Reversal (counter-trend) selalu WAIT. AVOID: tren turun, gagal filter likuiditas/volatilitas.
- **Skor:** teknikal dihitung dari 6 sub-komponen transparan; komponen tanpa data = N/A dan bobot dinormalisasi ulang; `coverage_pct` selalu ditampilkan.
- **Backtest konservatif:** order limit berlaku 3 hari, stop didahulukan bila stop dan target tersentuh di bar yang sama, partial 50% di TP1 lalu stop ke breakeven, biaya + slippage tiap sisi, satu posisi per saham.
- **AI:** Claude menerima JSON hasil hitung dan tidak boleh mengubah angka. Tanpa API key, laporan tetap lengkap.
- **Keamanan:** tidak ada koneksi broker; tidak ada eksekusi order.
