import argparse
import glob
import os
from app.core.config import settings
from app.qc.evaluator import calculate_cer
from app.qc.pef_auditor import audit_pef


def resolve_task_dir(task_id: str | None) -> str | None:
    if task_id:
        candidate = os.path.join(settings.OUTPUTS_DIR, task_id)
        return candidate if os.path.isdir(candidate) else None

    pef_files = glob.glob(os.path.join(settings.OUTPUTS_DIR, "*", "**", "*.pef"), recursive=True)
    if not pef_files:
        return None
    latest_pef = max(pef_files, key=os.path.getmtime)
    rel = os.path.relpath(latest_pef, settings.OUTPUTS_DIR)
    return os.path.join(settings.OUTPUTS_DIR, rel.split(os.sep)[0])


def main():
    parser = argparse.ArgumentParser(description="Evaluasi Struktural PEF (v2) & Akurasi CER")
    parser.add_argument("task_id", nargs="?", default=None, help="Task ID di data/outputs/ (default: terbaru)")
    args = parser.parse_args()

    task_dir = resolve_task_dir(args.task_id)
    if not task_dir:
        print("Folder output tugas tidak ditemukan di data/outputs/.")
        return

    pef_matches = glob.glob(os.path.join(task_dir, "**", "*.pef"), recursive=True)
    brf_matches = glob.glob(os.path.join(task_dir, "**", "*.brf"), recursive=True)
    acuan_brf = os.path.join(settings.DATA_DIR, "ground_truth", "ground_truth.brf")

    if not pef_matches:
        print(f"File PEF tidak ditemukan di: {task_dir}")
        return

    pef_path = pef_matches[0]
    print(f"\n[1] Audit Struktural PEF ({os.path.basename(task_dir)})")
    report = audit_pef(pef_path)["report"]
    print(f"Status Keseluruhan : {report['status']} ({report['summary']['total_braille_pages']} halaman)")
    for item in report["checklist"]:
        print(f"  [{item['status']:7s}] {item['label']} -> {item['detail']}")

    print("\n[2] Evaluasi CER")
    if not brf_matches:
        print(f"File BRF tidak ditemukan di: {task_dir}")
        return
    if not os.path.exists(acuan_brf):
        print(f"File Ground Truth BRF tidak ditemukan di: {acuan_brf}")
        return

    try:
        cer = calculate_cer(acuan_brf, brf_matches[0])
        print(f"Character Error Rate (CER) : {cer['cer_score_percent']}%")
        print(f"  * Substitusi : {cer['substitutions']}")
        print(f"  * Delesi     : {cer['deletions']}")
        print(f"  * Insersi    : {cer['insertions']}")
    except Exception as e:
        print(f"Gagal memproses perhitungan CER: {e}")

if __name__ == "__main__":
    main()