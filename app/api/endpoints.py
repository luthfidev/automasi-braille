import os
import uuid
import shutil
from fastapi import APIRouter, UploadFile, File, HTTPException
from fastapi.responses import JSONResponse
from celery.result import AsyncResult
from app.tasks.worker import process_braille_pipeline
from app.core.config import celery_app

router = APIRouter()

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
UPLOAD_DIR = os.path.join(BASE_DIR, "data", "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)

@router.post("/upload")
async def upload_document(file: UploadFile = File(...)):
    if not file.filename.endswith('.pdf'):
        raise HTTPException(status_code=400, detail="Hanya menerima file PDF")

    file_uuid = str(uuid.uuid4())
    safe_filename = f"{file_uuid}.pdf"
    file_path = os.path.join(UPLOAD_DIR, safe_filename)

    try:
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Gagal menyimpan: {str(e)}")
    finally:
        file.file.close()

    layout_params = {"margin": 3, "paper": "35x27"} 
    celery_task = process_braille_pipeline.delay(file_uuid, file_path, layout_params)

    return JSONResponse(
        status_code=202,
        content={
            "task_id": celery_task.id,
            "status": "QUEUED",
            "message": "Dokumen masuk antrean pemrosesan."
        }
    )

@router.get("/status/{task_id}")
async def get_task_status(task_id: str):
    task_result = AsyncResult(task_id, app=celery_app)
    
    response_data = {
        "task_id": task_id,
        "status": task_result.status,
        "message": ""
    }

    if task_result.state == 'PENDING':
        response_data["message"] = "Antrean Diterima. Menunggu Celery Worker..."
    elif task_result.state != 'FAILURE':
        response_data["message"] = task_result.info.get("message", "") if isinstance(task_result.info, dict) else str(task_result.info)
        if task_result.state == 'SUCCESS':
            response_data["pef_file"] = task_result.info.get("pef_file", "")
    else:
        response_data["message"] = str(task_result.info)

    return JSONResponse(content=response_data)