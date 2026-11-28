import jiwer
import logging
import re

logger = logging.getLogger(__name__)

# Pemetaan BRF ASCII (NABCC) ke Unicode Braille
ASCII_TO_UNICODE = {
    ' ': '⠀', '!': '⠮', '"': '⠐', '#': '⠼', '$': '⠫', '%': '⠩', '&': '⠯', "'": '⠄',
    '(': '⠷', ')': '⠾', '*': '⠡', '+': '⠬', ',': '⠠', '-': '⠤', '.': '⠨', '/': '⠌',
    '0': '⠴', '1': '⠂', '2': '⠆', '3': '⠒', '4': '⠲', '5': '⠢', '6': '⠖', '7': '⠶',
    '8': '⠦', '9': '⠔', ':': '⠱', ';': '⠰', '<': '⠣', '=': '⠿', '>': '⠜', '?': '⠹',
    '@': '⠈', 'A': '⠁', 'B': '⠃', 'C': '⠉', 'D': '⠙', 'E': '⠑', 'F': '⠋', 'G': '⠛',
    'H': '⠓', 'I': '⠊', 'J': '⠚', 'K': '⠅', 'L': '⠇', 'M': '⠍', 'N': '⠝', 'O': '⠕',
    'P': '⠏', 'Q': '⠟', 'R': '⠗', 'S': '⠎', 'T': '⠞', 'U': '⠥', 'V': '⠧', 'W': '⠺',
    'X': '⠭', 'Y': '⠽', 'Z': '⠵', '[': '⠪', '\\': '⠳', ']': '⠻', '^': '⠘', '_': '⠸',
    'a': '⠁', 'b': '⠃', 'c': '⠉', 'd': '⠙', 'e': '⠑', 'f': '⠋', 'g': '⠛', 'h': '⠓',
    'i': '⠊', 'j': '⠚', 'k': '⠅', 'l': '⠇', 'm': '⠍', 'n': '⠝', 'o': '⠕', 'p': '⠏',
    'q': '⠟', 'r': '⠗', 's': '⠎', 't': '⠞', 'u': '⠥', 'v': '⠧', 'w': '⠺', 'x': '⠭',
    'y': '⠽', 'z': '⠵'
}

def read_and_normalize_brf(brf_path: str) -> str:
    """Membaca file BRF dari path, mengubah ASCII ke Unicode, dan melakukan flattening."""
    with open(brf_path, 'r', encoding='utf-8', errors='ignore') as f:
        ascii_text = f.read()
        
    unicode_chars = [ASCII_TO_UNICODE.get(char, char) for char in ascii_text]
    unicode_text = "".join(unicode_chars)
    
    # Ratakan whitespace agar perhitungan CER fokus pada teks
    flat_text = re.sub(r'[\r\n]+', ' ', unicode_text)
    return re.sub(r'[⠀ ]+', ' ', flat_text).strip()

def calculate_cer(reference_path: str, hypothesis_path: str) -> dict:
    """
    Menghitung Character Error Rate (CER).
    - reference_path: Lokasi file .brf Ground Truth
    - hypothesis_path: Lokasi file .brf hasil sistem
    """
    try:
        ref_clean = read_and_normalize_brf(reference_path)
        hyp_clean = read_and_normalize_brf(hypothesis_path)
        
        out = jiwer.process_characters(ref_clean, hyp_clean)
        logger.info(f"Kalkulasi CER selesai. Skor: {out.cer * 100:.2f}%")
        
        return {
            "cer_score_percent": round(out.cer * 100, 2),
            "substitutions": out.substitutions,
            "deletions": out.deletions,
            "insertions": out.insertions
        }
    except Exception as e:
        logger.error(f"Gagal menghitung CER: {e}")
        raise