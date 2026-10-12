import os
import shutil
import uuid
import logging
import json
from fastapi import APIRouter, UploadFile, File
from fastapi.responses import JSONResponse
from celery import chain
from celery.result import AsyncResult
from app.worker.tasks import run_marker_task, process_dom_and_daisy_task
from fastapi.responses import HTMLResponse
from app.preview.pef_to_clean_text import PEFPreviewParser

logger = logging.getLogger(__name__)
router = APIRouter()

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

@router.post("/upload")
async def upload_document(file: UploadFile = File(...)):
    # 1. Siapkan identitas unik (UUID) untuk isolasi task
    task_id = str(uuid.uuid4())
    logger.info(f"Menerima upload file: {file.filename} dengan Task ID: {task_id}")
    
    # 2. Simpan file fisik PDF ke folder uploads
    uploads_dir = os.path.join(BASE_DIR, "data", "uploads")
    pdf_path = os.path.join(uploads_dir, f"{task_id}_{file.filename}")
    
    with open(pdf_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)
        
    # Buat workdir khusus untuk Task ID ini
    work_dir = os.path.join(BASE_DIR, "data", "workdir", task_id)
    os.makedirs(work_dir, exist_ok=True)

    # 3. CELERY CHAIN: Orkestrasi Lintas Antrean
    # run_marker_task akan dieksekusi di 'heavy_gpu_queue'. 
    # Output path JSON-nya otomatis dioper ke process_dom_and_daisy_task di 'light_cpu_queue'
    workflow = chain(
        run_marker_task.s(pdf_path, work_dir),
        process_dom_and_daisy_task.s(work_dir, task_id)
    )
    
    # Eksekusi workflow dan atur task_id agar bisa dilacak oleh endpoint status
    workflow.apply_async(task_id=task_id) 
    
    return JSONResponse(
        status_code=202,
        content={
            "message": "Dokumen berhasil diunggah dan masuk antrean pemrosesan.",
            "task_id": task_id
        }
    )

@router.get("/status/{task_id}")
async def get_task_status(task_id: str):
    # Mengambil result object dari Celery berdasarkan Task ID
    task_result = AsyncResult(task_id)
    
    response_data = {
        "task_id": task_id,
        "status": task_result.status,
        "message": ""
    }

    if task_result.state == 'PENDING':
        response_data["message"] = "Menunggu antrean Worker Celery..."
    elif task_result.state == 'SUCCESS':
        response_data["message"] = "Pemrosesan selesai."
        response_data["pef_file"] = str(task_result.result) # Menangkap return path PEF
    elif task_result.state == 'FAILURE':
        response_data["message"] = f"Kegagalan sistem: {str(task_result.result)}"
    else:
        # Jika task mengembalikan state kustom atau 'STARTED'
        response_data["message"] = "Sedang diproses oleh mesin..."

    return JSONResponse(content=response_data)

@router.get("/preview/view/{task_id}", response_class=HTMLResponse)
async def get_fullscreen_preview(task_id: str):
    """Membuka tab baru berisi Full-Screen Dual-View Preview"""
    task_result = AsyncResult(task_id)
    
    if task_result.state != 'SUCCESS':
        return HTMLResponse("<h2 style='font-family:sans-serif; text-align:center; margin-top:50px;'>Tugas belum selesai atau gagal.</h2>", status_code=400)
        
    # Abaikan return task_result.result, kita bangun path absolutnya secara manual dan pasti!
    pef_path = os.path.join(BASE_DIR, "data", "outputs", task_id, "pef", "source.pef")
    
    # Opsional: Jika di sistem Anda ternyata disimpannya di folder outputs, 
    # gunakan baris di bawah ini dan hapus baris di atas:
    # pef_path = os.path.join(BASE_DIR, "data", "outputs", task_id, "result", "source.pef")
    
    # Tambahkan log untuk memastikan path yang dituju sudah benar
    logger.info(f"Mencoba membaca PEF untuk Preview di: {pef_path}")
        
    try:
        parser = PEFPreviewParser(cols=39, rows=27)
        pages_data = parser.parse_pef(pef_path)
        
        # MENGGUNAKAN STRING REPLACE (Bukan f-string) AGAR AMAN DARI ERROR BRACKET JAVASCRIPT
        html_template = """
        <!DOCTYPE html>
        <html lang="id">
        <head>
            <meta charset="UTF-8">
            <meta name="viewport" content="width=device-width, initial-scale=1.0">
            <title>Braille Live Preview - __TASK_ID_PLACEHOLDER__</title>
            <style>
                /* Tambahkan ini di bagian atas <style> pada HTML template Anda */
                @font-face {
                    font-family: 'SimBraille';
                    src: url('/static/fonts/simbrl.ttf') format('truetype'); 
                    /* Pastikan Anda sudah mengunduh font tersebut dan menaruhnya di folder static FastAPI Anda */
                }

                body, html { margin: 0; padding: 0; height: 100%; overflow: hidden; font-family: system-ui, -apple-system, sans-serif; background: #1e1e1e; color: #d4d4d4; }
                .header { height: 45px; background: #2d2d2d; display: flex; align-items: center; padding: 0 20px; border-bottom: 1px solid #444; justify-content: space-between; box-shadow: 0 2px 4px rgba(0,0,0,0.2); z-index: 10; position: relative; }
                .header-title { font-size: 14px; font-weight: 600; color: #fff; letter-spacing: 0.5px; }
                
                .split-container { display: flex; height: calc(100vh - 45px); width: 100vw; }
                .panel { 
                    flex: 1; 
                    padding: 20px 30px; 
                    box-sizing: border-box; 
                    scroll-behavior: smooth;
                    overflow-y: auto; 
                    overflow-x: auto; /* Memunculkan scrollbar bawah jika teks kepanjangan */
                }
                .panel-left { border-right: 1px solid #444; background: #1e1e1e; }
                .panel-right { background: #1e1e1e; }
                
                .panel-label { font-size: 11px; color: #888; text-transform: uppercase; margin-bottom: 15px; letter-spacing: 1px; user-select: none; }
                
                /* Aturan Global untuk Baris (Mengunci Tinggi) */
                .line { 
                    font-family: 'Courier New', Consolas, monospace; 
                    height: 28px; 
                    line-height: 28px; 
                    margin: 0; 
                    white-space: pre; 
                    cursor: crosshair; 
                    padding: 0 5px; 
                    border-radius: 3px; 
                    border-left: 2px solid transparent; 
                    box-sizing: border-box;
                    /* Mencegah highlight terpotong & membebaskan teks memanjang */
                    min-width: max-content; 
                }

                .line.highlight { 
                    background-color: #264f78; 
                    color: #fff; 
                    border-left-color: #3794ff; 
                }

                /* Modifikasi Khusus Panel Braille (Hanya merubah font-size) */
                #panel-braille .line {
                    font-family: 'SimBraille', monospace;
                    font-size: 20px;       /* Ukuran Braille diturunkan sedikit agar tidak terlalu memakan layar */
                    letter-spacing: 2px;   /* Jarak natural Braille */
                }
                #panel-awas .line {
                    font-size: 15px;
                    /* KUNCI VISUAL: Merenggangkan teks Latin agar lebarnya mekar menyamai lebar 1 sel Braille */
                    letter-spacing: 4.8px; 
                }
                .page-divider { border: 0; border-top: 1px dashed #555; margin: 30px 0; }
                
                ::-webkit-scrollbar { width: 10px; height: 10px; }
                ::-webkit-scrollbar-track { background: #1e1e1e; }
                ::-webkit-scrollbar-thumb { background: #424242; border-radius: 5px; }
                ::-webkit-scrollbar-thumb:hover { background: #4f4f4f; }
            </style>
        </head>
        <body>
            <div class="header">
                <div class="header-title">Braille Live Preview Engine</div>
                <div style="font-size: 12px; color: #888;">ID: __TASK_ID_PLACEHOLDER__</div>
            </div>

            <div class="split-container">
                <!-- POSISI DITUKAR: PANEL KIRI SEKARANG UNTUK BRAILLE -->
                <div class="panel panel-left" id="panel-braille">
                    <div class="panel-label">Teks Braille (PEF Output)</div>
                    <div id="content-braille"></div>
                </div>
                <!-- POSISI DITUKAR: PANEL KANAN SEKARANG UNTUK TEKS AWAS -->
                <div class="panel panel-right" id="panel-awas">
                    <div class="panel-label">Teks Awas (Clean Latin)</div>
                    <div id="content-awas"></div>
                </div>
            </div>

            <!-- INJEKSI JSON SUPER AMAN (Terlindungi dari Syntax Error JS) -->
            <script id="preview-data" type="application/json">
            __JSON_DATA_PLACEHOLDER__
            </script>

            <script>
                // Ekstraksi data JSON secara aman
                const rawData = document.getElementById('preview-data').textContent;
                const pagesData = JSON.parse(rawData);
                
                const panelAwas = document.getElementById('panel-awas');
                const panelBraille = document.getElementById('panel-braille');
                const contentAwas = document.getElementById('content-awas');
                const contentBraille = document.getElementById('content-braille');

                // Sinkronisasi Scroll Tanpa Efek Berbayang (Ping-Pong Fix)
                let activePanel = null;
                
                panelAwas.addEventListener('mouseenter', () => { activePanel = 'awas'; });
                panelBraille.addEventListener('mouseenter', () => { activePanel = 'braille'; });

                panelAwas.addEventListener('scroll', () => { 
                    if (activePanel === 'awas') panelBraille.scrollTop = panelAwas.scrollTop; 
                });
                
                panelBraille.addEventListener('scroll', () => { 
                    if (activePanel === 'braille') panelAwas.scrollTop = panelBraille.scrollTop; 
                });

                window.highlightLine = function(id) {
                    const elAwas = document.getElementById(`awas-${id}`);
                    const elBraille = document.getElementById(`braille-${id}`);
                    if(elAwas) elAwas.classList.add('highlight');
                    if(elBraille) elBraille.classList.add('highlight');
                };
                
                window.removeHighlightLine = function(id) {
                    const elAwas = document.getElementById(`awas-${id}`);
                    const elBraille = document.getElementById(`braille-${id}`);
                    if(elAwas) elAwas.classList.remove('highlight');
                    if(elBraille) elBraille.classList.remove('highlight');
                };

                let awasHTML = '';
                let brailleHTML = '';

                pagesData.forEach(page => {
                    page.lines.forEach(line => {
                        const id = `line-${page.page_num}-${line.line_num}`;
                        
                        // Sanitisasi karakter untuk mencegah HTML Injection
                        const escapeHtml = (unsafe) => {
                            return (unsafe || ' ')
                                 .replace(/&/g, "&amp;")
                                 .replace(/</g, "&lt;")
                                 .replace(/>/g, "&gt;");
                        };

                        const latinText = escapeHtml(line.latin_clean);
                        const brailleText = escapeHtml(line.braille_raw);

                        awasHTML += `<div class="line" id="awas-${id}" onmouseover="highlightLine('${id}')" onmouseout="removeHighlightLine('${id}')">${latinText}</div>`;
                        brailleHTML += `<div class="line" id="braille-${id}" onmouseover="highlightLine('${id}')" onmouseout="removeHighlightLine('${id}')">${brailleText}</div>`;
                    });
                    
                    awasHTML += `<hr class="page-divider"/>`;
                    brailleHTML += `<hr class="page-divider"/>`;
                });

                contentAwas.innerHTML = awasHTML;
                contentBraille.innerHTML = brailleHTML;
            </script>
        </body>
        </html>
        """
        
        # Eksekusi penggantian string di Python (Bebas error f-string)
        html_content = html_template.replace("__TASK_ID_PLACEHOLDER__", task_id)
        html_content = html_content.replace("__JSON_DATA_PLACEHOLDER__", json.dumps(pages_data))
        
        return HTMLResponse(content=html_content)
    except Exception as e:
        logger.error(f"Gagal memproses preview: {e}")
        return HTMLResponse(f"<h1 style='color:white;text-align:center;margin-top:50px;'>Error system: {str(e)}</h1>", status_code=500)