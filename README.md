# Nadi

Nadi mengukur waktu respons 16 endpoint publik setiap 15 menit dari runner GitHub Actions. Ketika satu permintaan melambat, halaman diagnostik memperlihatkan berapa milidetik yang dihabiskan untuk mencari alamat IP, membuka koneksi, menegosiasikan TLS, dan menunggu byte pertama.

![Ikhtisar Nadi dengan status layanan, riwayat 24 pemeriksaan, dan pembagian latensi per fase](screenshots/overview-1440x900.png)

Tangkapan layar ini berasal dari pengukuran lokal. Setiap garis pada kolom riwayat mewakili satu pemeriksaan. Ruang kosong di sebelah kiri berarti belum ada 24 sampel.

| Halaman | Desktop | Ponsel |
| --- | --- | --- |
| Ikhtisar layanan | [1440 × 900](screenshots/overview-1440x900.png) | [390 × 844](screenshots/overview-390x844.png) |
| Diagnostik target | [1440 × 900](screenshots/target-1440x900.png) | [390 × 844](screenshots/target-390x844.png) |
| Insiden dan anomali | [1440 × 900](screenshots/incidents-1440x900.png) | [390 × 844](screenshots/incidents-390x844.png) |
| Perbandingan rencana SQL | [1440 × 900](screenshots/benchmarks-1440x900.png) | [390 × 844](screenshots/benchmarks-390x844.png) |

## Alur pengukuran

```mermaid
flowchart TD
    Schedule["GitHub Actions setiap 15 menit"] --> Probe["Probe Python asyncio"]
    Probe -->|GET| Endpoints["16 endpoint publik"]
    Endpoints -->|Status HTTP dan waktu per fase| Probe
    Probe --> Analysis["Deteksi anomali dan transisi insiden"]
    Analysis -->|Satu transaksi per siklus| PG[("PostgreSQL 18")]
    PG -->|Sampel dan agregat per jam| API["FastAPI"]
    Report["benchmarks/latest.json"] --> API
    API -->|JSON dan Markdown| Web["Next.js 15"]
    Web --> Browser["Browser"]
```

[Probe](backend/nadi/probe/network.py) membuka koneksi baru dengan batas delapan target serentak. Setiap target mendapat waktu maksimal 10 detik, termasuk hingga tiga pengalihan. Sebelum terhubung, probe memeriksa semua alamat hasil resolusi dan menggunakan IP yang sudah divalidasi. Pemeriksaan ini diulang pada setiap pengalihan. Daftar tujuan berasal dari [konfigurasi target](backend/nadi/probe/seeds.py).

| Fase | Awal dan akhir pengukuran | Batas |
| --- | --- | ---: |
| DNS | Pemanggilan `getaddrinfo` sampai daftar alamat tersedia | 3 detik |
| TCP | Upaya membuka soket sampai koneksi terbentuk | 4 detik |
| TLS | Negosiasi TLS sampai koneksi aman siap dipakai. Nilainya nol untuk HTTP biasa. | 4 detik |
| TTFB | Pengiriman permintaan HTTP sampai byte pertama baris status diterima | 8 detik |

`total_ms` menjumlahkan empat fase di seluruh pengalihan. Waktu mengunduh isi halaman atau merendernya di browser berada di luar pengukuran ini.

### Membaca hasil

- **Uptime** menghitung persentase sampel yang sesuai dengan status HTTP yang diharapkan selama 24 jam, 7 hari, atau 30 hari. Misalnya, `GET /` pada `api.osv.dev` pernah merespons 404 meski probe mengharapkan 200. Sampel itu tercatat gagal. Status rute API lain tetap perlu diperiksa terpisah. Gangguan di antara dua pemeriksaan bisa terlewat.
- **Anggaran kesalahan** memperkirakan menit gangguan dari proporsi sampel gagal. Pada SLO 99,9%, anggaran 30 hari adalah 43,2 menit. Burn rate 2 berarti estimasi konsumsi mencapai dua kali anggaran.
- **Insiden** terbuka setelah dua kegagalan berturut-turut dan ditutup setelah dua keberhasilan berturut-turut. Riwayat insiden menyediakan laporan Markdown yang bisa disalin.
- **Lonjakan latensi** dibandingkan dengan sampel sukses pada jam UTC yang sama selama tujuh hari terakhir. Jika jumlahnya kurang dari 20, Nadi memakai 24 jam terakhir. Jika masih kurang dari 20, detektor tetap dalam tahap kalibrasi.

Median dan median absolute deviation (MAD) membuat [baseline](backend/nadi/analytics/anomaly.py) lebih tahan terhadap beberapa respons yang sangat lambat. Simpangan baku dapat membesar setelah lonjakan tersebut dan membuat lonjakan berikutnya lebih sulit terdeteksi. Nadi membatasi MAD efektif setidaknya 5 ms, lalu mensyaratkan skor Z termodifikasi minimal 3,5 dan latensi lebih dari 1,5 kali median. Fase dengan kenaikan relatif terbesar menjadi petunjuk awal saat menyelidiki penyebabnya.

## PostgreSQL dan biaya kueri

[Kueri SQL](backend/nadi/db/queries.py) mengikat nilai lewat parameter psycopg. SQL langsung memudahkan pemeriksaan rencana eksekusi untuk persentil, fungsi jendela, dan batas waktu. Konsekuensinya, perubahan skema dan pemetaan hasil ke model respons perlu diuji bersama.

[Partisi bulanan](backend/sql/001_init.sql) memungkinkan PostgreSQL melewati bulan di luar rentang kueri. Runner memastikan partisi bulan berjalan dan bulan berikutnya tersedia sebelum menulis. Riwayat per jam memakai [materialized view](backend/sql/002_views.sql) untuk jam penuh, sedangkan bagian jam di tepi rentang dihitung dari sampel mentah. Pembacaan lebih ringan dengan tambahan biaya menyegarkan view setelah setiap siklus.

### Hasil EXPLAIN (ANALYZE, BUFFERS)

[Laporan PostgreSQL 18.7](backend/benchmarks/latest.json) dibuat pada 17 Desember 2026 pukul 23.23 UTC. [Skrip benchmark](backend/scripts/benchmark_sql.py) mengisi skema terpisah dengan 250.000 baris sintetis untuk 20 target selama 30 hari. Tabel menampilkan median tiga eksekusi dengan cache hangat. Setiap pasangan menghasilkan baris yang sama.

| Kueri | Sebelum (ms) | Sesudah (ms) | Percepatan | Baris hasil |
| --- | ---: | ---: | ---: | ---: |
| `global_p95_30d` | 135.689 | 0.032 | 4240.28× | 1 |
| `target_hourly_rollup_7d` | 29.021 | 0.115 | 252.36× | 168 |
| `recent_failures_scan` | 307.965 | 13.823 | 22.28× | 68 |

Kueri pertama membaca hasil agregasi 30 hari yang disiapkan khusus untuk benchmark. Kueri kedua membaca agregat per jam. Kueri ketiga tetap membaca sampel mentah dengan indeks dan mengurangi jumlah blok yang ditemukan di cache dari 2.841 menjadi 280. Pembuatan view memerlukan **2371.179 ms** terpisah, termasuk perjalanan data ke klien. Angka percepatan di atas berlaku untuk pembacaan SQL setelah persiapan itu selesai.

## Menjalankan secara lokal

Gunakan Python 3.10, Node.js 26, npm, dan database PostgreSQL 18 kosong dengan izin membuat skema. Contoh berikut menggunakan PowerShell dari direktori utama repositori. Neon dapat dipakai langsung tanpa Docker atau `psql`.

```powershell
python -m venv .venv
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
```

Isi `DATABASE_URL` di `.env` dengan URL PostgreSQL. Pertahankan opsi TLS dari penyedia database. Atur `PROBE_REGION=local` agar hasil dari komputer sendiri dapat dibedakan dari runner. `ADMIN_TOKEN` hanya diperlukan untuk memicu pemeriksaan lewat `POST /api/probe/run` dengan header `X-Admin-Token`. Simpan kedua rahasia di sisi server.

Di terminal pertama, jalankan migrasi, ambil satu siklus pengukuran, lalu mulai API.

```powershell
Set-Location backend
..\.venv\Scripts\python.exe -m nadi.db.migrate
..\.venv\Scripts\python.exe -m nadi.probe.runner --once
..\.venv\Scripts\python.exe -m uvicorn nadi.api.main:app --host 127.0.0.1 --port 8000
```

Periksa [kesehatan API](http://127.0.0.1:8000/api/health) dan [dokumentasi endpoint](http://127.0.0.1:8000/docs). Migrasi dapat dijalankan kembali. Satu siklus mengirim permintaan nyata ke seluruh target aktif.

Di terminal kedua, mulai dari direktori utama.

```powershell
Set-Location frontend
$env:NEXT_PUBLIC_API_BASE_URL = "http://127.0.0.1:8000"
npm ci
npm run dev
```

Buka [ikhtisar](http://localhost:3000/), [diagnostik Cloudflare Trace](http://localhost:3000/targets/cloudflare-trace), [insiden](http://localhost:3000/incidents), atau [benchmark](http://localhost:3000/benchmarks). Next.js memerlukan akses ke Google Fonts saat menyiapkan IBM Plex.

### Verifikasi

Gunakan terminal di direktori utama. Tes integrasi memakai PostgreSQL yang sudah dimigrasikan. Benchmark membuat dan menghapus skema `bench_nadi` miliknya serta mengganti laporan JSON lokal.

```powershell
$env:Path = (Resolve-Path .venv\Scripts).Path + ";" + $env:Path
Set-Location backend
ruff check nadi tests scripts
mypy nadi
pytest -v
python scripts/benchmark_sql.py
Set-Location ../frontend
npm run typecheck
npm run lint
npm test
npm run build
```

## Menjalankan layanan

- **Database dan API.** Migrasikan database tujuan terlebih dahulu. Bangun image dengan `docker build -t nadi-api backend`. Kontainer menjalankan Uvicorn pada port 8000 dan memeriksa `/api/health`. Sediakan `DATABASE_URL` dan, bila diperlukan, `ADMIN_TOKEN` saat runtime. Atur `CORS_ORIGINS` sebagai array JSON berisi origin frontend yang diizinkan.
- **Frontend.** Gunakan `frontend/` sebagai direktori proyek Vercel. Atur `NEXT_PUBLIC_API_BASE_URL` ke origin HTTPS API tanpa akhiran `/api` sebelum build. Variabel berawalan `NEXT_PUBLIC_` hanya boleh berisi informasi publik.
- **Pengukuran terjadwal.** Simpan `DATABASE_URL` sebagai secret GitHub Actions untuk [workflow probe](.github/workflows/probe-cron.yml). Jadwal `7,22,37,52 * * * *` meminta satu siklus setiap 15 menit, mulai menit ke-7 setiap jam UTC. [GitHub dapat menunda atau melewatkan eksekusi](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule), terutama saat pergantian jam. Periksa waktu eksekusi aktual di Actions dan `last_sweep_at` di API. [CI](.github/workflows/ci.yml) memakai PostgreSQL 18 sementara untuk tes.

### Memeriksa cakupan probe selama 24 jam

Job yang sukses menunjukkan bahwa satu siklus selesai. Untuk mengetahui apakah setiap interval terisi, jalankan [pemeriksa cron](backend/scripts/verify_cron.py) dari direktori utama dengan GitHub CLI yang sudah login dan koneksi ke database yang dipakai workflow. Pilih waktu mulai pada menit terjadwal, sekurangnya 24 jam yang lalu.

```powershell
Set-Location backend
..\.venv\Scripts\python.exe -m scripts.verify_cron --start 2026-12-20T00:07Z
```

Pemeriksa membagi satu hari menjadi 96 interval berdasarkan waktu pembuatan event `schedule`. Untuk setiap run yang sukses, pemeriksa mencari satu siklus dari region `github-us` yang memuat 16 target berbeda selama run tersebut berlangsung. Eksekusi manual tidak mengisi interval yang kosong. Exit code 0 berarti setiap interval berisi tepat satu run yang sukses dan cocok dengan data PostgreSQL. Jeda terpanjang dihitung dari waktu penyimpanan aktual.
