import xml.etree.ElementTree as ET
import re

class PEFPreviewParser:
    def __init__(self, cols=39, rows=27):
        self.max_cols = cols
        self.max_rows = rows
        
        self.char_map = {
            '⠁': 'a', '⠃': 'b', '⠉': 'c', '⠙': 'd', '⠑': 'e',
            '⠋': 'f', '⠛': 'g', '⠓': 'h', '⠊': 'i', '⠚': 'j',
            '⠅': 'k', '⠇': 'l', '⠍': 'm', '⠝': 'n', '⠕': 'o',
            '⠏': 'p', '⠟': 'q', '⠗': 'r', '⠎': 's', '⠞': 't',
            '⠥': 'u', '⠧': 'v', '⠺': 'w', '⠭': 'x', '⠽': 'y', '⠵': 'z',
            '⠲': '.', '⠂': ',', '⠆': ';', '⠒': ':', '⠖': '!', 
            '⠤': '-', '⠌': '/', '⠜': '>', '⠯': '&', '⠿': '|', '⠄': "'",
            '⠔': '*' # <--- PERBAIKAN: Penambahan Simbol Catatan Kaki (Asterisk)
        }
        self.num_map = {
            '⠁': '1', '⠃': '2', '⠉': '3', '⠙': '4', '⠑': '5',
            '⠋': '6', '⠛': '7', '⠓': '8', '⠊': '9', '⠚': '0'
        }

    def decode_braille(self, braille_str):
        """Mesin penterjemah Braille ke Latin sesuai id-g1.utb (Revisi Look-ahead & Reset Num)"""
        result = []
        i = 0
        is_num = False
        caps_mode = 0
        in_parens = False 
        
        while i < len(braille_str):
            c = braille_str[i]
            
            if c == '⠀':
                is_num = False
                if caps_mode in [1, 2]: caps_mode = 0
                result.append(' ')
                i += 1
                continue
                
            if c == '⠰':
                is_num = False
                i += 1
                continue
                
            if c == '⠼':
                is_num = True
                i += 1
                continue
                
            if c == '⠠':
                caps_count = 1
                while i + caps_count < len(braille_str) and braille_str[i + caps_count] == '⠠':
                    caps_count += 1
                if caps_count == 1: caps_mode = 1
                elif caps_count == 2: caps_mode = 2
                elif caps_count == 3: caps_mode = 3
                i += caps_count
                continue
            
            # Koma Desimal (Titik 4-6)
            if c == '⠨':
                if is_num:
                    result.append(',')
                else:
                    pass # Abaikan indikator cetak miring
                i += 1
                continue
                
            # PERBAIKAN: Koma vs Pemisah Ribuan (Titik 2)
            if c == '⠂':
                if is_num:
                    # Look-ahead: Jika setelahnya angka, berarti titik ribuan
                    if i + 1 < len(braille_str) and braille_str[i+1] in self.num_map:
                        result.append('.')
                    else:
                        result.append(',') # Jika bukan angka, berarti koma di akhir angka
                        is_num = False
                else:
                    result.append(',')
                i += 1
                continue

            if c == '⠶':
                if not in_parens:
                    result.append('(')
                    in_parens = True
                else:
                    result.append(')')
                    in_parens = False
                i += 1
                continue
                
            if c == '⠦':
                if i == 0 or braille_str[i-1] == '⠀':
                    result.append('“')
                else:
                    result.append('?')
                i += 1
                continue
                
            if c == '⠴':
                result.append('”')
                i += 1
                continue

            # PERBAIKAN: Asterisk / Catatan Kaki (Titik 35-35)
            if c == '⠔':
                # Look-ahead: Cek apakah sel berikutnya juga titik 3-5
                if i + 1 < len(braille_str) and braille_str[i+1] == '⠔':
                    result.append('*')
                    i += 2  # Telan/lompati sel kedua karena 2 sel = 1 asterisk
                else:
                    # Fallback aman jika anomali dokumen hanya memiliki 1 sel
                    result.append('*')
                    i += 1
                continue
            
            # PERBAIKAN: Kebocoran Mode Angka ("p5rs5n" menjadi "persen")
            decoded_char = ''
            if is_num:
                if c in self.num_map:
                    decoded_char = self.num_map[c]
                else:
                    # Karakter menabrak huruf/simbol non-angka. Mode angka otomatis DIMATIKAN!
                    is_num = False
                    decoded_char = self.char_map.get(c, c)
            else:
                decoded_char = self.char_map.get(c, c)
                
            if decoded_char.isalpha():
                if caps_mode >= 1:
                    decoded_char = decoded_char.upper()
                    if caps_mode == 1: caps_mode = 0
            
            result.append(decoded_char)
            i += 1
            
        return "".join(result)

    def process_smart_padding(self, braille_full):
        if not braille_full.strip('⠀'):
            return " " * self.max_cols

        leading_spaces = len(braille_full) - len(braille_full.lstrip('⠀'))
        trailing_spaces = len(braille_full) - len(braille_full.rstrip('⠀'))
        
        core_width = self.max_cols - leading_spaces - trailing_spaces
        core_braille = braille_full.strip('⠀')

        if '⠤⠤⠤' in core_braille and core_braille.replace('⠤', '') == '':
            return (' ' * leading_spaces) + ('-' * core_width) + (' ' * trailing_spaces)
            
        if '⠒⠒⠒' in core_braille and core_braille.replace('⠒', '') == '':
            return (' ' * leading_spaces) + ('=' * core_width) + (' ' * trailing_spaces)

        if '⠄⠄' in core_braille:
            parts = re.split(r'⠄{2,}', core_braille)
            left_clean = self.decode_braille(parts[0].strip('⠀'))
            right_clean = self.decode_braille(parts[-1].strip('⠀'))
            
            pad_len = core_width - len(left_clean) - len(right_clean)
            if pad_len < 0: pad_len = 1
            
            middle = '.' * pad_len
            aligned_text = left_clean + middle + right_clean
            aligned_text = aligned_text.ljust(core_width)[:core_width]
            
            return (' ' * leading_spaces) + aligned_text + (' ' * trailing_spaces)

        clean_text = self.decode_braille(core_braille)
        
        if trailing_spaces <= 2 and leading_spaces > 10:
            aligned_text = clean_text.rjust(core_width)
        elif leading_spaces > 4 and trailing_spaces > 4 and abs(leading_spaces - trailing_spaces) <= 5:
            aligned_text = clean_text.center(core_width)
        else:
            aligned_text = clean_text.ljust(core_width)

        aligned_text = aligned_text[:core_width]
        return (' ' * leading_spaces) + aligned_text + (' ' * trailing_spaces)

    def parse_pef(self, pef_path):
        ns = {'pef': 'http://www.daisy.org/ns/2008/pef'}
        try:
            tree = ET.parse(pef_path)
            root = tree.getroot()
        except Exception as e:
            return []

        parsed_pages = []
        pages = root.findall('.//pef:page', namespaces=ns)
        
        for page_index, page in enumerate(pages, start=1):
            page_data = {"page_num": page_index, "lines": []}
            rows = page.findall('./pef:row', namespaces=ns)
            
            for row_index, row in enumerate(rows, start=1):
                braille_text = row.text if row.text else ""
                braille_full = braille_text.ljust(self.max_cols, '⠀')
                latin_text = self.process_smart_padding(braille_full)
                
                page_data["lines"].append({
                    "line_num": row_index,
                    "braille_raw": braille_full,
                    "latin_clean": latin_text
                })
                
            parsed_pages.append(page_data)
            
        return parsed_pages