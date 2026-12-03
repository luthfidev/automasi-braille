import logging
import re
import jiwer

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
    'y': '⠽', 'z': '⠵',
}


def normalize_brf_text(raw_text: str) -> str:
    """Konversi BRF ASCII ke Unicode Braille lalu ratakan whitespace dan form-feed."""
    unicode_text = "".join(ASCII_TO_UNICODE.get(ch, ch) for ch in raw_text)
    flat_text = re.sub(r'[\r\n\t\x0c]+', ' ', unicode_text)
    return re.sub(r'[⠀ ]+', ' ', flat_text).strip()


def read_and_normalize_brf(brf_path: str | list[str] | tuple[str, ...]) -> str:
    """Baca satu atau beberapa file BRF berurutan dan normalisasi ke satu baris Unicode Braille."""
    paths = [brf_path] if isinstance(brf_path, str) else list(brf_path)
    chunks: list[str] = []
    for path in paths:
        with open(path, 'r', encoding='utf-8', errors='ignore') as f:
            norm = normalize_brf_text(f.read())
            if norm:
                chunks.append(norm)
    return " ".join(chunks).strip()


def evaluate_brf_pair(
    reference_path: str | list[str] | tuple[str, ...],
    hypothesis_path: str,
) -> dict:
    """Hitung CER dan WER antara satu/beberapa file BRF ground truth dan hasil sistem."""
    ref_clean = read_and_normalize_brf(reference_path)
    hyp_clean = read_and_normalize_brf(hypothesis_path)

    if not ref_clean:
        raise ValueError("File ground truth BRF kosong setelah normalisasi.")

    char_out = jiwer.process_characters(ref_clean, hyp_clean)
    word_out = jiwer.process_words(ref_clean, hyp_clean)

    logger.info(
        f"Evaluasi BRF selesai. CER: {char_out.cer * 100:.2f}% | WER: {word_out.wer * 100:.2f}%"
    )

    return {
        "cer_score_percent": round(char_out.cer * 100, 2),
        "wer_score_percent": round(word_out.wer * 100, 2),
        "char_metrics": {
            "hits": char_out.hits,
            "substitutions": char_out.substitutions,
            "deletions": char_out.deletions,
            "insertions": char_out.insertions,
            "ref_length": len(ref_clean),
            "hyp_length": len(hyp_clean),
        },
        "word_metrics": {
            "hits": word_out.hits,
            "substitutions": word_out.substitutions,
            "deletions": word_out.deletions,
            "insertions": word_out.insertions,
            "ref_words": len(ref_clean.split()),
            "hyp_words": len(hyp_clean.split()),
        },
    }


def calculate_cer(
    reference_path: str | list[str] | tuple[str, ...],
    hypothesis_path: str,
) -> dict:
    """Wrapper kompatibel untuk menghitung CER beserta WER."""
    try:
        res = evaluate_brf_pair(reference_path, hypothesis_path)
        return {
            "cer_score_percent": res["cer_score_percent"],
            "wer_score_percent": res["wer_score_percent"],
            "substitutions": res["char_metrics"]["substitutions"],
            "deletions": res["char_metrics"]["deletions"],
            "insertions": res["char_metrics"]["insertions"],
            "word_substitutions": res["word_metrics"]["substitutions"],
            "word_deletions": res["word_metrics"]["deletions"],
            "word_insertions": res["word_metrics"]["insertions"],
        }
    except Exception as e:
        logger.error(f"Gagal menghitung CER/WER: {e}")
        raise