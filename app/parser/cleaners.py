import re
import html as html_lib
from app.core.config import settings

BOLD_CURSIVE_SKIP_PREFIXES = (
    'gambar ', 'tabel ', 'sumber:', 'sumber :', 'ilustrasi ', 'grafik ', 'bagan ', 'peta '
)

def sanitize_xml_chars(text: str) -> str:
    """Hapus karakter kontrol ilegal XML 1.0 dan U+FFFD untuk mencegah ExpatError."""
    if not text:
        return ""
    return re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x84\x86-\x9f\ufffd\ufffe\uffff]', '', text)

ROMAN_PAGE_RE = re.compile(
    r'^(?=[ivxlc]+$)(xc|xl|l?x{0,3})(ix|iv|v?i{0,3})$',
    re.IGNORECASE,
)

def is_valid_roman_page(value: str) -> bool:
    return bool(value and ROMAN_PAGE_RE.match(value.strip()))

def _is_valid_arabic_page(value: str) -> bool:
    return value.isdigit() and 1 <= int(value) <= 1500

def extract_page_number(raw_text: str, strict: bool = False) -> str:
    if not raw_text:
        return ""
    text = raw_text.strip()
    if len(text) > 120:
        return ""

    lower_text = text.lower()
    if lower_text.startswith(('gambar ', 'tabel ', 'sumber:', 'sumber :', 'ilustrasi ', 'grafik ')):
        return ""

    standalone = re.match(
        r'^[-–—\s]*(?:hal(?:aman)?\.?\s*)?(\d{1,4}|[ivxlc]+)[-–—\s]*$',
        text,
        re.IGNORECASE,
    )
    if standalone:
        val = standalone.group(1)
        if _is_valid_arabic_page(val) or is_valid_roman_page(val):
            return val

    if strict:
        return ""

    arabic_start = re.match(r'^(\d{1,4})\b', text)
    if arabic_start and _is_valid_arabic_page(arabic_start.group(1)):
        return arabic_start.group(1)

    arabic_end = re.search(r'\b(\d{1,4})$', text)
    if arabic_end and _is_valid_arabic_page(arabic_end.group(1)):
        if not re.search(r'\(\d{4}\)\s*$', text):
            return arabic_end.group(1)

    roman_start = re.match(r'^([ivxlc]+)\b', text, re.IGNORECASE)
    if roman_start and is_valid_roman_page(roman_start.group(1)):
        return roman_start.group(1)

    roman_end = re.search(
        r'(?<!\bkelas\s)(?<!\btema\s)(?<!\bbab\s)(?<!\bbagian\s)(?<!\bjilid\s)\b([ivxlc]+)$',
        text,
        re.IGNORECASE,
    )
    if roman_end and is_valid_roman_page(roman_end.group(1)):
        return roman_end.group(1)

    return ""

MIXED_SLASH_CAPS_PATTERN = re.compile(
    r'\b([A-Z]{2,})(?=/(?:[A-Za-z]*[A-Z][A-Za-z]*[a-z]|[A-Za-z]*[a-z][A-Za-z]*[A-Z])[A-Za-z]*\b)'
)

def fix_mixed_slash_caps(text: str) -> str:
    """Workaround bug begcapsword Liblouis 3.39.0 pada pola KAPITAL/Campuran (mis. SMP/MTs, UU/Perpu)."""
    return MIXED_SLASH_CAPS_PATTERN.sub(
        lambda m: settings.CAP_PASSAGE_END_TOKEN + m.group(1).lower(),
        text,
    )

def apply_braille_capitalization(text):
    pattern = r'(?:\b[A-Z]{2,}[^a-z<>\s]*\s+){2,}\b[A-Z]{2,}[^a-z<>\s]*'
    
    def replacer(match):
        phrase = match.group(0)
        words = phrase.split(' ')
        if len(words) >= 3:
            words[0] = settings.CAP_PASSAGE_START_TOKEN + words[0]
            words[-1] = settings.CAP_PASSAGE_END_TOKEN + words[-1]
            return " ".join(words).lower()
        return phrase

    parts = re.split(r'(<[^>]+>)', text)
    for i in range(len(parts)):
        if not parts[i].startswith('<'):
            parts[i] = re.sub(pattern, replacer, parts[i])
            parts[i] = fix_mixed_slash_caps(parts[i])
            
    return "".join(parts)

def _inject_cursive_tokens(inner_html: str) -> str:
    """
    Menyisipkan token PUA kursif sesuai Kepmendiknas No. 53/U/2000 Bagian C.15:
    - 1 s.d. 3 kata: 1 tanda kursif (\ue001) di depan setiap kata.
    - >= 4 kata: 2 tanda kursif (\ue002) di depan kata pertama, 1 (\ue001) di depan kata terakhir.
    """
    if (
        settings.CURSIVE_SINGLE_TOKEN in inner_html
        or settings.CURSIVE_DOUBLE_TOKEN in inner_html
        or settings.CAP_PASSAGE_START_TOKEN in inner_html
    ):
        return inner_html

    # Jaga tag inline agar atributnya tidak terpecah spasi
    tag_store: list[str] = []

    def _mask_tag(m):
        tag_store.append(m.group(0))
        return f"\ue010{len(tag_store) - 1}\ue011"

    masked = re.sub(r'<[^>]+>', _mask_tag, inner_html)
    chunks = re.split(r'(\s+)', masked)

    word_indices = []
    for idx, ch in enumerate(chunks):
        if not ch or ch.isspace():
            continue
        plain_chunk = re.sub(r'\ue010\d+\ue011', '', ch)
        if re.search(r'\w', plain_chunk):
            word_indices.append(idx)

    if not word_indices:
        return inner_html

    def _prepend_to_word(word_str: str, token: str) -> str:
        # Taruh token setelah tanda buka (kutip/kurung) agar prepunc Liblouis tetap utuh
        return re.sub(r'^([“‘\(\[\{"\']*)(\S)', lambda m: m.group(1) + token + m.group(2), word_str, count=1)

    if len(word_indices) <= 3:
        for wi in word_indices:
            chunks[wi] = _prepend_to_word(chunks[wi], settings.CURSIVE_SINGLE_TOKEN)
    else:
        chunks[word_indices[0]] = _prepend_to_word(chunks[word_indices[0]], settings.CURSIVE_DOUBLE_TOKEN)
        chunks[word_indices[-1]] = _prepend_to_word(chunks[word_indices[-1]], settings.CURSIVE_SINGLE_TOKEN)

    restored = "".join(chunks)
    return re.sub(r'\ue010(\d+)\ue011', lambda m: tag_store[int(m.group(1))], restored)

def apply_braille_cursive(html_str: str) -> str:
    """
    Menerapkan penandaan kursif pada tag penekanan di teks isi:
    - Selalu aktif untuk <em>, <i>, <u>.
    - Aktif untuk <strong>, <b> kecuali caption (Gambar/Tabel/Sumber) atau teks kapital penuh.
    """
    # Proses <em>/<i>/<u> lebih dulu agar nested tag tidak ganda
    def _replace_emph(m):
        tag, inner = m.group(1), m.group(2)
        return f"<{tag}>{_inject_cursive_tokens(inner)}</{tag}>"

    html_str = re.sub(
        r'<(em|i|u)>(.*?)</\1>',
        _replace_emph,
        html_str,
        flags=re.IGNORECASE | re.DOTALL,
    )

    # Proses <strong>/<b> kecuali caption dan teks all-caps
    def _replace_bold(m):
        tag, inner = m.group(1), m.group(2)
        plain = re.sub(r'<[^>]+>', '', inner).strip()
        if not plain:
            return m.group(0)
        if plain.lower().startswith(BOLD_CURSIVE_SKIP_PREFIXES):
            return m.group(0)
        letters = [c for c in plain if c.isalpha()]
        if letters and all(c.isupper() for c in letters):
            return m.group(0)
        return f"<{tag}>{_inject_cursive_tokens(inner)}</{tag}>"

    html_str = re.sub(
        r'<(strong|b)>(.*?)</\1>',
        _replace_bold,
        html_str,
        flags=re.IGNORECASE | re.DOTALL,
    )

    return html_str

def clean_heading_text(html_str):
    if not html_str: return ""
    html_str = sanitize_xml_chars(html_str)
    
    def make_upper(match): return match.group(1).upper()
    old_str = ""
    while old_str != html_str:
        old_str = html_str
        html_str = re.sub(r'<(?:b|strong|i|em|u)[^>]*>(.*?)</(?:b|strong|i|em|u)>', make_upper, html_str, flags=re.IGNORECASE | re.DOTALL)
        html_str = re.sub(r'<span[^>]*?(?:bold|italic|700|underline)[^>]*>(.*?)</span>', make_upper, html_str, flags=re.IGNORECASE | re.DOTALL)
    
    text = re.sub(r'<[^>]+>', '', html_str)
    text = html_lib.unescape(text)
    
    # Proteksi apostrof
    text = re.sub(r"(\w)'(\w)", r"\1__APOS__\2", text)
    
    # Konversi kutip lurus ke smart quotes
    d_open, s_open = False, False
    res = ""
    for char in text:
        if char == '"':
            res += "“" if not d_open else "”"
            d_open = not d_open
        elif char == "'":
            res += "‘" if not s_open else "’"
            s_open = not s_open
        else:
            res += char
    text = res.replace("__APOS__", "'")
    
    text = text.replace('\xa0', ' ')
    text = re.sub(r'\s+', ' ', text)
    
    # Hapus spasi berlebih di sekitar tanda baca
    old = ""
    while old != text:
        old = text
        text = re.sub(r'([“‘\(\[\{])\s+', r'\1', text)
        text = re.sub(r'\s+([”’\)\]\}\,\.\;\:\?\!])', r'\1', text)
        
    text = fix_mixed_slash_caps(text)
    return sanitize_xml_chars(text.strip())

def clean_body_text(html_str):
    if not html_str: return ""
    html_str = sanitize_xml_chars(html_str)
    
    # Normalisasi span styling ke tag HTML standar
    html_str = re.sub(r'<span[^>]*?(?:bold|700)[^>]*>(.*?)</span>', r'<strong>\1</strong>', html_str, flags=re.IGNORECASE | re.DOTALL)
    html_str = re.sub(r'<span[^>]*?italic[^>]*>(.*?)</span>', r'<em>\1</em>', html_str, flags=re.IGNORECASE | re.DOTALL)
    html_str = re.sub(r'<span[^>]*?underline[^>]*>(.*?)</span>', r'<u>\1</u>', html_str, flags=re.IGNORECASE | re.DOTALL)
    
    # Bersihkan span sisa Marker sebelum inject nonum
    html_str = re.sub(r'</?span[^>]*>', '', html_str, flags=re.IGNORECASE)
    
    # Sisipkan nonumsign agar angka+huruf (mis. 5a) tidak terbaca angka
    html_str = re.sub(r'(\d)([a-jA-J])', r'\1<span class="nonum"></span>\2', html_str)

    # Hapus tag yang tidak didukung, sisakan span nonum
    html_str = re.sub(r'</?li[^>]*>', '', html_str, flags=re.IGNORECASE)
    html_str = re.sub(r'</?(?!(?:b|i|strong|em|u|span)\b)[a-zA-Z0-9]+[^>]*>', '', html_str, flags=re.IGNORECASE)
    
    # Gabungkan tag inline yang bersebelahan
    tags_to_merge = ['b', 'strong', 'i', 'em', 'u']
    for tag in tags_to_merge:
        pattern = rf'</{tag}>\s*<{tag}>'
        html_str = re.sub(pattern, ' ', html_str, flags=re.IGNORECASE)
    
    # Smart quotes, apostrof, dan XML escaping
    parts = re.split(r'(<[^>]+>)', html_str)
    d_open, s_open = False, False
    for i in range(len(parts)):
        if parts[i].startswith('<'): continue
        t = html_lib.unescape(parts[i]).replace('\xa0', ' ')
        t = re.sub(r"(\w)'(\w)", r"\1__APOS__\2", t)
        res = ""
        for char in t:
            if char == '"':
                res += "“" if not d_open else "”"
                d_open = not d_open
            elif char == "'":
                res += "‘" if not s_open else "’"
                s_open = not s_open
            else:
                res += char
        t = res.replace("__APOS__", "'")
        t = t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        parts[i] = t
    html_str = "".join(parts)
    
    html_str = html_str.replace('&nbsp;', ' ')
    html_str = re.sub(r'\s+', ' ', html_str) 
    old_str = ""
    while old_str != html_str:
        old_str = html_str
        html_str = re.sub(r'([“‘\(\[\{])\s+', r'\1', html_str)
        html_str = re.sub(r'([“‘\(\[\{])(<[^>]+>)\s+', r'\1\2', html_str)
        html_str = re.sub(r'\s+([”’\)\]\}\,\.\;\:\?\!])', r'\1', html_str)
        html_str = re.sub(r'\s+(</[^>]+>)([”’\)\]\}\,\.\;\:\?\!])', r'\1\2', html_str)
        
    # Terapkan aturan kapitalisasi (EBI C.14) dan kursif (EBI C.15)
    html_str = apply_braille_capitalization(html_str)
    html_str = apply_braille_cursive(html_str)

    return sanitize_xml_chars(html_str.strip())

def get_raw_text(html_str):
    if not html_str: return ""
    if isinstance(html_str, bytes): html_str = html_str.decode('utf-8', errors='ignore')
    text = re.sub(r'<[^>]+>', '', html_str)
    text = html_lib.unescape(text).replace('\xa0', ' ')
    return sanitize_xml_chars(text).strip()

def is_continuation(text):
    text = text.strip()
    if not text: return False
    if re.match(r'^([a-zA-Z0-9]{1,3}[\.\)])', text): return False
    if re.match(r'^[\u2022\-\*\u25a0\u2013\u2014]', text): return False
    if text[0].isalpha() and text[0].isupper(): return False
    return True