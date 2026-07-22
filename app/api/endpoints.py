import os
import shutil
import uuid
import logging
from fastapi import APIRouter, UploadFile, File
from fastapi.responses import JSONResponse
from celery import chain
from celery.result import AsyncResult
from app.worker.tasks import run_marker_task, process_dom_and_daisy_task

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