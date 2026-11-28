# Automasi Braille V2

Sistem orkestrasi konversi dokumen PDF *digital-born* menjadi berkas cetak timbul Braille siap emboss (`.pef` dan `.brf`) yang mematuhi **Ejaan Braille Bahasa Indonesia (EBI) Tingkat 1** berdasarkan **Kepmendiknas No. 53/U/2000**, dilengkapi modul **Automated Structural QC** (*read-only*) dan *dashboard* pemantauan web.


## Arsitektur Pipeline

```text
PDF Digital-Born
  -> [Worker GPU] Marker v2.2.0 (--mode no_ocr) -> JSON
  -> [Worker CPU] Parser Semantik (cleaners.py, builder.py, json_to_xhtml.py) -> XHTML
  -> [Worker CPU] DAISY Pipeline 2 (html-to-pef + layout.scss + id-g1.utb) -> PEF / BRF
  -> [Worker CPU] Auditor QC v2 (pef_auditor.py, read-only) -> qc_report.json & dual_view_*.txt

```


## Fitur Utama

* **Single Source of Truth (SSOT):** Seluruh *path*, konstanta grid (`39x27`), margin jilid *duplex* (`4` sel), dan token intervensi EBI terpusat di `app/core/config.py`. Satu mesin *back-translation* (`EBIBrailleDecoder` di `app/qc/pef_auditor.py`) digunakan bersama oleh Dual-View QC dan Preview Web (`app/preview/pef_to_clean_text.py`).
* **Intervensi EBI Tingkat 1:**
  * Kalimat kapital penuh ($\ge 3$ kata) via token `^` (`6-6-6`) dan `~` (`6-6`), sedangkan judul kapital penuh mempertahankan `6-6` per kata (Bagian C.14 & D.8).
  * Penandaan kursif/penekanan via token Unicode PUA `\ue001` (1–3 kata) dan `\ue002`...`\ue001` ($\ge 4$ kata) (Bagian C.15).
  * Pelindung `nonumsign` (`⠰`), *stateful smart quotes*, pemisah ribuan/desimal EBI, serta verbalisasi simbol satuan umum (`%`, `°`, `²`, `³`).

* **Tata Letak Cetak Timbul (`resources/layout.scss`):**
  * Margin jilid *duplex* (`:right` kiri / `:left` kanan), penomoran Romawi (`frontmatter`) $\rightarrow$ Arab (`mainmatter`), garis pemisah halaman referensi (`print-page-end` + `:top-of-page`), Daftar Isi dinamis berspasi ganda (`\00A0\00A0`), dan tabel adaptif 2 kondisi (`_tables.scss`).

* **Automated Structural QC (`app/qc/pef_auditor.py` v2.0):**
  * Memvalidasi dimensi grid `39x27`, kebersihan Braille 6-titik (`U+2800`–`U+283F`, mendeteksi *fallback* 7/8-titik Liblouis), urutan nomor halaman, margin *duplex*, format spasi ganda TOC, deteksi halaman kosong, dan keutuhan angka berpenghubung lintas baris.
  * Evaluasi akurasi *Character Error Rate* (CER) di `app/qc/evaluator.py` dan skrip CLI `run_accuracy_test.py`.


## Prasyarat

* Python 3.12+ (`.venv`)
* Redis server (broker & backend Celery)
* DAISY Pipeline 2 Web Service aktif di `http://localhost:8181/ws` (atau atur via `DAISY_API_URL` di `.env`)
* Liblouis CLI (`lou_translate`, `lou_checkyaml`) untuk verifikasi tabel `.utb`


## Menjalankan Layanan

1. Salin dan sesuaikan variabel lingkungan pada `.env` (`REDIS_URL`, `DAISY_API_URL`, dll.).
2. Jalankan seluruh layanan secara bersamaan di WSL + Windows Terminal:
```bash
./start.sh

```
Layanan yang dijalankan:
* **FastAPI:** `http://localhost:8000` (Dashboard UI di `/`, REST API di `/api/v1/*`)
* **Worker GPU:** antrean `heavy_gpu_queue` (Marker v2.2.0, `concurrency=1`)
* **Worker CPU:** antrean `light_cpu_queue` (Parser XHTML, DAISY Pipeline 2, Auditor QC, `concurrency=4`)
* **Celery Beat:** *garbage collection* berkala untuk berkas *runtime* (`> 24 jam`), jadwal tersimpan di `data/celerybeat-schedule`


## Pengujian Otomatis

```bash
# 1. Unit test parser, builder, & auditor PEF v2
pytest tests/

# 2. Validasi tabel Liblouis id-g1.utb (forward & simetris)
lou_checkyaml tests/indonesia-g1-forward.yaml
lou_checkyaml tests/indonesia-g1-both.yaml

# 3. Audit struktural & CER lewat CLI (otomatis memilih output terbaru atau tentukan task_id)
python3 run_accuracy_test.py

```


## Batasan Ruang Lingkup

* Sistem berfokus pada PDF *digital-born* (ekstraksi teks langsung tanpa OCR) dan **Braille Bidang Bahasa Indonesia Tingkat 1**.
* Notasi matematika spasial/terstruktur (pecahan bertingkat, akar, pangkat kompleks, MathML/LaTeX) berada di luar cakupan sistem; simbol tak terdaftar akan tertangkap otomatis oleh auditor sebagai *fallback* 7/8-titik (`FAIL`) untuk tinjauan manual.