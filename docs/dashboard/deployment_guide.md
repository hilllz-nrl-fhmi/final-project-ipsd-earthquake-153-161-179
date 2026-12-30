# Panduan deployment dashboard QuakeScope

## Struktur aplikasi

`app.py` mengatur Streamlit navigation, filter global, tema, dan pemanggilan dinamis `src.views`. Query PostgreSQL terpusat pada `src/database/queries.py`; konfigurasi koneksi di `src/database/connection.py`. Halaman comparison menggunakan agregat query yang tersedia dan cache query aplikasi.

## Persiapan lokal

Gunakan Python yang memenuhi `requires-python` dalam `pyproject.toml`, lalu instal uv sesuai lingkungan Anda. Dari root repository:

```bash
uv sync
uv run pytest -q
uv run streamlit run app.py
```

## Streamlit Secrets

Sediakan secrets melalui mekanisme secret manager platform, jangan commit file berisi nilai rahasia. `src/database/connection.py` membaca satu secret bernama `NEON_DATABASE_URL`; gunakan placeholder berikut:

```toml
NEON_DATABASE_URL = "postgresql://<READ_ONLY_USER>:<SECRET_VALUE>@<NEON_HOST>/<DATABASE_NAME>?sslmode=require"
```

Pastikan akun database yang dipakai dashboard hanya memiliki hak baca sesuai kebijakan database. Jangan menaruh kredensial atau connection string asli di repository atau screenshot.

## Streamlit Community Cloud

1. Hubungkan repository dan pilih branch yang akan dideploy.
2. Pilih `app.py` sebagai entry point dan pastikan konfigurasi Python/dependency tersedia.
3. Masukkan secrets melalui pengaturan aplikasi Cloud menggunakan format yang sesuai modul koneksi.
4. Deploy dan periksa log build/runtime; jangan menganggap deployment berhasil sebelum status aplikasi sehat dan halaman dapat dibuka.
5. Verifikasi Overview, empat halaman lama lainnya, filter global, dan Earthquake Comparison.

## Verifikasi setelah deployment

Periksa halaman dan navigasi lama, terapkan filter, bandingkan rentang satu hari dan rentang berbeda durasi, pastikan grafik, tabel, serta unduhan CSV tersedia. Uji rentang tanpa hasil dan pastikan pesan aman tidak mengungkap kredensial. Periksa bahwa pilihan filter tetap ada setelah berpindah halaman.

## Rollback

Jika regresi muncul, catat branch/revisi yang sedang berjalan dan error tanpa membagikan secrets. Pulihkan revisi aplikasi stabil melalui workflow Git/deployment yang dikelola tim, lalu verifikasi lima halaman lama dan koneksi baca dashboard. Jangan mengubah database untuk rollback kode aplikasi.

## Troubleshooting

- **Secrets tidak terbaca:** cocokkan nama dan struktur secrets dengan parser konfigurasi koneksi; simpan melalui secret manager lalu restart/redeploy.
- **Koneksi gagal:** periksa host, TLS, allowlist jaringan, status Neon, dan hak baca akun. Detail driver dapat berisi informasi sensitif, jadi bagikan pesan aman saja.
- **Build gagal:** periksa versi Python dan dependency terhadap `pyproject.toml` serta log build.
- **Tidak ada hasil:** cek cakupan tanggal dataset dan filter global; tanggal comparison memakai UTC.
- **Grafik kosong:** pastikan periode memiliki data dan agregat query tersedia; grafik kosong dapat menjadi hasil yang valid.
