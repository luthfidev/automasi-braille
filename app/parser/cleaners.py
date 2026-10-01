import re

def apply_braille_capitalization(text):
    pattern = r'(?:\b[A-Z]{2,}[^a-z<>\s]*\s+){2,}\b[A-Z]{2,}[^a-z<>\s]*'
    
    def replacer(match):
        phrase = match.group(0)
        words = phrase.split(' ')
        if len(words) >= 3:
            # Menggunakan karakter ASCII yang dipetakan paksa di Liblouis
            words[0] = "^" + words[0]
            words[-1] = "~" + words[-1]
            return " ".join(words).lower()
        return phrase

    parts = re.split(r'(<[^>]+>)', text)
    for i in range(len(parts)):
        if not parts[i].startswith('<'):
            parts[i] = re.sub(pattern, replacer, parts[i])
            
    return "".join(parts)

def clean_heading_text(html_str):
    if not html_str: return ""
    def make_upper(match): return match.group(1).upper()
    old_str = ""
    while old_str != html_str:
        old_str = html_str
        html_str = re.sub(r'<(?:b|strong|i|em|u)[^>]*>(.*?)</(?:b|strong|i|em|u)>', make_upper, html_str, flags=re.IGNORECASE | re.DOTALL)
        html_str = re.sub(r'<span[^>]*?(?:bold|italic|700|underline)[^>]*>(.*?)</span>', make_upper, html_str, flags=re.IGNORECASE | re.DOTALL)
    
    text = re.sub(r'<[^>]+>', '', html_str)
    
    # Proteksi Apostrof
    text = re.sub(r"(\w)'(\w)", r"\1__APOS__\2", text)
    
    # Stateful Smart Quotes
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
    
    # Pembersihan spasi dasar
    text = text.replace('&nbsp;', ' ')
    text = re.sub(r'\s+', ' ', text)
    
    # TIPOGRAFI RAPAT
    old = ""
    while old != text:
        old = text
        text = re.sub(r'([“‘\(\[\{])\s+', r'\1', text)
        text = re.sub(r'\s+([”’\)\]\}\,\.\;\:\?\!])', r'\1', text)
        
    return text.strip()


def clean_body_text(html_str):
    if not html_str: return ""
    
    # 1. Konversi span gaya ke tag standar
    html_str = re.sub(r'<span[^>]*?(?:bold|700)[^>]*>(.*?)</span>', r'<strong>\1</strong>', html_str, flags=re.IGNORECASE | re.DOTALL)
    html_str = re.sub(r'<span[^>]*?italic[^>]*>(.*?)</span>', r'<em>\1</em>', html_str, flags=re.IGNORECASE | re.DOTALL)
    html_str = re.sub(r'<span[^>]*?underline[^>]*>(.*?)</span>', r'<u>\1</u>', html_str, flags=re.IGNORECASE | re.DOTALL)
    
    # 2. PELINDUNG NONUMSIGN (Mencegah "5a" dibaca "51" di Braille)
    html_str = re.sub(r'(\d)([a-jA-J])', r'\1<span class="nonum"></span>\2', html_str)

    # 3. Hapus tag list dan tag lain yang tidak didukung (Sisakan span pelindung)
    html_str = re.sub(r'</?li[^>]*>', '', html_str, flags=re.IGNORECASE)
    html_str = re.sub(r'</?(?!(?:b|i|strong|em|u|span)\b)[a-zA-Z0-9]+[^>]*>', '', html_str, flags=re.IGNORECASE)
    
    # 4. TAG MERGER
    tags_to_merge = ['b', 'strong', 'i', 'em', 'u']
    for tag in tags_to_merge:
        pattern = rf'</{tag}>\s*<{tag}>'
        html_str = re.sub(pattern, ' ', html_str, flags=re.IGNORECASE)
    
    # 5. STATEFUL SMART QUOTES & APOSTROPHE
    parts = re.split(r'(<[^>]+>)', html_str)
    d_open, s_open = False, False
    for i in range(len(parts)):
        if parts[i].startswith('<'): continue
        t = parts[i]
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
        parts[i] = res.replace("__APOS__", "'")
    html_str = "".join(parts)
    
    # 6. TIPOGRAFI RAPAT
    html_str = html_str.replace('&nbsp;', ' ')
    html_str = re.sub(r'\s+', ' ', html_str) 
    old_str = ""
    while old_str != html_str:
        old_str = html_str
        html_str = re.sub(r'([“‘\(\[\{])\s+', r'\1', html_str)
        html_str = re.sub(r'([“‘\(\[\{])(<[^>]+>)\s+', r'\1\2', html_str)
        html_str = re.sub(r'\s+([”’\)\]\}\,\.\;\:\?\!])', r'\1', html_str)
        html_str = re.sub(r'\s+(</[^>]+>)([”’\)\]\}\,\.\;\:\?\!])', r'\1\2', html_str)
        
    # 7. EKSEKUSI TRANSFORMASI KAPITAL BRAILLE EBI D.14 (Unicode Pass-through)
    html_str = apply_braille_capitalization(html_str)
        
    return html_str.strip()


def get_raw_text(html_str):
    if not html_str: return ""
    if isinstance(html_str, bytes): html_str = html_str.decode('utf-8')
    return re.sub(r'<[^>]+>', '', html_str).replace('&nbsp;', ' ').strip()

def is_continuation(text):
    text = text.strip()
    if not text: return False
    if re.match(r'^([a-zA-Z0-9]{1,3}[\.\)])', text): return False
    if re.match(r'^[\u2022\-\*]', text): return False
    if text[0].isalpha() and text[0].isupper(): return False
    return True