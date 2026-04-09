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
    
    CUSTOM_TABLE_PATH = os.path.join(BASE_DIR, "braille_tables", "id-g1.utb")
    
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
            return {"status": "FAILURE", "message": "File HTML gagal di-generate oleh Marker!"}
        
        raw_html_path = html_files[0]
        html_filename = os.path.basename(raw_html_path)

        with open(raw_html_path, 'r', encoding='utf-8') as f:
            html_content = f.read()
        
        # atribut lang="en" untuk kompatibilitas liblouis
        if '<html' in html_content:
            html_content = html_content.replace('<html', '<html lang="en"')
        else:
            html_content = '<html lang="en">\n' + html_content

        # CSS untuk transformasi braille menggunakan liblouis
        custom_css = """
        <style media="embossed" type="text/css">
            @text-transform id-braille {
                system: liblouis;
                table: url('id-g1.utb');
            }
            body {
                text-transform: id-braille;
            }
        </style>
        """
        if '</head>' in html_content:
            html_content = html_content.replace('</head>', custom_css + '\n</head>')
        else:
            html_content = custom_css + '\n' + html_content

        with open(raw_html_path, 'w', encoding='utf-8') as f:
            f.write(html_content)
        
        # buat zip dalam workdir
        zip_path = os.path.join(WORKDIR, f"{task_id}.zip")
        with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
            zipf.write(raw_html_path, arcname=html_filename)
            zipf.write(CUSTOM_TABLE_PATH, arcname="id-g1.utb") 

        print(f"[BRIDGE] Bundle ZIP berhasil dibuat di: {zip_path}")

        # fase 3: daisy pipeline 2
        self.update_state(state='COMPILING_BRAILLE', meta={'message': 'Menjalankan DAISY Pipeline untuk kompilasi PEF...'})
        DAISY_EXECUTABLE = os.getenv("DAISY_EXECUTABLE_PATH")

        # argumen cli
        daisy_command = [
            DAISY_EXECUTABLE, 
            "html-to-pef", 
            "-d", zip_path, 
            "--source", html_filename, 
            "-o", OUTPUT_DIR, 
            "--page-width", "35", 
            "--page-height", "27", 
            "--line-spacing", "single", 
            "--include-preview", "true", 
            "--include-pdf", "true", 
            "-n", f"Automasi_{task_id}"
        ]

        process = subprocess.run(daisy_command, capture_output=True, text=True)

        # log output daisy
        print("\n" + "="*20 + " LOG DAISY PIPELINE " + "="*20)
        print(process.stdout)
        if process.stderr:
            print("--- DAISY ERROR LOG ---")
            print(process.stderr)
        print("="*60 + "\n")

        if process.returncode != 0:
            return {"status": "FAILURE", "message": "DAISY Pipeline Error! Cek terminal Celery."}

        # cari pef hasil daisy
        pef_files = glob.glob(os.path.join(OUTPUT_DIR, "result", "*.pef"))
        if not pef_files:
            return {"status": "FAILURE", "message": "DAISY selesai dieksekusi, tapi file PEF gagal dibuat!"}

        return {
            "status": "SUCCESS", 
            "message": "Orkestrasi End-to-End Berhasil!",
            "pef_file": os.path.basename(pef_files[0]), 
        }

    except subprocess.CalledProcessError as e:
        error_msg = f"Crash pada Engine! Detail: {e.stderr}"
        self.update_state(state='FAILURE', meta={'message': error_msg})
        return {"status": "FAILURE", "message": error_msg}
        
    except Exception as e:
        self.update_state(state='FAILURE', meta={'message': str(e)})
        return {"status": "FAILURE", "message": f"Pipeline gagal: {str(e)}"}