import os
import subprocess
import glob
import zipfile
from app.core.config import celery_app

@celery_app.task(bind=True)
def process_braille_pipeline(self, file_uuid, pdf_path, layout_params):
    task_id = self.request.id 
    
    BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    
    WORKDIR = os.path.join(BASE_DIR, "data", "workdir", task_id)
    OUTPUT_DIR = os.path.join(BASE_DIR, "data", "outputs", task_id)
    
    os.makedirs(WORKDIR, exist_ok=True)
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    try:
        # fase 1: marker
        self.update_state(state='PROCESSING_AI', meta={'message': 'Menjalankan AI Marker...'})
        MARKER_EXECUTABLE = os.getenv("MARKER_EXECUTABLE_PATH")
        
        # argumen cli
        subprocess.run([
            MARKER_EXECUTABLE, 
            pdf_path, 
            "--output_format", "html",
            "-d", 
            "--output_dir", WORKDIR,
            "--paginate_output",
            "--keep_pageheader_in_output",
            "--keep_pagefooter_in_output"
        ], capture_output=True, text=True, check=True)
        
        # fase 2: zippping file
        self.update_state(state='BUILDING_CSS', meta={'message': 'Membungkus HTML ke dalam ZIP untuk DAISY...'})
        
        # cari html hasil marker
        html_files = glob.glob(os.path.join(WORKDIR, "**", "*.html"), recursive=True)
        if not html_files:
            raise Exception("File HTML gagal di-generate oleh Marker!")
        
        raw_html_path = html_files[0]
        html_filename = os.path.basename(raw_html_path)
        
        # buat zip dalam workdir
        zip_path = os.path.join(WORKDIR, f"{task_id}.zip")
        with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
            zipf.write(raw_html_path, arcname=html_filename)
            
        print(f"[BRIDGE] Bundle ZIP berhasil dibuat di: {zip_path}")

        # fase 3: daisy pipeline 2
        self.update_state(state='COMPILING_BRAILLE', meta={'message': 'Menjalankan DAISY Pipeline untuk kompilasi PEF...'})
        DAISY_EXECUTABLE = os.getenv("DAISY_EXECUTABLE_PATH")

        # argumen cli
        subprocess.run([
            DAISY_EXECUTABLE, 
            "html-to-pef", 
            "-d", zip_path, 
            "--source", html_filename, 
            "-o", OUTPUT_DIR, 
            "--transform", "(liblouis-table: 'en-ueb-g1.ctb')", 
            "--page-width", "35", 
            "--page-height", "27", 
            "--line-spacing", "single", 
            "--include-preview", "true", 
            "--include-pdf", "true", 
            "-n", f"Automasi_{task_id}"
        ], capture_output=True, text=True, check=True)

        # cari pef hasil daisy
        pef_files = glob.glob(os.path.join(OUTPUT_DIR, "result", "*.pef"))
        final_pef = os.path.basename(pef_files[0]) if pef_files else "gagal_ditemukan.pef"

        return {
            "status": "SUCCESS", 
            "message": "Orkestrasi End-to-End Berhasil!",
            "pef_file": final_pef, 
        }

    except subprocess.CalledProcessError as e:
        error_msg = f"Crash pada Engine! Detail: {e.stderr}"
        self.update_state(state='FAILURE', meta={'message': error_msg})
        raise Exception(error_msg)
        
    except Exception as e:
        self.update_state(state='FAILURE', meta={'message': str(e)})
        raise Exception(f"Pipeline gagal: {str(e)}")