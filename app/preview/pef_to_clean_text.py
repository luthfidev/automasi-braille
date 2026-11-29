import re
import xml.etree.ElementTree as ET
from app.core.config import settings
from app.qc.pef_auditor import EBIBrailleDecoder, PEF_NS

class PEFPreviewParser:
    def __init__(self, cols: int = settings.BRAILLE_COLS, rows: int = settings.BRAILLE_ROWS):
        self.max_cols = cols
        self.max_rows = rows
        self.decoder = EBIBrailleDecoder()

    def decode_braille(self, braille_str: str, preserve_state: bool = False) -> str:
        """Back-translation menggunakan EBIBrailleDecoder tanpa penanda kursif mentah."""
        return self.decoder.decode_line(
            braille_str,
            preserve_state=preserve_state,
            show_cursive=False,
        )

    def process_smart_padding(self, braille_full: str, preserve_state: bool = True) -> str:
        if not braille_full.strip("⠀"):
            if preserve_state:
                self.decoder.reset_passage_state()
            return " " * self.max_cols

        leading_spaces = len(braille_full) - len(braille_full.lstrip("⠀"))
        trailing_spaces = len(braille_full) - len(braille_full.rstrip("⠀"))

        core_width = self.max_cols - leading_spaces - trailing_spaces
        core_braille = braille_full.strip("⠀")

        if "⠤⠤⠤" in core_braille and core_braille.replace("⠤", "") == "":
            return (" " * leading_spaces) + ("-" * core_width) + (" " * trailing_spaces)

        if "⠒⠒⠒" in core_braille and core_braille.replace("⠒", "") == "":
            return (" " * leading_spaces) + ("=" * core_width) + (" " * trailing_spaces)

        if "⠄⠄" in core_braille:
            parts = re.split(r"⠄{2,}", core_braille)
            left_clean = self.decode_braille(parts[0].strip("⠀"), preserve_state=False)
            right_clean = self.decode_braille(parts[-1].strip("⠀"), preserve_state=False)

            pad_len = core_width - len(left_clean) - len(right_clean)
            if pad_len < 0:
                pad_len = 1

            aligned_text = (left_clean + ("." * pad_len) + right_clean).ljust(core_width)[:core_width]
            return (" " * leading_spaces) + aligned_text + (" " * trailing_spaces)

        clean_text = self.decode_braille(core_braille, preserve_state=preserve_state)

        if trailing_spaces <= 2 and leading_spaces > 10:
            aligned_text = clean_text.rjust(core_width)
        elif leading_spaces > 4 and trailing_spaces > 4 and abs(leading_spaces - trailing_spaces) <= 5:
            aligned_text = clean_text.center(core_width)
        else:
            aligned_text = clean_text.ljust(core_width)

        aligned_text = aligned_text[:core_width]
        return (" " * leading_spaces) + aligned_text + (" " * trailing_spaces)

    def parse_pef(self, pef_path: str):
        try:
            tree = ET.parse(pef_path)
            root = tree.getroot()
            
            vol = root.find(".//pef:volume", namespaces=PEF_NS)
            if vol is not None:
                if vol.get("cols") and vol.get("cols").isdigit():
                    self.max_cols = int(vol.get("cols"))
                if vol.get("rows") and vol.get("rows").isdigit():
                    self.max_rows = int(vol.get("rows"))
        except Exception:
            return []

        parsed_pages = []
        pages = root.findall(".//pef:page", namespaces=PEF_NS)

        for page_index, page in enumerate(pages, start=1):
            self.decoder.reset_passage_state()
            page_data = {"page_num": page_index, "lines": []}
            rows = page.findall("./pef:row", namespaces=PEF_NS)
            total_rows = len(rows)

            for row_index, row in enumerate(rows, start=1):
                braille_text = row.text if row.text else ""
                braille_full = braille_text.ljust(self.max_cols, "⠀")
                is_body = 1 < row_index < total_rows
                latin_text = self.process_smart_padding(braille_full, preserve_state=is_body)

                page_data["lines"].append({
                    "line_num": row_index,
                    "braille_raw": braille_full,
                    "latin_clean": latin_text,
                })

            parsed_pages.append(page_data)

        return parsed_pages