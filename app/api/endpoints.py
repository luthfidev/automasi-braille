import glob
import json
import logging
import os
import shutil
import uuid
from celery import chain
from celery.result import AsyncResult
from fastapi import APIRouter, File, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse
from app.core.config import settings
from app.preview.pef_to_clean_text import PEFPreviewParser
from app.qc.pef_auditor import run_pef_audit_bundle
from app.qc.evaluator import calculate_cer
from app.worker.tasks import process_dom_and_daisy_task, run_marker_task

logger = logging.getLogger(__name__)
router = APIRouter()

def _find_output_file(output_dir: str, preferred_relpaths: list[str], glob_pattern: str) -> str | None:
    for rel in preferred_relpaths:
        candidate = os.path.join(output_dir, rel)
        if os.path.exists(candidate):
            return candidate
    matches = glob.glob(os.path.join(output_dir, "**", glob_pattern), recursive=True)
    return matches[0] if matches else None

def _to_output_url(abs_path: str | None) -> str | None:
    if not abs_path or not os.path.exists(abs_path):
        return None
    rel = os.path.relpath(abs_path, settings.OUTPUTS_DIR).replace("\\", "/")
    return f"/data/outputs/{rel}"

@router.post("/upload")
async def upload_document(file: UploadFile = File(...)):
    task_id = str(uuid.uuid4())
    logger.info(f"Menerima upload file: {file.filename} dengan Task ID: {task_id}")

    os.makedirs(settings.UPLOADS_DIR, exist_ok=True)
    pdf_path = os.path.join(settings.UPLOADS_DIR, f"{task_id}_{file.filename}")

    with open(pdf_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    work_dir = os.path.join(settings.WORKDIR_DIR, task_id)
    os.makedirs(work_dir, exist_ok=True)

    workflow = chain(
        run_marker_task.s(pdf_path, work_dir),
        process_dom_and_daisy_task.s(work_dir, task_id),
    )
    workflow.apply_async(task_id=task_id)

    return JSONResponse(
        status_code=202,
        content={"message": "Dokumen berhasil diunggah dan masuk antrean.", "task_id": task_id},
    )

@router.get("/status/{task_id}")
async def get_task_status(task_id: str):
    task_result = AsyncResult(task_id)
    response_data = {"task_id": task_id, "status": task_result.status, "message": ""}

    if task_result.state == "PENDING":
        response_data["message"] = "Menunggu antrean Worker Celery..."
    elif task_result.state == "SUCCESS":
        response_data["message"] = "Pemrosesan selesai."
        response_data["pef_file"] = str(task_result.result)

        output_dir = os.path.join(settings.OUTPUTS_DIR, task_id)
        pef_path = _find_output_file(
            output_dir,
            ["pef/source.pef", "source.pef", "result/source.pef"],
            "*.pef",
        )
        brf_path = _find_output_file(
            output_dir,
            ["result/source.brf", "source.brf"],
            "*.brf",
        )

        # Audit struktural PEF (QC v2)
        qc_report_path = os.path.join(output_dir, "qc_report.json")
        dual_view_sample_path = os.path.join(output_dir, "dual_view_sample.txt")
        dual_view_full_path = os.path.join(output_dir, "dual_view_full.txt")

        qc_report = None
        if os.path.exists(qc_report_path):
            try:
                with open(qc_report_path, "r", encoding="utf-8") as qf:
                    qc_report = json.load(qf)
            except Exception as e:
                logger.error(f"Gagal membaca qc_report.json: {e}")
        elif pef_path:
            # Fallback untuk task lama yang belum memiliki qc_report.json
            try:
                bundle = run_pef_audit_bundle(pef_path, output_dir=output_dir)
                qc_report = bundle["report"]
            except Exception as e:
                logger.error(f"Gagal menjalankan fallback audit PEF: {e}")
                qc_report = {"status": "ERROR", "error": str(e)}

        # Evaluasi CER
        gt_dir = os.path.join(settings.DATA_DIR, "ground_truth")
        gt_specific = os.path.join(gt_dir, f"{task_id}.brf")
        gt_default = os.path.join(gt_dir, "ground_truth.brf")
        gt_path = gt_specific if os.path.exists(gt_specific) else (gt_default if os.path.exists(gt_default) else None)

        cer_data = {"score": "N/A (Butuh Acuan)", "details": None}
        if brf_path and gt_path:
            try:
                cer_result = calculate_cer(gt_path, brf_path)
                cer_data = {"score": f"{cer_result['cer_score_percent']}%", "details": cer_result}
            except Exception:
                cer_data["score"] = "Error Kalkulasi"

        # Durasi komputasi
        time_stats_path = os.path.join(settings.WORKDIR_DIR, task_id, "time_stats.json")
        duration_str = "N/A"
        if os.path.exists(time_stats_path):
            with open(time_stats_path, "r", encoding="utf-8") as f:
                time_data = json.load(f)
                if "duration_seconds" in time_data:
                    secs = time_data["duration_seconds"]
                    duration_str = f"{int(secs // 60)}m {int(secs % 60)}s"

        response_data["artifacts"] = {
            "pef_url": _to_output_url(pef_path),
            "brf_url": _to_output_url(brf_path),
            "qc_report_url": _to_output_url(qc_report_path),
            "dual_view_sample_url": _to_output_url(dual_view_sample_path),
            "dual_view_full_url": _to_output_url(dual_view_full_path),
        }
        response_data["qa_metrics"] = {
            "qc_report": qc_report,
            "cer": cer_data,
            "duration": duration_str,
        }

    elif task_result.state == "FAILURE":
        response_data["message"] = f"Kegagalan sistem: {str(task_result.result)}"
    else:
        response_data["message"] = "Sedang diproses oleh mesin..."

    return JSONResponse(content=response_data)

@router.get("/preview/view/{task_id}", response_class=HTMLResponse)
async def get_fullscreen_preview(task_id: str):
    task_result = AsyncResult(task_id)
    if task_result.state != "SUCCESS":
        return HTMLResponse(
            "<body style='background:#1e1e1e; color:white;'><h2 style='text-align:center; margin-top:50px;'>Tugas belum selesai atau gagal.</h2></body>",
            status_code=400,
        )

    output_dir = os.path.join(settings.OUTPUTS_DIR, task_id)
    pef_path = _find_output_file(
        output_dir,
        ["source.pef", "pef/source.pef", "result/source.pef"],
        "*.pef",
    )

    if not pef_path:
        error_msg = f"File PEF tidak ditemukan di {output_dir}"
        logger.error(error_msg)
        return HTMLResponse(
            f"<body style='background:#1e1e1e; color:#ff4444;'><h2 style='text-align:center; margin-top:50px;'>{error_msg}</h2></body>",
            status_code=404,
        )

    try:
        parser = PEFPreviewParser(cols=settings.BRAILLE_COLS, rows=settings.BRAILLE_ROWS)
        pages_data = parser.parse_pef(pef_path)

        template_path = os.path.join(settings.BASE_DIR, "frontend", "preview.html")
        with open(template_path, "r", encoding="utf-8") as f:
            html_template = f.read()

        html_content = html_template.replace("__TASK_ID_PLACEHOLDER__", task_id)
        html_content = html_content.replace("__JSON_DATA_PLACEHOLDER__", json.dumps(pages_data))

        return HTMLResponse(content=html_content)
    except Exception as e:
        logger.error(f"Gagal memproses preview: {e}")
        return HTMLResponse(
            f"<body style='background:#1e1e1e; color:white;'><h2 style='text-align:center; margin-top:50px;'>Error system: {str(e)}</h2></body>",
            status_code=500,
        )