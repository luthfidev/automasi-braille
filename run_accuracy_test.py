import argparse
import glob
import json
import os
from app.core.config import settings
from app.core.layout_generator import LayoutConfig
from app.qc.evaluator import evaluate_brf_pair
from app.qc.pef_auditor import audit_pef
from app.qc.structure_evaluator import (
    evaluate_xhtml_against_file,
    export_ground_truth_template,
)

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

def load_task_layout(task_dir: str) -> LayoutConfig:
    cfg_path = os.path.join(task_dir, "layout_config.json")
    if os.path.exists(cfg_path):
        with open(cfg_path, "r", encoding="utf-8") as f:
            return LayoutConfig.from_dict(json.load(f))
    return LayoutConfig()

def resolve_xhtml_path(task_id: str) -> str | None:
    candidate = os.path.join(settings.WORKDIR_DIR, task_id, f"{task_id}.xhtml")
    return candidate if os.path.exists(candidate) else None

def main():
    parser = argparse.ArgumentParser(description="Evaluasi PEF, CER/WER, dan F1-Score Struktur")
    parser.add_argument("task_id", nargs="?", default=None, help="Task ID di data/outputs/ (default: terbaru)")
    parser.add_argument(
        "--gt-brf",
        nargs="+",
        default=None,
        help="Satu atau beberapa file .brf ground truth berurutan (mis. front.brf main.brf)",
    )
    parser.add_argument("--gt-structure", default=None, help="Path file JSON ground truth struktur untuk F1-Score")
    parser.add_argument(
        "--export-gt-template",
        default=None,
        help="Ekspor draf anotasi struktur JSON dari XHTML task untuk diverifikasi terhadap PDF asli",
    )
    parser.add_argument("--save-json", default=None, help="Simpan ringkasan hasil evaluasi ke file JSON")
    args = parser.parse_args()

    task_dir = resolve_task_dir(args.task_id)
    if not task_dir:
        print("Folder output tugas tidak ditemukan di data/outputs/.")
        return

    task_id = os.path.basename(task_dir)
    xhtml_path = resolve_xhtml_path(task_id)

    if args.export_gt_template:
        if not xhtml_path:
            print(f"File XHTML tidak ditemukan untuk task {task_id} di data/workdir/.")
            return
        count = export_ground_truth_template(xhtml_path, args.export_gt_template)
        print(f"Draf anotasi ({count} elemen) diekspor ke: {args.export_gt_template}")
        return

    pef_matches = glob.glob(os.path.join(task_dir, "**", "*.pef"), recursive=True)
    brf_matches = glob.glob(os.path.join(task_dir, "**", "*.brf"), recursive=True)

    if not pef_matches:
        print(f"File PEF tidak ditemukan di: {task_dir}")
        return

    cfg = load_task_layout(task_dir)
    pef_path = pef_matches[0]
    eval_bundle = {"task_id": task_id, "layout_config": cfg.to_dict()}

    print(f"\n[1] Audit Struktural PEF ({task_id})")
    report = audit_pef(
        pef_path,
        expected_cols=cfg.cols,
        expected_rows=cfg.rows,
        binding_margin=cfg.binding_margin,
        duplex=cfg.duplex,
    )["report"]
    eval_bundle["pef_audit"] = report

    print(
        f"Status : {report['status']} "
        f"({report['summary']['total_braille_pages']} hal | {cfg.cols}x{cfg.rows} | "
        f"{'Duplex' if cfg.duplex else 'Simplex'})"
    )
    for item in report["checklist"]:
        print(f"  [{item['status']:7s}] {item['label']} -> {item['detail']}")

    print("\n[2] Evaluasi Translasi (CER & WER)")
    gt_brf_list = args.gt_brf
    if not gt_brf_list:
        candidate_gt = os.path.join(settings.DATA_DIR, "ground_truth", f"{task_id}.brf")
        if os.path.exists(candidate_gt):
            gt_brf_list = [candidate_gt]

    if not brf_matches:
        print(f"File BRF hasil sistem tidak ditemukan di: {task_dir}")
    elif not gt_brf_list or not all(os.path.exists(p) for p in gt_brf_list):
        print("Lewati CER/WER: sertakan --gt-brf <file1.brf> [file2.brf ...] atau simpan di data/ground_truth/<task_id>.brf.")
    else:
        try:
            metrics = evaluate_brf_pair(gt_brf_list, brf_matches[0])
            eval_bundle["translation_metrics"] = metrics
            cm = metrics["char_metrics"]
            wm = metrics["word_metrics"]
            print(f"CER : {metrics['cer_score_percent']}% (S={cm['substitutions']}, D={cm['deletions']}, I={cm['insertions']}, ref={cm['ref_length']} char)")
            print(f"WER : {metrics['wer_score_percent']}% (S={wm['substitutions']}, D={wm['deletions']}, I={wm['insertions']}, ref={wm['ref_words']} kata)")
        except Exception as e:
            print(f"Gagal menghitung CER/WER: {e}")

    print("\n[3] Evaluasi Struktur Dokumen (F1-Score)")
    gt_struct = args.gt_structure
    if not gt_struct:
        candidate_struct = os.path.join(settings.DATA_DIR, "ground_truth", f"{task_id}_structure.json")
        if os.path.exists(candidate_struct):
            gt_struct = candidate_struct

    if not xhtml_path:
        print(f"File XHTML tidak ditemukan di data/workdir/{task_id}/.")
    elif not gt_struct or not os.path.exists(gt_struct):
        print("Lewati F1-Score: sertakan --gt-structure <path.json> atau buat draf via --export-gt-template.")
    else:
        struct_res = evaluate_xhtml_against_file(gt_struct, xhtml_path)
        eval_bundle["structure_metrics"] = struct_res
        s = struct_res["summary"]
        print(
            f"Macro-F1: {s['macro_f1']:.4f} | Weighted-F1: {s['weighted_f1']:.4f} | "
            f"Micro-F1: {s['micro_f1']:.4f} (GT={s['gt_count']}, Pred={s['pred_count']}, "
            f"Missed={s['missed_count']}, Extra={s['extra_count']})"
        )
        for cls, vals in struct_res["per_class"].items():
            print(
                f"  {cls:10s} -> P={vals['precision']:.4f} R={vals['recall']:.4f} "
                f"F1={vals['f1']:.4f} (TP={vals['tp']} FP={vals['fp']} FN={vals['fn']})"
            )

    if args.save_json:
        with open(args.save_json, "w", encoding="utf-8") as f:
            json.dump(eval_bundle, f, indent=2, ensure_ascii=False)
        print(f"\nLaporan evaluasi disimpan ke: {args.save_json}")

if __name__ == "__main__":
    main()