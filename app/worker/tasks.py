import os
import subprocess
import logging
import requests
import zipfile
import time
from app.core.celery_app import celery_app
from app.core.gc_cleaner import run_garbage_collection
from app.parser.json_to_xhtml import convert_json_to_xhtml

logger = logging.getLogger(__name__)

DAISY_API_URL = os.getenv("DAISY_API_URL", "http://localhost:8181/ws")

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
    """
    logger.info(f"[TASK 2] Memulai parser & rendering untuk: {json_path}")
    
    # 1. GENERATE XHTML (Python DOM Manipulation)
    xhtml_path = os.path.join(work_dir, f"{task_id}.xhtml")
    convert_json_to_xhtml(json_path, xhtml_path)
    logger.info(f"XHTML berhasil dibuat: {xhtml_path}")
    
    # --- SIMULASI FILE UNTUK SEMENTARA AGAR TIDAK ERROR ---
    # Hapus blok simulasi ini jika convert_json_to_xhtml sudah aktif
    # with open(xhtml_path, 'w') as f:
    #    f.write("<html><body><p>Simulasi</p></body></html>")
    # -------------------------------------------------------

    # Lokasi Resource (CSS & Tabel Liblouis dari luar workdir)
    BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    CUSTOM_TABLE_PATH = os.path.join(BASE_DIR, "resources", "id-g1.utb")
    GLOBAL_CSS_PATH = os.path.join(BASE_DIR, "resources", "layout.css")

    # 2. BUNGKUS KE ZIP UNTUK DIKIRIM KE DAISY REST API
    zip_path = os.path.join(work_dir, f"{task_id}_payload.zip")
    with zipfile.ZipFile(zip_path, 'w') as zipf:
        zipf.write(xhtml_path, arcname="source.xhtml")
        
        # PENTING: Cek apakah resource ada sebelum di-zip, untuk menghindari error
        if os.path.exists(CUSTOM_TABLE_PATH):
            zipf.write(CUSTOM_TABLE_PATH, arcname="id-g1.utb")
        if os.path.exists(GLOBAL_CSS_PATH):
            zipf.write(GLOBAL_CSS_PATH, arcname="layout.css")

    # 3. KIRIM KE DAISY PIPELINE REST API (PORT 8181)
    logger.info("Mengirim payload ZIP ke DAISY Pipeline REST API...")
    
    # Script XML yang memberi tahu DAISY apa yang harus dikerjakan
    job_request_xml = f"""<?xml version="1.0" encoding="UTF-8"?>
    <jobRequest xmlns="http://www.daisy.org/ns/pipeline/data">
        <script href="{DAISY_API_URL}/scripts/html-to-pef"/>
        <input name="source">
            <file src="source.xhtml"/>
        </input>
        <option name="stylesheet">layout.css</option>
        <option name="transform">id-g1.utb</option>
        <option name="duplex">true</option>
    </jobRequest>
    """

    try:
        # Mengirim POST Request berisi XML instruksi dan file ZIP payload
        response = requests.post(
            f"{DAISY_API_URL}/jobs",
            data={'job-data': job_request_xml},
            files={'job-data': ('payload.zip', open(zip_path, 'rb'), 'application/zip')}
        )
        response.raise_for_status()
        
        # Ekstrak Job ID dari response DAISY
        job_id = response.text.split('id="')[1].split('"')[0]
        logger.info(f"Job berhasil diterima DAISY dengan ID: {job_id}")
        
        # 4. POLLING (Menunggu DAISY selesai bekerja di background)
        status = "RUNNING"
        while status in ["RUNNING", "IDLE"]:
            time.sleep(3) # Cek setiap 3 detik
            status_resp = requests.get(f"{DAISY_API_URL}/jobs/{job_id}")
            status = status_resp.text.split('status="')[1].split('"')[0]
            logger.info(f"Status DAISY: {status}")
            
        if status == "DONE":
            # Download file hasil (PEF) dari server DAISY
            result_resp = requests.get(f"{DAISY_API_URL}/jobs/{job_id}/result")
            pef_output_path = os.path.join(work_dir, f"{task_id}_output.zip")
            
            with open(pef_output_path, 'wb') as f:
                f.write(result_resp.content)
                
            logger.info(f"File PEF sukses di-render via API: {pef_output_path}")
            return pef_output_path
        else:
            raise Exception(f"DAISY Gagal dengan status: {status}")
            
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