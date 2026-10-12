import os
import subprocess
import logging
import requests
import zipfile
import time
from app.core.celery_app import celery_app
from app.core.gc_cleaner import run_garbage_collection
from app.parser.json_to_xhtml import convert_json_to_xhtml
from pathlib import Path

logger = logging.getLogger(__name__)

# Mendapatkan base directory proyek secara dinamis
BASE_DIR = Path(__file__).resolve().parent.parent.parent  # Menunjuk ke /automasi-braille-v2

# Membaca konfigurasi dengan fallback yang aman
DAISY_API_URL = os.environ.get("DAISY_API_URL", "http://localhost:8181/ws")
RESOURCES_DIR = os.path.join(BASE_DIR, "resources")

# CUSTOM_TABLE_PATH = os.path.join(RESOURCES_DIR, "id-g1.utb")
GLOBAL_CSS_PATH = os.path.join(RESOURCES_DIR, "layout.css")

@celery_app.task(bind=True, name='app.worker.tasks.run_marker_task')
def run_marker_task(self, pdf_path: str, work_dir: str) -> str:
    """
    TASK 1: Dieksekusi murni di antrean 'heavy_gpu_queue'
    Bertugas hanya mengekstrak PDF ke JSON menggunakan VLM (Marker).
    """
    logger.info(f"[TASK 1] Memulai ekstraksi Marker untuk: {pdf_path}")
    
    # Path direktori output spesifik untuk Marker
    marker_out_dir = os.path.join(work_dir, "marker_json")
    os.makedirs(marker_out_dir, exist_ok=True)
    
    # PERBAIKAN: Parameter Marker dibersihkan dari `--debug` untuk cegah crash JSON
    marker_command = [
        "marker_single", 
        pdf_path,
        "--disable_ocr",
        # "--force_ocr",
        # "--debug",
        "--output_format", "json",
        "--output_dir", marker_out_dir,
        "--paginate_output",
        "--keep_pageheader_in_output",
        "--keep_pagefooter_in_output",
        "--IgnoreTextProcessor_max_streak", "999",
        "--IgnoreTextProcessor_common_element_threshold", "1.0",
        "--LineNumbersProcessor_strip_numbers_threshold", "1.0"
    ]
    
    # Eksekusi subprocess di dalam .venv
    try:
        process = subprocess.run(
            marker_command, 
            capture_output=True, 
            text=True, 
            check=True
        )
        logger.info(f"Marker berhasil dieksekusi:\n{process.stdout}")
        
        # Mendapatkan path file JSON yang dihasilkan
        base_filename = os.path.splitext(os.path.basename(pdf_path))[0]
        json_path = os.path.join(marker_out_dir, base_filename, f"{base_filename}.json")
        
        if not os.path.exists(json_path):
            raise FileNotFoundError(f"File JSON tidak ditemukan di: {json_path}")
            
        # Berhasil! Mengembalikan path JSON untuk dioper ke Task 2
        return json_path
        
    except subprocess.CalledProcessError as e:
        logger.error(f"Marker Error: {e.stderr}")
        raise Exception(f"Kegagalan ekstraksi AI Marker: {e.stderr}")

@celery_app.task(bind=True, name='app.worker.tasks.process_dom_and_daisy_task')
def process_dom_and_daisy_task(self, json_path: str, work_dir: str, task_id: str) -> str:
    """
    TASK 2: Dieksekusi di antrean 'light_cpu_queue'
    Bertugas memanipulasi DOM (JSON ke XHTML) dan merender ke PEF via DAISY REST API (ZIP Payload).
    """
    import zipfile
    from app.parser.json_to_xhtml import convert_json_to_xhtml
    
    logger.info(f"[TASK 2] Memulai parser & rendering untuk: {json_path}")
    
    # 1. GENERATE XHTML
    xhtml_path = os.path.join(work_dir, f"{task_id}.xhtml")
    convert_json_to_xhtml(json_path, xhtml_path)
    logger.info(f"XHTML berhasil dibuat: {xhtml_path}")

    # Lokasi Resource
    BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    CUSTOM_TABLE_PATH = os.path.join(BASE_DIR, "resources", "id-g1.utb")
    GLOBAL_CSS_PATH = os.path.join(BASE_DIR, "resources", "layout.css")
    
    # 2. BUNGKUS KE ZIP UNTUK DIKIRIM (PORTABILITAS 100%)
    zip_path = os.path.join(work_dir, f"{task_id}.zip")
    with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
        zipf.write(xhtml_path, arcname="source.xhtml")
        zipf.write(GLOBAL_CSS_PATH, arcname="layout.css")
        zipf.write(CUSTOM_TABLE_PATH, arcname="id-g1.utb")

    # 3. KIRIM KE DAISY PIPELINE REST API
    logger.info("Mengirim payload ZIP ke DAISY Pipeline REST API...")
    
    # PERBAIKAN: Hapus opsi transform karena id-g1.utb sudah dipanggil oleh layout.css
    job_request_xml = f"""<?xml version="1.0" encoding="UTF-8" standalone="no"?>
    <jobRequest xmlns="http://www.daisy.org/ns/pipeline/data">
        <script href="{DAISY_API_URL}/scripts/html-to-pef"/>
        <input name="source">
            <item value="source.xhtml"/>
        </input>
        <option name="stylesheet">layout.css</option>
        <option name="braille-code"></option>
        <option name="duplex">true</option>
        <option name="output-file-format">(-daisy-file-extension: \.brf)</option>
        <option name="include-pef">true</option>
        <option name="include-preview">true</option>
        <option name="include-pdf">true</option>
    </jobRequest>
    """

    try:
        files = [
            ('job-request', ('request.xml', job_request_xml, 'application/xml')),
            ('job-data', ('payload.zip', open(zip_path, 'rb'), 'application/zip'))
        ]
        
        response = requests.post(f"{DAISY_API_URL}/jobs", files=files)
        response.raise_for_status()
        
        job_id = response.text.split('id="')[1].split('"')[0]
        logger.info(f"Job berhasil diterima DAISY dengan ID: {job_id}")
        
        # 4. POLLING & UNDUH HASIL
        status = "RUNNING"
        while status in ["RUNNING", "IDLE"]:
            time.sleep(3)
            status_resp = requests.get(f"{DAISY_API_URL}/jobs/{job_id}")
            status = status_resp.text.split('status="')[1].split('"')[0]
            logger.info(f"Status DAISY: {status}")
            
        if status == "SUCCESS":
            # Unduh file hasil (ZIP) dari server DAISY
            result_resp = requests.get(f"{DAISY_API_URL}/jobs/{job_id}/result")
            
            OUTPUTS_DIR = os.path.join(BASE_DIR, "data", "outputs", task_id)
            os.makedirs(OUTPUTS_DIR, exist_ok=True)
            
            temp_zip_path = os.path.join(work_dir, f"result_{task_id}.zip")
            with open(temp_zip_path, 'wb') as f:
                f.write(result_resp.content)
                
            # Ekstrak ZIP ke dalam folder output
            with zipfile.ZipFile(temp_zip_path, 'r') as zip_ref:
                zip_ref.extractall(OUTPUTS_DIR)
                
            # --- POST-PROCESSING: KOREKSI METADATA BAHASA ---
            import glob
            pef_files = glob.glob(os.path.join(OUTPUTS_DIR, "**", "*.pef"), recursive=True)
            
            for pef_file in pef_files:
                try:
                    with open(pef_file, 'r', encoding='utf-8') as f:
                        content = f.read()

                    # Ubah tag bahasa hasil konversi secara presisi
                    fixed_content = content.replace("<dc:language>en</dc:language>", "<dc:language>id</dc:language>")

                    with open(pef_file, 'w', encoding='utf-8') as f:
                        f.write(fixed_content)
                    logger.info(f"Metadata bahasa pada PEF berhasil dikoreksi menjadi 'id': {pef_file}")
                except Exception as e:
                    logger.warning(f"Gagal mengoreksi metadata bahasa pada PEF: {e}")
            # ------------------------------------------------

            if pef_files:
                rel_path = os.path.relpath(pef_files[0], os.path.join(BASE_DIR, "data", "outputs"))
                return rel_path.replace("\\", "/") 
            else:
                return f"{task_id}/"
            
        else:
            log_resp = requests.get(f"{DAISY_API_URL}/jobs/{job_id}/log")
            logger.error(f"Log DAISY Error: {log_resp.text}")
            raise Exception(f"DAISY Gagal dengan status: {status}")
            
    except requests.exceptions.HTTPError as e:
        logger.error("====== [DEBUG] DETAIL ERROR DARI DAISY PIPELINE ======")
        logger.error(e.response.text)
        logger.error("======================================================")
        raise Exception(f"DAISY API Error: {e.response.status_code} - {e.response.text}")
    except Exception as e:
        logger.error(f"Gagal saat berkomunikasi dengan DAISY API: {e}")
        raise Exception(f"DAISY API Error: {str(e)}")

@celery_app.task(name='app.worker.tasks.periodic_garbage_collection')
def periodic_garbage_collection():
    """
    TASK 3: Dieksekusi secara otomatis oleh Celery Beat (misal: setiap tengah malam).
    """
    logger.info("Memulai siklus Garbage Collection otomatis...")
    run_garbage_collection(max_age_hours=24)
    return "Siklus GC Selesai"