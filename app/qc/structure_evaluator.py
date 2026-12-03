from difflib import SequenceMatcher
import json
import re
from typing import Any
import xml.etree.ElementTree as ET

PUA_TOKENS_RE = re.compile(r'[\ue001-\ue004]')
XHTML_NS = "http://www.w3.org/1999/xhtml"

VALID_LABELS = (
    "heading",
    "paragraph",
    "list_item",
    "table",
    "toc_entry",
    "figure",
    "pagebreak",
)

def _local_tag(el: ET.Element) -> str:
    return el.tag.split("}")[-1].lower()

def _clean_display_text(text: str) -> str:
    text = PUA_TOKENS_RE.sub("", text or "")
    return re.sub(r'\s+', ' ', text).strip()

def _normalize_for_match(text: str) -> str:
    text = _clean_display_text(text).lower()
    return re.sub(r'\s+', ' ', text)

def _extract_li_own_text(li_el: ET.Element) -> str:
    parts: list[str] = []
    if li_el.text:
        parts.append(li_el.text)
    for child in li_el:
        if _local_tag(child) not in ("ul", "ol"):
            parts.append("".join(child.itertext()))
        if child.tail:
            parts.append(child.tail)
    return "".join(parts)

def extract_xhtml_elements(xhtml_path: str) -> list[dict[str, str]]:
    """Ekstrak daftar blok semantik (label, text) dari file XHTML hasil parser."""
    tree = ET.parse(xhtml_path)
    root = tree.getroot()
    body = root.find(f".//{{{XHTML_NS}}}body")
    if body is None:
        body = root.find(".//body")
    if body is None:
        body = root

    elements: list[dict[str, str]] = []

    def _walk(el: ET.Element, in_toc: bool = False):
        tag = _local_tag(el)

        if tag == "nav" and el.get("role") == "doc-toc":
            for child in el:
                _walk(child, in_toc=True)
            return

        if tag == "div" and el.get("role") == "doc-pagebreak":
            label_val = (el.get("aria-label") or el.get("title") or "").strip()
            if label_val:
                elements.append({"label": "pagebreak", "text": label_val})
            return

        if tag == "div" and "print-page-end" in (el.get("class") or "").split():
            return

        if tag == "hr":
            return

        if tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
            txt = _clean_display_text("".join(el.itertext()))
            if txt:
                elements.append({"label": "heading", "text": txt})
            return

        if tag == "p":
            txt = _clean_display_text("".join(el.itertext()))
            if txt:
                cls = (el.get("class") or "").split()
                lbl = "figure" if "gambar" in cls else "paragraph"
                elements.append({"label": lbl, "text": txt})
            return

        if tag == "table":
            cells = [
                _clean_display_text("".join(c.itertext()))
                for c in el.iter()
                if _local_tag(c) in ("th", "td")
            ]
            txt = " ".join(c for c in cells if c)
            if txt:
                elements.append({"label": "table", "text": txt})
            return

        if tag == "li":
            txt = _clean_display_text(_extract_li_own_text(el))
            if txt:
                elements.append({
                    "label": "toc_entry" if in_toc else "list_item",
                    "text": txt,
                })
            for child in el:
                if _local_tag(child) in ("ul", "ol"):
                    _walk(child, in_toc=in_toc)
            return

        for child in el:
            _walk(child, in_toc=in_toc)

    _walk(body)
    return elements

def export_ground_truth_template(xhtml_path: str, output_json_path: str) -> int:
    """Ekspor elemen XHTML sebagai draf anotasi JSON untuk diverifikasi manual terhadap PDF asli."""
    elements = extract_xhtml_elements(xhtml_path)
    payload = {
        "notes": "Verifikasi dan koreksi setiap label serta tambahkan blok yang terlewat berdasarkan PDF asli.",
        "valid_labels": list(VALID_LABELS),
        "elements": elements,
    }
    with open(output_json_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)
    return len(elements)

def align_elements(
    gt_elements: list[dict[str, str]],
    pred_elements: list[dict[str, str]],
    similarity_threshold: float = 0.75,
) -> dict[str, Any]:
    """Pasangkan elemen ground truth dan prediksi berdasarkan kemiripan teks."""
    gt_norm = [_normalize_for_match(e.get("text", "")) for e in gt_elements]
    pred_norm = [_normalize_for_match(e.get("text", "")) for e in pred_elements]

    matched_gt: set[int] = set()
    matched_pred: set[int] = set()
    matches: list[dict[str, Any]] = []

    # Pass 1a: exact text match + label sama
    for gi, g_txt in enumerate(gt_norm):
        if not g_txt:
            continue
        g_lbl = gt_elements[gi]["label"]
        for pi, p_txt in enumerate(pred_norm):
            if pi in matched_pred:
                continue
            if g_txt == p_txt and pred_elements[pi]["label"] == g_lbl:
                matched_gt.add(gi)
                matched_pred.add(pi)
                matches.append({
                    "gt_index": gi,
                    "pred_index": pi,
                    "gt_label": g_lbl,
                    "pred_label": g_lbl,
                    "similarity": 1.0,
                })
                break

    # Pass 1b: exact text match lintas label (mendeteksi salah klasifikasi blok)
    for gi, g_txt in enumerate(gt_norm):
        if gi in matched_gt or not g_txt:
            continue
        g_lbl = gt_elements[gi]["label"]
        for pi, p_txt in enumerate(pred_norm):
            if pi in matched_pred:
                continue
            if g_txt == p_txt:
                if g_lbl == "pagebreak" and pred_elements[pi]["label"] != "pagebreak":
                    continue
                matched_gt.add(gi)
                matched_pred.add(pi)
                matches.append({
                    "gt_index": gi,
                    "pred_index": pi,
                    "gt_label": g_lbl,
                    "pred_label": pred_elements[pi]["label"],
                    "similarity": 1.0,
                })
                break

    # Pass 2: fuzzy text match untuk blok non-pagebreak
    candidates: list[tuple[float, int, int, int]] = []
    for gi, g_txt in enumerate(gt_norm):
        if gi in matched_gt or not g_txt or gt_elements[gi]["label"] == "pagebreak":
            continue
        g_len = len(g_txt)
        for pi, p_txt in enumerate(pred_norm):
            if pi in matched_pred or not p_txt or pred_elements[pi]["label"] == "pagebreak":
                continue
            p_len = len(p_txt)
            if min(g_len, p_len) / max(g_len, p_len) < 0.5:
                continue
            sm = SequenceMatcher(None, g_txt, p_txt)
            if sm.quick_ratio() < similarity_threshold:
                continue
            ratio = sm.ratio()
            if ratio >= similarity_threshold:
                same_lbl = 1 if gt_elements[gi]["label"] == pred_elements[pi]["label"] else 0
                candidates.append((ratio, same_lbl, gi, pi))

    candidates.sort(key=lambda item: (item[0], item[1]), reverse=True)
    for ratio, _, gi, pi in candidates:
        if gi in matched_gt or pi in matched_pred:
            continue
        matched_gt.add(gi)
        matched_pred.add(pi)
        matches.append({
            "gt_index": gi,
            "pred_index": pi,
            "gt_label": gt_elements[gi]["label"],
            "pred_label": pred_elements[pi]["label"],
            "similarity": round(ratio, 4),
        })

    unmatched_gt = [gi for gi in range(len(gt_elements)) if gi not in matched_gt]
    unmatched_pred = [pi for pi in range(len(pred_elements)) if pi not in matched_pred]

    return {
        "matches": matches,
        "unmatched_gt": unmatched_gt,
        "unmatched_pred": unmatched_pred,
    }

def evaluate_structure(
    gt_elements: list[dict[str, str]],
    pred_elements: list[dict[str, str]],
    similarity_threshold: float = 0.75,
) -> dict[str, Any]:
    """Hitung Precision, Recall, F1-Score per kelas, agregat, dan Confusion Matrix."""
    alignment = align_elements(gt_elements, pred_elements, similarity_threshold)

    classes = sorted(
        {e["label"] for e in gt_elements} | {e["label"] for e in pred_elements}
    )
    matrix_keys = classes + ["NONE"]
    cm: dict[str, dict[str, int]] = {
        g: {p: 0 for p in matrix_keys} for g in matrix_keys
    }

    misclassifications: list[dict[str, Any]] = []
    for m in alignment["matches"]:
        g_lbl = m["gt_label"]
        p_lbl = m["pred_label"]
        cm[g_lbl][p_lbl] += 1
        if g_lbl != p_lbl:
            misclassifications.append({
                "gt_label": g_lbl,
                "pred_label": p_lbl,
                "gt_text": gt_elements[m["gt_index"]]["text"][:100],
                "pred_text": pred_elements[m["pred_index"]]["text"][:100],
                "similarity": m["similarity"],
            })

    missed_blocks: list[dict[str, str]] = []
    for gi in alignment["unmatched_gt"]:
        g_lbl = gt_elements[gi]["label"]
        cm[g_lbl]["NONE"] += 1
        missed_blocks.append({
            "gt_label": g_lbl,
            "text": gt_elements[gi]["text"][:100],
        })

    extra_blocks: list[dict[str, str]] = []
    for pi in alignment["unmatched_pred"]:
        p_lbl = pred_elements[pi]["label"]
        cm["NONE"][p_lbl] += 1
        extra_blocks.append({
            "pred_label": p_lbl,
            "text": pred_elements[pi]["text"][:100],
        })

    per_class: dict[str, dict[str, Any]] = {}
    total_tp = 0
    total_fp = 0
    total_fn = 0
    total_support = 0

    for cls in classes:
        tp = cm[cls][cls]
        fp = sum(cm[g][cls] for g in matrix_keys if g != cls)
        fn = sum(cm[cls][p] for p in matrix_keys if p != cls)
        support = tp + fn

        precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = (2 * precision * recall) / (precision + recall) if (precision + recall) > 0 else 0.0

        per_class[cls] = {
            "tp": tp,
            "fp": fp,
            "fn": fn,
            "support": support,
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1": round(f1, 4),
        }
        total_tp += tp
        total_fp += fp
        total_fn += fn
        total_support += support

    macro_p = sum(v["precision"] for v in per_class.values()) / len(classes) if classes else 0.0
    macro_r = sum(v["recall"] for v in per_class.values()) / len(classes) if classes else 0.0
    macro_f1 = sum(v["f1"] for v in per_class.values()) / len(classes) if classes else 0.0

    weighted_f1 = (
        sum(v["f1"] * v["support"] for v in per_class.values()) / total_support
        if total_support > 0
        else 0.0
    )

    micro_p = total_tp / (total_tp + total_fp) if (total_tp + total_fp) > 0 else 0.0
    micro_r = total_tp / (total_tp + total_fn) if (total_tp + total_fn) > 0 else 0.0
    micro_f1 = (2 * micro_p * micro_r) / (micro_p + micro_r) if (micro_p + micro_r) > 0 else 0.0

    return {
        "summary": {
            "gt_count": len(gt_elements),
            "pred_count": len(pred_elements),
            "matched_count": len(alignment["matches"]),
            "missed_count": len(missed_blocks),
            "extra_count": len(extra_blocks),
            "macro_precision": round(macro_p, 4),
            "macro_recall": round(macro_r, 4),
            "macro_f1": round(macro_f1, 4),
            "weighted_f1": round(weighted_f1, 4),
            "micro_precision": round(micro_p, 4),
            "micro_recall": round(micro_r, 4),
            "micro_f1": round(micro_f1, 4),
        },
        "per_class": per_class,
        "confusion_matrix": cm,
        "errors": {
            "misclassifications": misclassifications[:50],
            "missed_blocks": missed_blocks[:50],
            "extra_blocks": extra_blocks[:50],
        },
    }

def evaluate_xhtml_against_file(
    gt_json_path: str,
    xhtml_path: str,
    similarity_threshold: float = 0.75,
) -> dict[str, Any]:
    """Muat file anotasi ground truth JSON dan evaluasi terhadap file XHTML."""
    with open(gt_json_path, "r", encoding="utf-8") as f:
        gt_data = json.load(f)
    gt_elements = gt_data["elements"] if isinstance(gt_data, dict) else gt_data
    pred_elements = extract_xhtml_elements(xhtml_path)
    return evaluate_structure(gt_elements, pred_elements, similarity_threshold)