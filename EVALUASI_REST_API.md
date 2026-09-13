# Catatan Evaluasi Arsitektur DAISY Pipeline 2: Limitasi REST API dan Solusi Subprocess

Dokumen ini berisi catatan teknis mengenai keputusan perubahan arsitektur pada proses konversi dokumen XHTML ke PEF (Braille) menggunakan DAISY Pipeline 2 dan Liblouis.

## 1. Latar Belakang: Kenapa Sempat Pindah dari V1 (CLI) ke V2 (REST API)?
Pada versi awal (V1), sistem sebenarnya sudah berjalan secara asinkron menggunakan Celery dan Redis. Namun, pemanggilan DAISY Pipeline masih dilakukan secara langsung lewat CLI. Masalah utamanya ada di efisiensi:
* **Overhead JVM (Cold-Start):** DAISY berjalan di atas Java. Kalau menggunakan CLI, setiap ada tugas konversi baru, server harus *booting* Java Virtual Machine (JVM) dari nol. Ini membuat prosesnya lebih lambat dan memakan banyak *resource* CPU/RAM.
* **Tujuan V2 (REST API):** Untuk mengatasi hal tersebut, arsitektur diubah memakai REST API bawaan DAISY. Tujuannya agar mesin DAISY bisa terus menyala di *background* sebagai *service* (daemon). Selain itu, pendekatan ini membuat arsitektur lebih rapi karena proses Python (FastAPI/Marker) dan Java (DAISY) dipisah dan berkomunikasi lewat HTTP port 8181.

## 2. Kendala REST API pada Custom Table Liblouis
Walaupun V2 berhasil menghemat *resource* dan sukses mencetak file PEF, ternyata REST API bawaan DAISY memiliki batasan internal yang membuat tabel braille custom saya (`id-g1.utb`) ditolak. Ada beberapa alasan teknisnya:

### A. Masalah OSGi Sandbox dan Protokol `volatile-file:`
REST API DAISY berjalan di dalam kontainer OSGi yang sangat ketat. File ZIP yang dikirim oleh Celery dibongkar ke dalam memori virtual dengan protokol `volatile-file:`. Masalahnya, pustaka Liblouis ditulis menggunakan bahasa C. Liblouis membutuhkan *path* fisik lokal (absolute path) yang ada di sistem operasi Linux, sehingga tidak bisa membaca file tabel yang terkurung di dalam memori virtual OSGi.

### B. Validasi Kaku dari API (HTTP 400 Bad Request)
Saya sempat mencoba mengakali hal ini dengan menaruh tabel langsung di folder global Linux (`/usr/share/liblouis/tables`). Tapi ini juga gagal karena REST API melakukan validasi di awal. Waktu saya mengirim parameter `(language:id)`, API mengeceknya ke *registry* internal bawaan Java, bukan ke sistem lokal Linux saya. Karena bahasa Indonesia belum terdaftar di *source* aslinya, API langsung menolak *request* tersebut dengan pesan error HTTP 400.

### C. Fallback Otomatis ke Braille 8-Dot
Untuk menghindari error HTTP 400, saya mencoba mengosongkan parameter kueri bahasa pada API. File berhasil diproses tanpa *crash*, tetapi karena mesin tetap tidak bisa menemukan tabel custom saya (efek limitasi *sandbox* di poin A), DAISY otomatis mengambil tabel *default*-nya. Akibatnya, dokumen diterjemahkan menggunakan braille 8-dot bahasa Inggris (Computer Braille), bukan 6-dot bahasa Indonesia.

## 3. Solusi Akhir: Implementasi CLI lewat Celery Subprocess
Karena REST API ternyata terlalu tertutup untuk konfigurasi *custom table* dari luar, solusi paling realistis adalah menggabungkan arsitektur V1 dan V2:

* **Sistem Antrean Tetap Asinkron:** Arsitektur V2 (FastAPI, Redis, Celery) tetap dipertahankan. Sistem tidak akan kelebihan beban (OOM) meskipun ada banyak *request* yang masuk bersamaan.
* **Panggil CLI dari Celery:** *Worker* Celery tidak lagi mengirim HTTP POST untuk berinteraksi dengan REST API. Tugasnya diganti menjadi mengeksekusi langsung *command* DAISY (`dp2`) menggunakan modul `subprocess` bawaan Python.
* **Kesimpulan:** Dengan cara ini, saya memang harus menanggung kembali kelemahan *cold-start* JVM pada setiap konversi. Namun, ini adalah *trade-off* yang sepadan karena eksekusi CLI membuat mesin C Liblouis terbebas dari batasan OSGi. File `id-g1.utb` akhirnya bisa diakses dari *path* lokal dan hasil braille 6-dot bahasa Indonesia dapat tereksekusi dengan benar.