import argparse
import json
import os
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from typing import Any

from collections import Counter
from app.core.config import settings

PEF_NS = {"pef": "http://www.daisy.org/ns/2008/pef"}

# Peta Braille 6-titik EBI (sinkron dengan resources/id-g1.utb)
BRAILLE_LETTERS = {
    "⠁": "a", "⠃": "b", "⠉": "c", "⠙": "d", "⠑": "e",
    "⠋": "f", "⠛": "g", "⠓": "h", "⠊": "i", "⠚": "j",
    "⠅": "k", "⠇": "l", "⠍": "m", "⠝": "n", "⠕": "o",
    "⠏": "p", "⠟": "q", "⠗": "r", "⠎": "s", "⠞": "t",
    "⠥": "u", "⠧": "v", "⠺": "w", "⠭": "x", "⠽": "y",
    "⠵": "z",
}

BRAILLE_DIGITS = {
    "⠁": "1", "⠃": "2", "⠉": "3", "⠙": "4", "⠑": "5",
    "⠋": "6", "⠛": "7", "⠓": "8", "⠊": "9", "⠚": "0",
}

BRAILLE_SINGLE_PUNCT = {
    "⠀": " ", "⠂": ",", "⠆": ";", "⠒": ":", "⠲": ".",
    "⠖": "!", "⠤": "-", "⠌": "/", "⠄": "'",
    "⠯": "&", "⠿": "|", "⠜": ">",
}

def int_to_lower_roman(num: int) -> str:
    if num <= 0:
        return ""
    pairs = [
        (1000, "m"), (900, "cm"), (500, "d"), (400, "cd"),
        (100, "c"), (90, "xc"), (50, "l"), (40, "xl"),
        (10, "x"), (9, "ix"), (5, "v"), (4, "iv"), (1, "i"),
    ]
    res = []
    for val, sym in pairs:
        while num >= val:
            res.append(sym)
            num -= val
    return "".join(res)

def is_braille_unicode(ch: str) -> bool:
    code = ord(ch)
    return 0x2800 <= code <= 0x28FF

def is_six_dot_braille(ch: str) -> bool:
    code = ord(ch)
    return 0x2800 <= code <= 0x283F

class EBIBrailleDecoder:
    """
    Dekoder deterministik Braille Grade 1 Bahasa Indonesia (Kepmendiknas 53/U/2000)
    yang disinkronkan dengan aturan resources/id-g1.utb, termasuk state lintas baris
    untuk capital passage (⠠⠠⠠...⠠⠠) dan toggle tanda kurung (⠶).
    """

    def __init__(self) -> None:
        self.cap_passage = False
        self.paren_open = False

    def reset_passage_state(self) -> None:
        self.cap_passage = False
        self.paren_open = False

    def decode_line(
        self,
        braille_str: str,
        preserve_state: bool = True,
        show_cursive: bool = True,
    ) -> str:
        if not braille_str:
            if preserve_state:
                self.reset_passage_state()
            return ""

        out: list[str] = []
        num_mode = False
        cap_next = False
        cap_word = False
        cap_passage = self.cap_passage if preserve_state else False
        paren_open = self.paren_open if preserve_state else False

        i = 0
        n = len(braille_str)

        while i < n:
            ch = braille_str[i]

            # Spasi mereset mode angka dan kapital kata (cap_passage tetap aktif)
            if ch == "⠀":
                out.append(" ")
                num_mode = False
                cap_next = False
                cap_word = False
                i += 1
                continue

            # Leader atau elipsis (>= 3 titik-3)
            if ch == "⠄" and i + 2 < n and braille_str[i + 1] == "⠄" and braille_str[i + 2] == "⠄":
                j = i
                while j < n and braille_str[j] == "⠄":
                    j += 1
                out.append("." * (j - i))
                num_mode = False
                i = j
                continue

            # Tanda pisah (⠤⠤) dan garis pemisah panjang
            if ch == "⠤" and i + 1 < n and braille_str[i + 1] == "⠤":
                j = i
                while j < n and braille_str[j] == "⠤":
                    j += 1
                out.append("-" * (j - i))
                num_mode = False
                i = j
                continue

            # Simbol multi-sel EBI (sinkron id-g1.utb)
            if i + 1 < n:
                pair = braille_str[i:i + 2]
                if pair == "⠢⠔":
                    out.append("±")
                    num_mode = False
                    i += 2
                    continue
                if pair == "⠔⠔":
                    out.append("*")
                    num_mode = False
                    i += 2
                    continue
                if pair == "⠈⠁":
                    out.append("@")
                    num_mode = False
                    i += 2
                    continue
                if pair == "⠠⠦":
                    out.append("‘")
                    num_mode = False
                    i += 2
                    continue
                if pair == "⠴⠄":
                    out.append("’")
                    num_mode = False
                    i += 2
                    continue

            if ch == "⠼":
                num_mode = True
                cap_next = False
                cap_word = False
                i += 1
                continue

            # Nonumsign / tanda huruf (⠰)
            if ch == "⠰":
                num_mode = False
                i += 1
                continue

            # Cek decpoint (⠨) saat mode angka, selain itu tanda kursif
            if ch == "⠨":
                if num_mode:
                    out.append(",")
                    i += 1
                    continue
                if i + 1 < n and braille_str[i + 1] == "⠨":
                    if show_cursive:
                        out.append("__")
                    i += 2
                else:
                    if show_cursive:
                        out.append("_")
                    i += 1
                continue

            # Indikator kapital (⠠ / ⠠⠠ / ⠠⠠⠠)
            if ch == "⠠":
                num_mode = False
                if i + 2 < n and braille_str[i + 1] == "⠠" and braille_str[i + 2] == "⠠":
                    cap_passage = True
                    cap_word = False
                    cap_next = False
                    i += 3
                elif i + 1 < n and braille_str[i + 1] == "⠠":
                    if cap_passage:
                        # Penutup kapital kalimat (EBI C.14.d): kata ini kapital, berikutnya normal
                        cap_passage = False
                        cap_word = True
                    else:
                        cap_word = True
                    cap_next = False
                    i += 2
                else:
                    cap_next = True
                    i += 1
                continue

            # Mode angka (look-ahead titik ribuan vs koma akhir)
            if num_mode:
                if ch in BRAILLE_DIGITS:
                    out.append(BRAILLE_DIGITS[ch])
                    i += 1
                    continue
                if ch == "⠂":
                    if i + 1 < n and braille_str[i + 1] in BRAILLE_DIGITS:
                        out.append(".")  # Titik ribuan / nomor (midnum . 2)
                    else:
                        out.append(",")  # Koma di belakang angka
                        num_mode = False
                    i += 1
                    continue
                if ch in ("⠒", "⠤", "⠌"):
                    out.append(BRAILLE_SINGLE_PUNCT[ch])
                    i += 1
                    continue
                if ch == "⠲":
                    out.append(".")
                    num_mode = False
                    i += 1
                    continue
                num_mode = False

            # Tanda kurung toggle (⠶)
            if ch == "⠶":
                out.append(")" if paren_open else "(")
                paren_open = not paren_open
                cap_word = False
                i += 1
                continue

            # Tanda petik buka vs tanda tanya (sama-sama ⠦) dan petik tutup (⠴)
            if ch == "⠦":
                prev_is_boundary = (not out) or (out[-1] in (" ", "(", "[", "‘"))
                out.append("“" if prev_is_boundary else "?")
                cap_word = False
                i += 1
                continue
            if ch == "⠴":
                out.append("”")
                cap_word = False
                i += 1
                continue

            if ch in BRAILLE_LETTERS:
                letter = BRAILLE_LETTERS[ch]
                if cap_passage or cap_word or cap_next:
                    letter = letter.upper()
                    cap_next = False
                out.append(letter)
                i += 1
                continue

            if ch in BRAILLE_SINGLE_PUNCT:
                out.append(BRAILLE_SINGLE_PUNCT[ch])
                if ch not in ("⠤", "⠄"):
                    cap_word = False
                i += 1
                continue

            # Biarkan karakter tak dikenal apa adanya (termasuk fallback 7/8-titik)
            out.append(ch)
            i += 1

        if preserve_state:
            self.cap_passage = cap_passage
            self.paren_open = paren_open

        return "".join(out)

def decode_braille_line(braille_str: str, show_cursive: bool = True) -> str:
    return EBIBrailleDecoder().decode_line(
        braille_str,
        preserve_state=False,
        show_cursive=show_cursive,
    )

def _load_defined_table_chars(table_path: str | None = None) -> set[str]:
    """Baca karakter yang terdefinisi pada tabel Liblouis id-g1.utb."""
    defined = set(
        "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
        " \t\r\n\u00a0\u200b\ue001\ue002\ue003\ue004"
    )
    path = table_path or settings.CUSTOM_TABLE_PATH
    if not os.path.exists(path):
        return defined
    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        for raw_line in f:
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split()
            if len(parts) < 3:
                continue
            idx = 1 if parts[0] not in ("noback", "nofor") else 2
            if idx + 1 >= len(parts):
                continue
            op, token = parts[idx - 1], parts[idx]
            if op in ("letter", "lowercase", "uppercase", "digit", "punctuation", "sign", "math", "space", "always"):
                if len(token) == 1:
                    defined.add(token)
                elif re.fullmatch(r'\\x[0-9a-fA-F]{4}', token):
                    defined.add(chr(int(token[2:], 16)))
    return defined


def _scan_unmapped_xhtml_symbols(pef_path: str, xhtml_path: str | None = None) -> dict[str, int]:
    """Pindai karakter di .xhtml yang tidak terdaftar di id-g1.utb agar simbol asli tetap terlapor."""
    candidate = xhtml_path
    if not candidate:
        norm_pef = os.path.normpath(pef_path)
        parts = norm_pef.split(os.sep)
        if "outputs" in parts:
            idx = parts.index("outputs")
            if idx + 1 < len(parts):
                tid = parts[idx + 1]
                auto_xhtml = os.path.join(settings.WORKDIR_DIR, tid, f"{tid}.xhtml")
                if os.path.exists(auto_xhtml):
                    candidate = auto_xhtml
    if not candidate or not os.path.exists(candidate):
        return {}

    try:
        root = ET.parse(candidate).getroot()
        ns = "{http://www.w3.org/1999/xhtml}"
        body = root.find(f".//{ns}body")
        target = body if body is not None else root
        defined = _load_defined_table_chars()
        counts = Counter(ch for ch in "".join(target.itertext()) if ch not in defined)
        return dict(sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])))
    except Exception:
        return {}

def audit_pef(
    pef_path: str,
    expected_cols: int = settings.BRAILLE_COLS,
    expected_rows: int = settings.BRAILLE_ROWS,
    binding_margin: int = settings.BRAILLE_BINDING_MARGIN,
    duplex: bool = True,
    xhtml_path: str | None = None,
) -> dict[str, Any]:
    """Audit struktural penuh (read-only) terhadap file .pef dan siapkan data Dual-View."""
    tree = ET.parse(pef_path)
    root = tree.getroot()

    volumes = root.findall(".//pef:volume", PEF_NS)
    total_volumes = len(volumes)
    total_sections = 0
    total_pages = 0

    grid_config_warnings: list[dict[str, Any]] = []
    grid_col_errors: list[dict[str, Any]] = []
    grid_row_errors: list[dict[str, Any]] = []
    non_braille_errors: list[dict[str, Any]] = []
    eight_dot_errors: list[dict[str, Any]] = []
    unmapped_symbol_warnings: list[dict] = []
    total_unmapped_cells = 0
    top_of_page_warnings: list[dict[str, Any]] = []
    blank_pages: list[dict[str, Any]] = []
    duplex_margin_warnings: list[dict[str, Any]] = []
    page_number_warnings: list[dict[str, Any]] = []
    broken_number_warnings: list[dict[str, Any]] = []

    toc_resolved_entries: list[dict[str, Any]] = []
    toc_unresolved_entries: list[dict[str, Any]] = []
    page_records: list[dict[str, Any]] = []

    critical_page_numbers: set[int] = set()
    section_start_pages: list[int] = []
    separator_pages: list[int] = []
    toc_pages: list[int] = []
    cursive_pages: list[int] = []

    in_toc_zone = False

    for v_idx, vol in enumerate(volumes, start=1):
        vol_cols = int(vol.get("cols", expected_cols))
        vol_rows = int(vol.get("rows", expected_rows))
        if vol_cols != expected_cols or vol_rows != expected_rows:
            grid_config_warnings.append({
                "volume": v_idx,
                "actual": f"{vol_cols}x{vol_rows}",
                "expected": f"{expected_cols}x{expected_rows}",
            })

        sections = vol.findall("./pef:section", PEF_NS)

        for s_idx, sec in enumerate(sections, start=1):
            total_sections += 1
            pages = sec.findall("./pef:page", PEF_NS)
            in_toc_zone = False  # Reset zona TOC setiap ganti section
            section_mode: str | None = None  # "roman" | "arabic"
            expected_num_in_sec = 0

            for p_in_sec, page in enumerate(pages, start=1):
                total_pages += 1
                if p_in_sec == 1:
                    section_start_pages.append(total_pages)
                    critical_page_numbers.add(total_pages)

                row_nodes = page.findall("./pef:row", PEF_NS)
                raw_rows = [(r.text or "") for r in row_nodes]
                row_count = len(raw_rows)
                max_cols = max((len(r) for r in raw_rows), default=0)

                is_blank = all(not r.strip("⠀") for r in raw_rows)
                if is_blank:
                    blank_pages.append({
                        "page": total_pages,
                        "section": s_idx,
                        "page_in_section": p_in_sec,
                    })
                    critical_page_numbers.add(total_pages)

                # Cek batas tinggi halaman
                if row_count > vol_rows:
                    grid_row_errors.append({
                        "page": total_pages,
                        "rows": row_count,
                        "limit": vol_rows,
                    })
                    critical_page_numbers.add(total_pages)

                # Cek lebar baris, karakter non-Braille, dan fallback 7/8-titik
                for r_idx, row_text in enumerate(raw_rows, start=1):
                    if len(row_text) > vol_cols:
                        grid_col_errors.append({
                            "page": total_pages,
                            "line": r_idx,
                            "cols": len(row_text),
                            "limit": vol_cols,
                        })
                        critical_page_numbers.add(total_pages)

                    bad_non_braille = [c for c in row_text if not is_braille_unicode(c)]
                    if bad_non_braille:
                        non_braille_errors.append({
                            "page": total_pages,
                            "line": r_idx,
                            "chars": "".join(sorted(set(bad_non_braille))),
                        })
                        critical_page_numbers.add(total_pages)

                    bad_8dot = [c for c in row_text if is_braille_unicode(c) and not is_six_dot_braille(c)]
                    if bad_8dot:
                        eight_dot_errors.append({
                            "page": total_pages,
                            "line": r_idx,
                            "chars": "".join(sorted(set(bad_8dot))),
                            "latin_preview": decode_braille_line(row_text).strip(),
                        })
                        critical_page_numbers.add(total_pages)
                    
                    full6_count = row_text.count("\u283f")
                    if full6_count:
                        total_unmapped_cells += full6_count
                        unmapped_symbol_warnings.append({
                            "page": total_pages,
                            "line": r_idx,
                            "count": full6_count,
                            "latin_preview": decode_braille_line(row_text).strip(),
                        })
                        critical_page_numbers.add(total_pages)

                # Pisahkan header, body, dan footer
                header_braille = raw_rows[0] if row_count >= 1 else ""
                footer_braille = raw_rows[-1] if row_count >= 2 else ""
                body_rows = raw_rows[1:-1] if row_count > 2 else raw_rows[1:]

                header_latin = decode_braille_line(header_braille).strip()
                footer_latin = decode_braille_line(footer_braille).strip()

                # Dekode baris secara stateful untuk Dual-View
                page_decoder = EBIBrailleDecoder()
                decoded_rows: list[str] = []
                for idx_r, r_txt in enumerate(raw_rows):
                    if idx_r == 0 or (row_count >= 2 and idx_r == row_count - 1):
                        decoded_rows.append(decode_braille_line(r_txt))
                    else:
                        decoded_rows.append(page_decoder.decode_line(r_txt, preserve_state=True))

                if not is_blank:
                    # Validasi urutan nomor halaman (Romawi -> Arab)
                    if expected_num_in_sec == 0:
                        if header_latin.isdigit():
                            section_mode = "arabic"
                            expected_num_in_sec = int(header_latin)
                        elif header_latin and all(c in "ivxlcdm" for c in header_latin):
                            section_mode = "roman"
                            expected_num_in_sec = 1
                        else:
                            page_number_warnings.append({
                                "page": total_pages,
                                "section": s_idx,
                                "actual": header_latin,
                                "expected": "angka Romawi / Arab",
                            })
                            critical_page_numbers.add(total_pages)
                    else:
                        expected_num_in_sec += 1
                        expected_str = (
                            str(expected_num_in_sec)
                            if section_mode == "arabic"
                            else int_to_lower_roman(expected_num_in_sec)
                        )
                        if header_latin != expected_str:
                            page_number_warnings.append({
                                "page": total_pages,
                                "section": s_idx,
                                "actual": header_latin,
                                "expected": expected_str,
                            })
                            critical_page_numbers.add(total_pages)

                    # Validasi margin jilid (duplex: ganjil=kiri, genap=kanan; simplex: semua=kiri)
                    if binding_margin > 0:
                        check_left_margin = (not duplex) or (p_in_sec % 2 == 1)
                        if check_left_margin:
                            for r_idx, b_row in enumerate(body_rows, start=2):
                                if b_row.strip("⠀"):
                                    leading_blanks = len(b_row) - len(b_row.lstrip("⠀"))
                                    if leading_blanks < binding_margin:
                                        duplex_margin_warnings.append({
                                            "page": total_pages,
                                            "side": "right" if duplex else "simplex",
                                            "line": r_idx,
                                            "detail": f"Margin kiri hanya {leading_blanks} sel (minimal {binding_margin}).",
                                        })
                                        critical_page_numbers.add(total_pages)
                                        break
                        else:
                            max_left_cols = vol_cols - binding_margin
                            if max_cols > max_left_cols:
                                duplex_margin_warnings.append({
                                    "page": total_pages,
                                    "side": "left",
                                    "line": 0,
                                    "detail": f"Lebar maksimum {max_cols} sel melanggar margin kanan {binding_margin} (batas {max_left_cols}).",
                                })
                                critical_page_numbers.add(total_pages)

                # Cek garis pemisah print-page-end di baris pertama konten
                first_non_empty_body = next((r for r in body_rows if r.strip("⠀")), "")
                if re.match(r"^⠀*⠤{5,}", first_non_empty_body):
                    top_of_page_warnings.append({
                        "page": total_pages,
                        "content_latin": decode_braille_line(first_non_empty_body).strip(),
                    })
                    critical_page_numbers.add(total_pages)

                if any(re.match(r"^⠀*⠤{5,}", r) for r in body_rows):
                    separator_pages.append(total_pages)

                # Catat halaman yang mengandung kursif (⠨ di luar mode angka)
                if any(re.search(r"(?<!⠼)⠨", r) and "⠸" not in r for r in body_rows):
                    if any("_" in decoded_rows[idx_b] for idx_b in range(1, max(1, row_count - 1))):
                        cursive_pages.append(total_pages)

                # Deteksi angka berpenghubung terputus lintas baris tanpa ⠼
                prev_row_braille = ""
                for idx_b, b_row in enumerate(body_rows, start=2):
                    stripped_curr = b_row.lstrip("⠀")
                    if prev_row_braille:
                        BRAILLE_DIGIT_SET = "⠁⠃⠉⠙⠑⠋⠛⠓⠊⠚"
                        # Baris sebelumnya diakhiri angka + tanda hubung (⠼...⠤)
                        if re.search(rf"⠼[{BRAILLE_DIGIT_SET}⠤]+⠤$", prev_row_braille.rstrip("⠀")):
                            # Baris saat ini diawali pola digit a-j tanpa ⠼
                            if re.match(rf"^[{BRAILLE_DIGIT_SET}]{{2,}}(?:⠤[{BRAILLE_DIGIT_SET}]+)+", stripped_curr):
                                broken_number_warnings.append({
                                    "page": total_pages,
                                    "line": idx_b,
                                    "prev_latin": decode_braille_line(prev_row_braille).strip(),
                                    "curr_latin": decode_braille_line(b_row).strip(),
                                })
                                critical_page_numbers.add(total_pages)
                    prev_row_braille = b_row

                # Audit format entri di dalam zona daftar isi
                for idx_b, b_row in enumerate(body_rows, start=2):
                    latin_clean = decoded_rows[idx_b - 1].strip() if (idx_b - 1) < len(decoded_rows) else ""
                    if latin_clean.upper() == "DAFTAR ISI":
                        in_toc_zone = True
                        if total_pages not in toc_pages:
                            toc_pages.append(total_pages)
                            critical_page_numbers.add(total_pages)
                        continue

                    if in_toc_zone:
                        # Keluar zona TOC setelah garis pemisah halaman
                        if re.match(r"^⠀*⠤{5,}", b_row):
                            in_toc_zone = False
                            continue

                        if "⠄⠄⠄" in b_row:
                            if total_pages not in toc_pages:
                                toc_pages.append(total_pages)
                                critical_page_numbers.add(total_pages)

                            tail = re.split(r"⠄{3,}", b_row)[-1].rstrip("⠀")
                            tail_stripped = tail.lstrip("⠀")
                            if not tail_stripped:
                                toc_unresolved_entries.append({
                                    "page": total_pages,
                                    "line": idx_b,
                                    "latin": latin_clean,
                                })
                            else:
                                # Pastikan tepat 2 sel kosong (⠀⠀) antara nomor halaman referensi dan Braille
                                has_exact_double_blank = bool(re.search(r"[^⠀]⠀⠀[^⠀]", tail_stripped))
                                toc_resolved_entries.append({
                                    "page": total_pages,
                                    "line": idx_b,
                                    "has_double_blank": has_exact_double_blank,
                                    "tail_braille": tail_stripped,
                                    "latin": latin_clean,
                                })

                page_records.append({
                    "page": total_pages,
                    "volume": v_idx,
                    "section": s_idx,
                    "page_in_section": p_in_sec,
                    "side": "right" if (p_in_sec % 2 == 1) else "left",
                    "is_blank": is_blank,
                    "row_count": row_count,
                    "max_cols": max_cols,
                    "header_latin": header_latin,
                    "footer_latin": footer_latin,
                    "rows": raw_rows,
                    "decoded_rows": decoded_rows,
                })

    # Pilih halaman representatif untuk Dual-View sampel
    for sp in separator_pages[:2]:
        critical_page_numbers.add(sp)
    for cp in cursive_pages[:2]:
        critical_page_numbers.add(cp)
    if total_pages > 0:
        critical_page_numbers.add(total_pages)

    # Susun ringkasan checklist QC
    toc_resolved_count = len(toc_resolved_entries)
    toc_valid_spacing = sum(1 for e in toc_resolved_entries if e["has_double_blank"])
    toc_missing_spacing = toc_resolved_count - toc_valid_spacing
    toc_unresolved_count = len(toc_unresolved_entries)

    unmapped_symbols_breakdown = _scan_unmapped_xhtml_symbols(pef_path, xhtml_path=xhtml_path)
    symbol_summary = ", ".join(
        f"'{ch}' (U+{ord(ch):04X}: {cnt}x)" for ch, cnt in list(unmapped_symbols_breakdown.items())[:10]
    )

    checklist = [
        {
            "id": "grid_cols",
            "label": f"Lebar Baris <= {expected_cols} Sel",
            "status": "PASS" if not grid_col_errors else "FAIL",
            "detail": (
                "Seluruh baris sesuai batas sel."
                if not grid_col_errors
                else f"{len(grid_col_errors)} baris melebihi {expected_cols} sel."
            ),
        },
        {
            "id": "grid_rows",
            "label": f"Tinggi Halaman <= {expected_rows} Baris",
            "status": "PASS" if not grid_row_errors else "FAIL",
            "detail": (
                "Seluruh halaman sesuai batas baris."
                if not grid_row_errors
                else f"{len(grid_row_errors)} halaman melebihi {expected_rows} baris."
            ),
        },
        {
            "id": "six_dot_braille",
            "label": "Kebersihan Braille 6-Titik (0 Non-Braille & 0 Fallback 7/8-Titik)",
            "status": "PASS" if (not non_braille_errors and not eight_dot_errors) else "FAIL",
            "detail": (
                "100% karakter berupa Braille 6-titik valid (U+2800–U+283F)."
                if (not non_braille_errors and not eight_dot_errors)
                else f"{len(non_braille_errors)} baris non-Braille, {len(eight_dot_errors)} baris fallback 7/8-titik (simbol belum terdaftar di id-g1.utb)."
            ),
        },
        {
            "id": "unmapped_symbols",
            "label": "Simbol Belum Terpetakan EBI (Sel Penuh ⠿)",
            "status": "PASS" if not unmapped_symbol_warnings else "WARNING",
            "detail": (
                "Seluruh simbol terpetakan pada tabel EBI id-g1.utb (0 sel penuh ⠿)."
                if not unmapped_symbol_warnings
                else (
                    f"Ditemukan {total_unmapped_cells} sel penuh (⠿) pada {len(unmapped_symbol_warnings)} baris"
                    + (f" — simbol asal: {symbol_summary}." if symbol_summary else ".")
                )
            ),
        },
        {
            "id": "page_numbering",
            "label": "Urutan Nomor Halaman (Romawi Frontmatter -> Arab Mainmatter)",
            "status": "PASS" if not page_number_warnings else "WARNING",
            "detail": (
                "Seluruh penomoran halaman berurutan konsisten."
                if not page_number_warnings
                else f"{len(page_number_warnings)} halaman memiliki anomali nomor halaman."
            ),
        },
        {
            "id": "duplex_margin",
            "label": (
                f"Margin Jilid Duplex ({binding_margin} Sel Ganjil/Genap)"
                if duplex
                else f"Margin Jilid Simplex ({binding_margin} Sel Kiri)"
            ),
            "status": "PASS" if not duplex_margin_warnings else "WARNING",
            "detail": (
                "Margin jilid sesuai konfigurasi."
                if not duplex_margin_warnings
                else f"{len(duplex_margin_warnings)} halaman melanggar batas margin jilid."
            ),
        },
        {
            "id": "top_of_page",
            "label": "Proteksi Pemisah Halaman (:top-of-page)",
            "status": "PASS" if not top_of_page_warnings else "WARNING",
            "detail": (
                "Tidak ada garis pemisah halaman di baris pertama konten."
                if not top_of_page_warnings
                else f"{len(top_of_page_warnings)} halaman memiliki garis pemisah di baris pertama."
            ),
        },
        {
            "id": "toc_spacing",
            "label": "Format Daftar Isi (Spasi Ganda 2 Sel Kosong)",
            "status": (
                "PASS"
                if (toc_resolved_count > 0 and toc_missing_spacing == 0)
                else ("WARNING" if toc_resolved_count > 0 else "INFO")
            ),
            "detail": (
                f"{toc_valid_spacing}/{toc_resolved_count} entri TOC teresolusi memiliki tepat 2 sel kosong."
                + (f" ({toc_unresolved_count} entri tidak teresolusi/di luar cakupan halaman PDF.)" if toc_unresolved_count else "")
                if (toc_resolved_count > 0 or toc_unresolved_count > 0)
                else "Tidak terdeteksi zona Daftar Isi pada dokumen ini."
            ),
        },
        {
            "id": "blank_pages",
            "label": "Deteksi Halaman Kosong (Blank Page)",
            "status": "PASS" if not blank_pages else "INFO",
            "detail": (
                "Tidak terdapat halaman kosong di dalam dokumen."
                if not blank_pages
                else f"Terdapat {len(blank_pages)} halaman kosong: hal. {[b['page'] for b in blank_pages]}."
            ),
        },
        {
            "id": "broken_hyphen_numbers",
            "label": "Keutuhan Angka Berpenghubung Lintas Baris (ISBN/Tanggal)",
            "status": "PASS" if not broken_number_warnings else "WARNING",
            "detail": (
                "Tidak ditemukan angka berpenghubung kehilangan tanda angka (⠼) saat ganti baris."
                if not broken_number_warnings
                else f"Ditemukan {len(broken_number_warnings)} baris sambungan angka tanpa tanda angka (⠼)."
            ),
        },
    ]

    has_fail = any(c["status"] == "FAIL" for c in checklist)
    has_warn = any(c["status"] == "WARNING" for c in checklist)
    overall_status = "FAIL" if has_fail else ("NEEDS_REVIEW" if has_warn else "PASS")

    report = {
        "auditor_version": "2.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "pef_file": os.path.basename(pef_path),
        "status": overall_status,
        "summary": {
            "total_volumes": total_volumes,
            "total_sections": total_sections,
            "total_braille_pages": total_pages,
            "blank_page_count": len(blank_pages),
            "expected_grid": f"{expected_cols}x{expected_rows}",
            "binding_margin": binding_margin,
            "duplex": duplex,
            "toc_pages": toc_pages,
            "toc_resolved_count": toc_resolved_count,
            "toc_unresolved_count": toc_unresolved_count,
            "section_start_pages": section_start_pages,
            "separator_page_count": len(separator_pages),
            "cursive_page_count": len(cursive_pages),
            "unmapped_symbol_count": total_unmapped_cells,
            "unmapped_symbols_breakdown": unmapped_symbols_breakdown,
        },
        "checklist": checklist,
        "issues": {
            "grid_config_warnings": grid_config_warnings,
            "grid_col_errors": grid_col_errors[:50],
            "grid_row_errors": grid_row_errors[:50],
            "non_braille_errors": non_braille_errors[:50],
            "eight_dot_errors": eight_dot_errors[:50],
            "page_number_warnings": page_number_warnings[:50],
            "duplex_margin_warnings": duplex_margin_warnings[:50],
            "top_of_page_warnings": top_of_page_warnings[:50],
            "blank_pages": blank_pages,
            "broken_number_warnings": broken_number_warnings[:50],
            "unmapped_symbol_warnings": unmapped_symbol_warnings[:50],
        },
        "toc_audit": {
            "resolved": toc_resolved_entries,
            "unresolved": toc_unresolved_entries,
        },
        "critical_pages": sorted(critical_page_numbers),
    }

    return {"report": report, "pages": page_records}

def write_dual_view(
    pages: list[dict[str, Any]],
    output_path: str,
    only_pages: list[int] | None = None,
) -> None:
    """
    Menulis berkas Dual-View (.txt): setiap baris menampilkan nomor baris,
    jumlah sel, baris Unicode Braille asli, dan baris dekode Latin EBI-aware di bawahnya.
    """
    target_set = set(only_pages) if only_pages is not None else None

    with open(output_path, "w", encoding="utf-8") as f:
        for p in pages:
            if target_set is not None and p["page"] not in target_set:
                continue

            f.write("=" * 72 + "\n")
            f.write(
                f"HALAMAN BRAILLE #{p['page']} "
                f"(Vol {p['volume']} | Sec {p['section']} | P.{p['page_in_section']}:{p['side']} | "
                f"Header: '{p['header_latin']}' | Footer: '{p['footer_latin']}' | "
                f"Rows: {p['row_count']} | MaxCols: {p['max_cols']})\n"
            )
            f.write("=" * 72 + "\n")

            for idx, (b_row, latin_row) in enumerate(zip(p["rows"], p["decoded_rows"]), start=1):
                f.write(f"{idx:02d} [{len(b_row):02d}] B: |{b_row}|\n")
                f.write(f"        L: |{latin_row}|\n")
            f.write("\n")

def run_pef_audit_bundle(
    pef_path: str,
    output_dir: str | None = None,
    expected_cols: int = settings.BRAILLE_COLS,
    expected_rows: int = settings.BRAILLE_ROWS,
    binding_margin: int = settings.BRAILLE_BINDING_MARGIN,
    duplex: bool = True,
) -> dict[str, Any]:
    """Entrypoint audit PEF (read-only) untuk menghasilkan qc_report.json dan file Dual-View."""
    out_dir = output_dir or os.path.dirname(os.path.abspath(pef_path))
    os.makedirs(out_dir, exist_ok=True)

    result = audit_pef(
        pef_path,
        expected_cols=expected_cols,
        expected_rows=expected_rows,
        binding_margin=binding_margin,
        duplex=duplex,
    )
    report = result["report"]
    pages = result["pages"]

    report_path = os.path.join(out_dir, "qc_report.json")
    full_dv_path = os.path.join(out_dir, "dual_view_full.txt")
    sample_dv_path = os.path.join(out_dir, "dual_view_sample.txt")

    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)

    write_dual_view(pages, full_dv_path, only_pages=None)
    write_dual_view(pages, sample_dv_path, only_pages=report["critical_pages"])

    return {
        "report_path": report_path,
        "dual_view_full_path": full_dv_path,
        "dual_view_sample_path": sample_dv_path,
        "report": report,
    }

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Auditor Struktural & Generator Dual-View PEF v2")
    parser.add_argument("pef_path", help="Path ke file .pef hasil DAISY Pipeline 2")
    parser.add_argument("-o", "--output-dir", default=None, help="Folder tujuan output laporan QC")
    args = parser.parse_args()

    bundle = run_pef_audit_bundle(args.pef_path, args.output_dir)
    print(json.dumps(bundle["report"], indent=2, ensure_ascii=False))
    print(f"\n[OK] Laporan QC      : {bundle['report_path']}")
    print(f"[OK] Dual-View Sampel: {bundle['dual_view_sample_path']}")
    print(f"[OK] Dual-View Penuh : {bundle['dual_view_full_path']}")