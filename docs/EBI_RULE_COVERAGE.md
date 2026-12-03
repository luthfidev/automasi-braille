# Matriks Cakupan Aturan EBI & Adaptasi Teknis — Automasi Braille V2

Dokumen ini memisahkan secara tegas antara ketentuan yang mengacu pada **Lampiran Kepmendiknas No. 53/U/2000 (Sistem Braille Indonesia Grade 1)** dengan **adaptasi teknis / konvensi cetak modern** pada sistem, beserta bukti pengujian otomatis dan batasan input operasional.

## 1. Ringkasan Verifikasi Otomatis

| Lapisan Pengujian | Perintah | Cakupan |
| :--- | :--- | :--- |
| Unit Test Python | `pytest tests/` | 28 kasus uji (`test_builder`, `test_cleaners`, `test_layout_generator`, `test_pef_auditor`, `test_evaluator`, `test_structure_evaluator`) |
| Uji Tabel Translasi Liblouis | `lou_checkyaml tests/indonesia-g1-forward.yaml` & `indonesia-g1-both.yaml` | 25 kasus uji (18 *forward*, 7 *symmetrical*) |
| Audit Struktural PEF (Read-Only) | `python3 run_accuracy_test.py <task_id>` | 10 item *checklist* kualitas pada 100% halaman `.pef` |
| Evaluasi Eksternal (Ground Truth) | `python3 run_accuracy_test.py <task_id> --gt-brf ... --gt-structure ...` | CER, WER (mendukung *multi-file split* Romawi+Arab), Precision, Recall, F1-Score, Confusion Matrix |

---

## 2. Ketentuan Mengacu Lampiran Kepmendiknas No. 53/U/2000 (EBI Grade 1)

| Kategori | Ketentuan | Komponen Implementasi | Verifikasi |
| :--- | :--- | :--- | :--- |
| **Alfabet & Angka Arab** | Huruf `a–z`, digit `1–0` diawali indikator angka `⠼` (`3456`) | `resources/id-g1.utb` | `indonesia-g1-both.yaml`, `indonesia-g1-forward.yaml` |
| **Desimal, Ribuan, & Modus Angka** | Koma desimal (`⠨`), titik ribuan (`⠂`), penjaga modus angka (`.`, `,`, `:`, `-`, `/`) | `resources/id-g1.utb` | `indonesia-g1-forward.yaml` |
| **Pelindung Tanda Huruf (`nonumsign`)** | Sisipan `⠰` (`text-transform: none`) antara angka dan huruf `a–j` (`5a`) | `app/parser/cleaners.py`, `resources/layout.scss` | `test_builder.py`, DAISY probe |
| **Tanda Baca Standar** | Titik, koma, titik koma, titik dua, tanya, seru, kurung (`⠶`), petik ganda/tunggal, apostrof (`⠄`), elipsis (`⠄⠄⠄`), pisah (`⠤⠤`), miring (`⠌`) | `resources/id-g1.utb`, `app/parser/cleaners.py` | `test_cleaners.py`, `indonesia-g1-both.yaml` |
| **Kapitalisasi Huruf, Kata, & Kalimat** | Awal huruf (`⠠`), satu kata (`⠠⠠`), kalimat $\ge 3$ kata (`⠠⠠⠠` ... `⠠⠠`), serta pola campuran garis miring (`SMP/MTs`) via token PUA `\ue003`/`\ue004` | `app/parser/cleaners.py`, `resources/id-g1.utb` | `test_cleaners.py`, `indonesia-g1-forward.yaml` |
| **Tanda Kursif** | 1–3 kata (`⠨` per kata) dan $\ge 4$ kata (`⠨⠨` awal ... `⠨` akhir) via token PUA `\ue001`/`\ue002`; melewati teks kapital penuh dan *caption* | `app/parser/cleaners.py`, `resources/id-g1.utb` | `test_cleaners.py`, `indonesia-g1-forward.yaml` |
| **Judul / Heading (Bagian D.8)** | Rata tengah tanpa bingkai kotak secara *default* (opsi `heading_box` bersifat *opt-in* non-EBI D.8) | `resources/layout.scss`, `app/core/layout_generator.py` | `test_layout_generator.py` |
| **Garis Tutup Akhir Naskah (Bagian D.15)** | Titik 2-5 (`⠒`) sepanjang maksimal 2/3 lebar area konten, diletakkan simetris di tengah (`hr.final-border`) | `app/parser/json_to_xhtml.py`, `app/core/layout_generator.py` | `test_layout_generator.py`, DAISY probe |
| **Garis Pemisah Halaman Cetak** | Deretan titik `3-6` (`⠤`) + nomor halaman referensi cetak (`margin-top: 0; margin-bottom: 1;`), disembunyikan pada `:top-of-page` | `app/parser/json_to_xhtml.py`, `resources/layout.scss` | `pef_auditor.py` |

---

## 3. Adaptasi Teknis, Kalibrasi Perangkat, & Konvensi Cetak Modern

| Komponen | Spesifikasi Sistem | Catatan Pembeda terhadap Kepmendiknas No. 53/U/2000 |
| :--- | :--- | :--- |
| **Grid & Margin Jilid Dinamis** | Default `39x27`, margin jilid `4` sel (*duplex* ganjil kiri / genap kanan), dapat diubah dinamis (termasuk *simplex*) | Pedoman D.1 memakai satuan fisik (inci/cm); `39x27` margin `4` sel adalah kalibrasi karakter untuk embosser. |
| **Verbalisasi Simbol Umum** | `%` $\rightarrow$ ` persen`, `°` $\rightarrow$ ` derajat `, `²` $\rightarrow$ ` kuadrat`, `³` $\rightarrow$ ` kubik` | Penyederhanaan domain literasi teks (non-notasi matematika/sains khusus). |
| **Tabel Adaptif 2-Kondisi** | Format matriks untuk tabel ringkas dan format linear berlabel *header* untuk tabel lebar (`_tables.scss`) | Implementasi kapabilitas OBFL/DAISY Pipeline 2. |
| **Daftar Isi Dinamis** | *Leader* titik-3 (`⠄`), halaman referensi + 2 sel kosong (`\00A0\00A0`) + halaman Braille dinamis (`target-counter`) | Konvensi tata letak percetakan Braille modern dengan halaman ganda. |
| **Simbol Belum Terpetakan (`undefined`)** | `undefined 123456` di `id-g1.utb` memetakan simbol non-EBI ke sel penuh 6-titik (`⠿`) agar aman bagi embosser, lalu `pef_auditor.py` menandai `WARNING` (`NEEDS_REVIEW`) beserta daftar simbol asli dari `.xhtml` | Mekanisme *fail-safe* dan *human-in-the-loop review*. |

---

## 4. Batasan Input Operasional (Ruang Lingkup Sistem)

1. **Clean Digital-Born Only:** PDF *digital-born* tidak terenkripsi yang dihasilkan langsung dari perangkat lunak pengolah kata/tata letak; bukan *scanned PDF* maupun *searchable PDF* hasil OCR.
2. **Domain Bahasa & Karakter:** Bahasa Indonesia literasi Tingkat 1 (*uncontracted*); di luar cakupan Braille Tingkat 2 (*tising*), notasi matematika/kimia/musik lanjut, simbol fonetik IPA, serta aksara non-Latin.
3. **Tata Letak Terstruktur:** Dokumen berstruktur linier (buku teks, modul, laporan, artikel 1–2 kolom); bukan poster, brosur, infografis *free-form*, komik, atau formulir kotak.
4. **Tabel & Visual:** Tabel data datar (*flat table*); elemen gambar/diagram/peta diwakili *placeholder* `(Gambar/Ilustrasi)` dan *caption* teks, bukan grafik taktil.
5. **Assisted QC:** Audit otomatis menjamin integritas 6-titik dan batas fisik, sedangkan kasus batas (*edge case*) seperti angka berpenghubung lintas baris (ISBN) dan simbol `⠿` diarahkan ke tinjauan manual editor.