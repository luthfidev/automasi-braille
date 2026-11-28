# Struktur Project Automasi Braille V2

```text
automasi-braille-v2/
├── .env
├── .gitignore
├── EVALUASI_REST_API.md
├── PROJECT_STRUCTURE.md
├── README.md
├── requirements.txt
├── run_accuracy_test.py
├── start.sh
├── app/
│   ├── __init__.py
│   ├── main.py                  # Entrypoint FastAPI & static mount
│   ├── api/
│   │   ├── __init__.py
│   │   └── endpoints.py         # REST API upload, polling status, QC, & preview
│   ├── core/
│   │   ├── __init__.py
│   │   ├── celery_app.py        # Konfigurasi broker Redis & queue GPU/CPU
│   │   ├── config.py            # Single Source of Truth (path, grid 39x27, token EBI)
│   │   └── gc_cleaner.py        # Garbage collector berkas runtime (> 24 jam)
│   ├── parser/
│   │   ├── __init__.py
│   │   ├── builder.py           # Konversi blok Marker ke elemen semantik XHTML
│   │   ├── cleaners.py          # Sanitasi XML, smart quotes, kapital C.14, & kursif C.15
│   │   └── json_to_xhtml.py     # Orkestrator JSON Marker -> XHTML W3C/DAISY
│   ├── preview/
│   │   ├── __init__.py
│   │   └── pef_to_clean_text.py # Parser tampilan grid preview (delegasi ke EBIBrailleDecoder)
│   ├── qc/
│   │   ├── __init__.py
│   │   ├── evaluator.py         # Kalkulasi akurasi Character Error Rate (CER)
│   │   └── pef_auditor.py       # Auditor struktural PEF v2 & SSOT EBIBrailleDecoder
│   └── worker/
│       ├── __init__.py
│       └── tasks.py             # Celery tasks: Marker v2.2, DAISY Pipeline 2, & QC bundle
├── data/                        # Direktori runtime (diabaikan Git)
│   ├── ground_truth/
│   ├── outputs/
│   ├── uploads/
│   └── workdir/
├── frontend/
│   ├── index.html               # Dashboard upload, monitoring Celery, & panel QC
│   └── preview.html             # Viewer interaktif halaman Braille & Latin
├── resources/
│   ├── id-g1.utb                # Tabel Liblouis Braille Bahasa Indonesia Tingkat 1 (EBI)
│   └── layout.scss              # Stylesheet Braille CSS / Sass (grid 39x27, TOC, tabel)
├── static/
│   └── fonts/
│       └── simbrl.ttf           # Font simulasi Braille untuk preview web
└── tests/
    ├── __init__.py
    ├── indonesia-g1-both.yaml   # Uji simetris Liblouis (forward & backward)
    ├── indonesia-g1-forward.yaml# Uji forward Liblouis & token intervensi EBI
    ├── test_builder.py          # Unit test builder tabel semantik
    ├── test_cleaners.py         # Unit test cleaners, kapitalisasi, & kursif EBI
    └── test_pef_auditor.py      # Unit test dekoder EBI & auditor struktural PEF v2