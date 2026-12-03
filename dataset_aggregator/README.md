# Dataset Aggregator — LAPTOPEX

Folder khusus untuk mengumpulkan, menormalkan, memvalidasi, dan menggabungkan katalog laptop dari beberapa sumber terbuka tanpa duplikat berlebih.

## Sumber Data yang Didukung

1. **Toko & Distributor Indonesia Terbuka** *(prioritas tertinggi — harga IDR aktual + link produk)*:
   - `kliknklik` → `kliknklik.com` (listing cepat `/shop/` 64 produk/halaman + spesifikasi lengkap + harga IDR)
   - `anugrahpratama` → `anugrahpratama.com` (listing kategori Notebook & Laptop Gaming + filter AIO/non-harga)
   - `itgaleri` → `itgaleri.com` (kategori Laptop + JSON-LD spesifikasi lengkap)
   - `agres` → `agres.id` (sitemap produk + JSON-LD + filter URL & breadcrumb Laptop, dilengkapi *circuit breaker* per domain)
2. **Katalog Referensi Lintas Era & Global** *(melengkapi ribuan model klasik hingga terbaru + kolom berat)*:
   - `legacy` → dataset bawaan [laptop_price.csv](file:///D:/Project/ir/Information-Retrieval-7/data/raw/laptop_price.csv) (1.275 entri historis)
   - `public` → 4 katalog CSV publik terverifikasi di GitHub (PcComponentes/`alexeygrigorev`, Amazon US `amazon_milad` & `amazon_juju`, Flipkart India `flipkart_manjit`) — di-cache otomatis di `dataset_aggregator/cache/`
   - `external` → semua file `*.csv` tambahan yang Anda taruh di folder `dataset_aggregator/external/`
   - Pada proses penggabungan (`deduplicator.py`), **harga IDR toko Indonesia (`toko_indonesia`) selalu mengalahkan** harga estimasi katalog (`estimasi_katalog`).

## Cara Pakai

### 1. Uji Coba Cepat (Ambil ~10 Laptop per Sumber Online)
```powershell
python dataset_aggregator/run_aggregate.py --limit 10
```

### 2. Pengambilan Katalog Penuh (Ribuan Laptop Lintas Toko & Katalog Global)
Semua sumber dijalankan dan digabung otomatis dengan jeda sopan `1.0s` per domain, log progres *real-time*, dan proteksi *circuit breaker* (`--max-errors 4`):
```powershell
python dataset_aggregator/run_aggregate.py
```
Opsi tambahan:
- `--sequential` : jalankan sumber online satu per satu
- `--max-errors 4` : batas error/timeout beruntun sebelum domain dilewati otomatis
- `--refresh` : abaikan cache lokal dan unduh ulang harga terbaru

Hasil bersih disimpan di:
- `dataset_aggregator/output/laptops_aggregated.csv`
- `dataset_aggregator/output/report.json`

Halaman/CSV yang sudah diunduh disimpan sementara di `dataset_aggregator/cache/` (otomatis diabaikan Git), sehingga pengulangan atau perubahan aturan `normalizer.py` berlangsung sangat cepat tanpa mengunduh ulang.

### 3. Preview di Aplikasi Web / CLI (Tanpa Mengubah Dataset Lama)
Di **Command Prompt (`cmd`)**:
```bat
set DATA_MODE=aggregated
python app.py
```
Atau di **PowerShell**:
```powershell
$env:DATA_MODE="aggregated"
python app.py
```
Mode CLI interaktif:
```bat
set DATA_MODE=aggregated
python main.py
```
Untuk kembali ke dataset utama sebelumnya (`legacy`), cukup buka terminal baru atau set `DATA_MODE=legacy`.

### 4. Menambah Dataset CSV Eksternal (Opsional)
Taruh file CSV dari Kaggle atau sumber lain ke `dataset_aggregator/external/`, lalu jalankan ulang:
```powershell
python dataset_aggregator/run_aggregate.py
```
Kolom yang otomatis dikenali antara lain `brand`/`Company`, `name`/`Product`/`Model`/`Title`, `cpu`/`Cpu`/`Processor`/`CPU_Model`, `ram`/`Ram`, `storage`/`Memory`/`Disk`, `gpu`/`Gpu`/`Graphics`, `display`/`ScreenResolution`/`Inches`, `os`/`OpSys`, `weight`/`Weight`, dan `price_idr`/`Price_usd`/`Price($)`/`Price_euros`/`Price_inr`/`Price`.
