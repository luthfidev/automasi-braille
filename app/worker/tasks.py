import os
import glob
import json
import subprocess
import logging
import requests
import zipfile
import time
from app.core.celery_app import celery_app
from app.core.config import settings
from app.core.gc_cleaner import run_garbage_collection
from app.core.layout_generator import LayoutConfig, render_layout_scss
from app.parser.json_to_xhtml import convert_json_to_xhtml
from app.qc.pef_auditor import run_pef_audit_bundle

logger = logging.getLogger(__name__)


@celery_app.task(bind=True, name='app.worker.tasks.run_marker_task')
def run_marker_task(self, pdf_path: str, work_dir: str) -> str:
    """Ekstrak PDF digital-born ke JSON dengan Marker (--mode no_ocr)."""
    logger.info(f"Memulai ekstraksi Marker: {pdf_path}")

    start_time = time.time()
    time_stats_path = os.path.join(work_dir, "time_stats.json")
    with open(time_stats_path, "w", encoding="utf-8") as f:
        json.dump({"start_time": start_time}, f)

    marker_out_dir = os.path.join(work_dir, "marker_json")
    os.makedirs(marker_out_dir, exist_ok=True)

    marker_command = [
        "marker_single",
        pdf_path,
        "--mode", "no_ocr",
        "--output_format", "json",
        "--output_dir", marker_out_dir,
        "--disable_image_extraction",
        "--keep_pageheader_in_output",
        "--keep_pagefooter_in_output",
        "--IgnoreTextProcessor_max_streak", "999",
        "--IgnoreTextProcessor_common_element_threshold", "1.0",
        "--LineNumbersProcessor_strip_numbers_threshold", "1.0",
    ]

    try:
        process = subprocess.run(
            marker_command,
            capture_output=True,
            text=True,
            check=True,
        )
        logger.info(f"Marker berhasil dieksekusi:\n{process.stdout}")

        base_filename = os.path.splitext(os.path.basename(pdf_path))[0]
        json_path = os.path.join(marker_out_dir, base_filename, f"{base_filename}.json")

        if not os.path.exists(json_path):
            raise FileNotFoundError(f"File JSON tidak ditemukan di: {json_path}")

        return json_path

    except subprocess.CalledProcessError as e:
        logger.error(f"Marker Error: {e.stderr}")
        raise Exception(f"Kegagalan ekstraksi AI Marker: {e.stderr}")

@celery_app.task(bind=True, name='app.worker.tasks.process_dom_and_daisy_task')
def process_dom_and_daisy_task(
    self,
    json_path: str,
    work_dir: str,
    task_id: str,
    layout_config: dict | None = None,
) -> str:
    """Konversi JSON ke XHTML dan render Braille melalui DAISY Pipeline 2 REST API."""
    logger.info(f"Memulai konversi XHTML & DAISY: {json_path}")

    xhtml_path = os.path.join(work_dir, f"{task_id}.xhtml")
    convert_json_to_xhtml(json_path, xhtml_path)
    logger.info(f"XHTML berhasil dibuat: {xhtml_path}")

    cfg = LayoutConfig.from_dict(layout_config)
    dynamic_scss_path = os.path.join(work_dir, "layout.scss")
    with open(dynamic_scss_path, "w", encoding="utf-8") as sf:
        sf.write(render_layout_scss(cfg))

    # Kemas payload ZIP agar tidak bergantung pada path localfs DAISY
    zip_path = os.path.join(work_dir, f"{task_id}.zip")
    with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
        zipf.write(xhtml_path, arcname="source.xhtml")
        zipf.write(dynamic_scss_path, arcname="layout.scss")
        zipf.write(settings.CUSTOM_TABLE_PATH, arcname="id-g1.utb")

    logger.info("Mengirim payload ZIP ke DAISY Pipeline REST API...")

    job_request_xml = f"""<?xml version="1.0" encoding="UTF-8" standalone="no"?>
    <jobRequest xmlns="http://www.daisy.org/ns/pipeline/data">
        <script href="{settings.DAISY_API_URL}/scripts/html-to-pef"/>
        <input name="source">
            <item value="source.xhtml"/>
        </input>
        <option name="stylesheet">layout.scss</option>
        <option name="braille-code"></option>
        <option name="duplex">{str(cfg.duplex).lower()}</option>
        <option name="allow-text-overflow-trimming">true</option>
        <option name="output-file-format">(-daisy-file-extension: \\.brf)</option>
        <option name="include-pef">true</option>
        <option name="include-preview">false</option>
        <option name="include-pdf">false</option>
    </jobRequest>
    """

    job_id = None
    try:
        with open(zip_path, 'rb') as zip_f:
            files = [
                ('job-request', ('request.xml', job_request_xml, 'application/xml')),
                ('job-data', ('payload.zip', zip_f, 'application/zip')),
            ]
            response = requests.post(f"{settings.DAISY_API_URL}/jobs", files=files)
            response.raise_for_status()

        job_id = response.text.split('id="')[1].split('"')[0]
        logger.info(f"Job berhasil diterima DAISY dengan ID: {job_id}")

        # Polling status job dan unduh hasil
        status = "RUNNING"
        while status in ["RUNNING", "IDLE"]:
            time.sleep(3)
            status_resp = requests.get(f"{settings.DAISY_API_URL}/jobs/{job_id}")
            status = status_resp.text.split('status="')[1].split('"')[0]
            logger.info(f"Status DAISY: {status}")

        if status == "SUCCESS":
            result_resp = requests.get(f"{settings.DAISY_API_URL}/jobs/{job_id}/result")

            outputs_dir = os.path.join(settings.OUTPUTS_DIR, task_id)
            os.makedirs(outputs_dir, exist_ok=True)

            temp_zip_path = os.path.join(work_dir, f"result_{task_id}.zip")
            with open(temp_zip_path, 'wb') as f:
                f.write(result_resp.content)

            with zipfile.ZipFile(temp_zip_path, 'r') as zip_ref:
                zip_ref.extractall(outputs_dir)

            with open(os.path.join(outputs_dir, "layout_config.json"), "w", encoding="utf-8") as lf:
                json.dump(cfg.to_dict(), lf, indent=2)

            pef_files = glob.glob(os.path.join(outputs_dir, "**", "*.pef"), recursive=True)

            # Audit struktural PEF (read-only)
            if pef_files:
                try:
                    audit_bundle = run_pef_audit_bundle(
                        pef_files[0],
                        output_dir=outputs_dir,
                        expected_cols=cfg.cols,
                        expected_rows=cfg.rows,
                        binding_margin=cfg.binding_margin,
                        duplex=cfg.duplex,
                    )
                    logger.info(
                        f"[QC] Audit PEF selesai (status={audit_bundle['report']['status']}): "
                        f"{audit_bundle['report_path']}"
                    )
                except Exception as qc_err:
                    logger.error(f"[QC] Gagal menjalankan audit PEF: {qc_err}")
                    with open(os.path.join(outputs_dir, "qc_report.json"), "w", encoding="utf-8") as qf:
                        json.dump({"status": "ERROR", "error": str(qc_err)}, qf, indent=2)

            # Catat durasi komputasi
            time_stats_path = os.path.join(work_dir, "time_stats.json")
            if os.path.exists(time_stats_path):
                with open(time_stats_path, "r", encoding="utf-8") as f:
                    time_data = json.load(f)
                end_time = time.time()
                time_data["end_time"] = end_time
                time_data["duration_seconds"] = end_time - time_data["start_time"]
                with open(time_stats_path, "w", encoding="utf-8") as f:
                    json.dump(time_data, f)

            if pef_files:
                rel_path = os.path.relpath(pef_files[0], settings.OUTPUTS_DIR)
                return rel_path.replace("\\", "/")
            return f"{task_id}/"

        else:
            log_resp = requests.get(f"{settings.DAISY_API_URL}/jobs/{job_id}/log")
            logger.error(f"Log DAISY Error: {log_resp.text}")
            raise Exception(f"DAISY Gagal dengan status: {status}")

    except requests.exceptions.HTTPError as e:
        logger.error(f"Detail error DAISY API: {e.response.text}")
        raise Exception(f"DAISY API Error: {e.response.status_code} - {e.response.text}")
    except Exception as e:
        logger.error(f"Gagal saat berkomunikasi dengan DAISY API: {e}")
        raise Exception(f"DAISY API Error: {str(e)}")
    finally:
        if job_id:
            try:
                requests.delete(f"{settings.DAISY_API_URL}/jobs/{job_id}", timeout=10)
                logger.info(f"Job DAISY {job_id} berhasil dibersihkan dari server.")
            except Exception as del_err:
                logger.warning(f"Gagal menghapus job DAISY {job_id}: {del_err}")

@celery_app.task(name='app.worker.tasks.periodic_garbage_collection')
def periodic_garbage_collection():
    """Bersihkan file temporer secara berkala melalui Celery Beat."""
    logger.info("Memulai siklus Garbage Collection otomatis...")
    run_garbage_collection(max_age_hours=24)
    return "Siklus GC Selesai"