# Panduan Earthquake Comparison

## Tujuan dan penggunaan

Halaman ini membandingkan agregat kejadian gempa pada dua rentang tanggal UTC. Pilih tanggal awal dan akhir untuk Periode A dan B, lalu tekan **Bandingkan Periode**. Tanggal akhir mencakup satu hari penuh. Default memilih dua blok berurutan dengan durasi yang sama bila cakupan dataset mencukupi. Tombol **Reset Perbandingan** memulihkan pilihan awal.

Tanggal global hanya digantikan pada halaman ini; filter wilayah, rentang dan kategori magnitudo, kedalaman, tsunami, alert, dan event type tetap berasal dari filter global. Hasil mencakup total, rata-rata per hari kalender, magnitudo, kedalaman, tsunami flag, jumlah wilayah, grafik aktivitas menurut urutan hari, kategori, top-N wilayah, dan jam UTC.

## Rumus dan interpretasi

- Selisih = nilai Periode B − nilai Periode A.
- Perubahan (%) = (B − A) / A × 100. Jika A nol, persentase tidak terdefinisi dan ditampilkan kosong.
- Rata-rata kejadian harian memakai jumlah hari kalender, termasuk hari tanpa kejadian.
- Saat durasi berbeda, bandingkan rata-rata harian. Periode tumpang tindih diberi peringatan.
- Tsunami flag adalah nilai flag pada data USGS dan tidak memastikan tsunami aktual.
- Top-N wilayah hanya menampilkan wilayah yang dikembalikan query; kategori yang tidak muncul tidak dianggap nol.

## Skenario pengujian

Uji mencakup selisih naik/turun, pembagi nol, nilai kosong, satu hari, perbedaan durasi, pergantian tahun, tahun kabisat, validasi rentang, periode kosong, hari tanpa kejadian, filter global, flag tsunami, overlap, navigasi, reset, tabel/CSV, dan kondisi tanpa hasil. Jalankan `uv run pytest tests/test_comparison.py tests/test_comparison_ui.py -v`.

## Screenshot laporan

1. Jalankan dashboard dengan data yang tersedia dan buka **Earthquake Comparison**.
2. Atur filter global yang akan dilaporkan, kemudian pilih kedua rentang UTC dan tekan **Bandingkan Periode**.
3. Ambil screenshot yang menampilkan rentang tanggal dan ringkasan/tabel; ambil screenshot tambahan untuk setiap grafik agar label terbaca.
4. Sertakan zona UTC dan jelaskan filter global yang aktif. Jangan tampilkan kredensial dari konfigurasi lokal.

## Keterbatasan analisis

Halaman ini mendeskripsikan snapshot agregat yang tersimpan di database. Hasil dipengaruhi cakupan dan filter dataset, durasi periode, dan query top-N untuk wilayah. Perbandingan tidak memprediksi gempa dan tidak menyimpulkan penyebab aktivitas.
