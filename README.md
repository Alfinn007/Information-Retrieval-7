# LAPTOPEX — Sistem Rekomendasi Laptop (IR-7)

Sistem *Information Retrieval* berbahasa Indonesia untuk rekomendasi laptop berbasis **Protected Indonesian Stemming (PySastrawi)**, **Expanded Dictionary Query Expansion (635 entri / 10.255 frasa)**, **Rule-Based Constraint Parsing**, dan **TF-IDF Cosine Similarity + Hybrid Ranking** di atas **1 korpus tunggal terpadu berisi 7.373 laptop unik**.

## Arsitektur Pipeline IR

1. **Korpus Tunggal Terpadu (`dataset_aggregator/`, `src/repository.py`)**: Menyatukan, menormalkan, memvalidasi, dan mendeduplikasi `10.888` baris mentah lintas 4 toko resmi Indonesia (KliknKlik, Agres.id, IT Galeri, AnugrahPratama) dan katalog referensi global menjadi **7.373 dokumen laptop unik** (38 merek, 36 keluarga seri, 6 kategori).
2. **Preprocessing & Protected Indonesian Stemming (`src/preprocessor.py`, `src/config.py`)**: Case folding, 8 aturan regex normalisasi teknis (`core i5` → `i5`, `16 gb` → `16gb`, `full hd` → `fhd 1920x1080`, `flash storage` → `ssd`, `15.6"` → `15.6 inch`), stemming Bahasa Indonesia berbasis **PySastrawi (Nazief & Adriani)** dengan `@lru_cache` dan proteksi **200 token teknis/merek/alfanumerik** (`PROTECTED_TECH_TOKENS`), serta penyaringan **72 stopword** dua tahap.
3. **Constraint Parsing & Negasi (`src/constraints.py`, `src/intents.py`)**:
   - Menangani klausa negasi terlebih dahulu (`tanpa HDD`, `bukan laptop gaming`, `nggak buat gaming`, `bukan Asus`).
   - Mengekstrak batasan terstruktur: rentang/multi-klausa harga, RAM minimum/maksimum, SSD vs HDD vs total storage, bobot (`kg`), ukuran layar (`±0.6 inch`), OS (`Windows 11`, `macOS`, `Linux`, dll.), CPU (`Core Ultra`, `Apple M1–M4`, `Core i3–i9`, `Ryzen`), GPU (`RTX 4060`, `GTX`, `Quadro`, `Arc`), merek (`OR` & negasi), serta 36 keluarga seri produk (`ThinkPad`, `ROG`, `TUF`, `LOQ`, `Victus`, `MacBook`, `XPS`, dll.).
   - Mendukung deteksi intent *stem-aware* dan menandai asumsi sistem (`source: "system_assumption"`) secara transparan.
4. **Expanded Query Expansion (`src/expander.py`, `data/dictionary/expansion_dict.json`)**: Memuat **635 entri dasar** yang berkembang menjadi **10.255 frasa pencocokan** di memori dengan metode *longest-first* + *stem-aware fallback matching* dan proteksi constraint.
5. **TF-IDF Sublinear & Hybrid Ranking (`src/engine.py`)**:
   - Matriks TF-IDF sublinear berdimensi **7.373 × 6.300** (`sublinear_tf=True`) dengan tokenisasi preservasi desimal (`1.2kg`, `15.6`).
   - Penggabungan vektor `q_vec = v_base + 0.5 · v_exp`, *hard constraint mask* tanpa relaksasi pada kueri mustahil, pemeringkatan hibrid (*relevansi / quality_scores*, *affordability*, *lightness*), serta *Variant Grouping*.

## Instalasi & Menjalankan

```bash
pip install -r requirements.txt
python app.py       # Web Server Flask (http://localhost:5000)
python main.py      # Antarmuka CLI interaktif
```

## Pengujian & Evaluasi Otomatis

```bash
pytest -v                                  # 113 kasus uji Python (6 suite)
node tests/test_frontend_js.mjs            # 6 skenario uji frontend JavaScript
python evaluation/auto_rubric_evaluator.py # Ablasi 3 mode (30 kueri) + Precision@5 & nDCG@5
```

### Ringkasan Hasil Evaluasi Ablasi (30 Kueri Uji: 28 Layak + 2 Mustahil)

| Mode | Query Coverage | Precision@5 (rel ≥ 1) | Precision@5 (rel == 2) | nDCG@5 | Pelanggaran | Tolak Mustahil |
|---|---:|---:|---:|---:|---:|---:|
| `no_expansion` (Baseline) | 11/28 (39,3%) | 0,3929 | 0,3214 | 0,3771 | 0 | 2/2 (100%) |
| `stemming_only` | 11/28 (39,3%) | 0,3929 | 0,3214 | 0,3771 | 0 | 2/2 (100%) |
| `with_expansion` (LAPTOPEX Penuh) | **28/28 (100,0%)** | **1,0000** | **0,8357** | **0,9748** | **0** | **2/2 (100%)** |
