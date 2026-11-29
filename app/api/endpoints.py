import glob
import json
import logging
import os
import shutil
import uuid
from celery import chain
from celery.result import AsyncResult
from fastapi import APIRouter, File, Form, UploadFile
from fastapi.responses import JSONResponse, RedirectResponse
from app.core.layout_generator import LayoutConfig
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

def _load_layout_config(task_id: str) -> dict:
    for base in (settings.OUTPUTS_DIR, settings.WORKDIR_DIR):
        cfg_path = os.path.join(base, task_id, "layout_config.json")
        if os.path.exists(cfg_path):
            try:
                with open(cfg_path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass
    return LayoutConfig().to_dict()

@router.post("/upload")
async def upload_document(
    file: UploadFile = File(...),
    cols: int = Form(settings.BRAILLE_COLS),
    rows: int = Form(settings.BRAILLE_ROWS),
    binding_margin: int = Form(settings.BRAILLE_BINDING_MARGIN),
    duplex: bool = Form(True),
    heading_box: bool = Form(False),
):
    try:
        cfg = LayoutConfig(
            cols=cols,
            rows=rows,
            binding_margin=binding_margin,
            duplex=duplex,
            heading_box=heading_box,
        )
    except ValueError as e:
        return JSONResponse(status_code=422, content={"message": str(e)})

    task_id = str(uuid.uuid4())
    logger.info(f"Menerima upload file: {file.filename} dengan Task ID: {task_id}")

    os.makedirs(settings.UPLOADS_DIR, exist_ok=True)
    pdf_path = os.path.join(settings.UPLOADS_DIR, f"{task_id}_{file.filename}")

    with open(pdf_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    work_dir = os.path.join(settings.WORKDIR_DIR, task_id)
    os.makedirs(work_dir, exist_ok=True)

    with open(os.path.join(work_dir, "layout_config.json"), "w", encoding="utf-8") as lf:
        json.dump(cfg.to_dict(), lf, indent=2)

    workflow = chain(
        run_marker_task.s(pdf_path, work_dir),
        process_dom_and_daisy_task.s(work_dir, task_id, cfg.to_dict()),
    )
    workflow.apply_async(task_id=task_id)

    return JSONResponse(
        status_code=202,
        content={
            "message": "Dokumen berhasil diunggah dan masuk antrean.",
            "task_id": task_id,
            "job_url": f"/jobs/{task_id}",
            "layout_config": cfg.to_dict(),
        },
    )

@router.get("/status/{task_id}")
async def get_task_status(task_id: str):
    task_result = AsyncResult(task_id)
    layout_cfg = _load_layout_config(task_id)
    output_dir = os.path.join(settings.OUTPUTS_DIR, task_id)
    qc_report_path = os.path.join(output_dir, "qc_report.json")

    effective_state = task_result.state
    if effective_state == "PENDING" and os.path.exists(qc_report_path):
        effective_state = "SUCCESS"

    response_data = {
        "task_id": task_id,
        "status": effective_state,
        "message": "",
        "layout_config": layout_cfg,
    }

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
        gt_path = gt_specific if os.path.exists(gt_specific) else None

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

@router.get("/preview/data/{task_id}")
async def get_preview_data(task_id: str):
    output_dir = os.path.join(settings.OUTPUTS_DIR, task_id)
    pef_path = _find_output_file(
        output_dir,
        ["source.pef", "pef/source.pef", "result/source.pef"],
        "*.pef",
    )
    if not pef_path:
        return JSONResponse(
            status_code=404,
            content={"message": f"File PEF tidak ditemukan untuk task {task_id}."},
        )

    try:
        parser = PEFPreviewParser()
        pages_data = parser.parse_pef(pef_path)
        return JSONResponse(
            content={
                "task_id": task_id,
                "cols": parser.max_cols,
                "rows": parser.max_rows,
                "pages": pages_data,
            }
        )
    except Exception as e:
        logger.error(f"Gagal memproses preview: {e}")
        return JSONResponse(status_code=500, content={"message": str(e)})


@router.get("/preview/view/{task_id}")
async def redirect_preview_view(task_id: str):
    return RedirectResponse(url=f"/preview/{task_id}", status_code=307)