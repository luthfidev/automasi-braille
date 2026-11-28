import pytest
from app.core.config import settings
from app.parser.cleaners import clean_body_text, is_continuation, extract_page_number

C1 = settings.CURSIVE_SINGLE_TOKEN
C2 = settings.CURSIVE_DOUBLE_TOKEN

cap_start = settings.CAP_PASSAGE_START_TOKEN
cap_end = settings.CAP_PASSAGE_END_TOKEN

def test_tag_merger():
    # Tag terpecah + kursif 1-3 kata (EBI C.15.b)
    html_input = "Ini adalah <strong>teks</strong> <strong>tebal</strong>."
    expected = f"Ini adalah <strong>{C1}teks {C1}tebal</strong>."
    assert clean_body_text(html_input) == expected

def test_smart_quotes_and_apostrophe():
    # Smart quotes tanpa mengubah apostrof
    html_input = 'Dia berkata, "Ini hari Jum\'at, mari membaca \'Buku\'!"'
    expected = 'Dia berkata, “Ini hari Jum\'at, mari membaca ‘Buku’!”'
    assert clean_body_text(html_input) == expected

def test_tight_typography():
    html_input = "Teks ( <strong> kotor </strong> ) , harus bersih !"
    expected = f"Teks (<strong>{C1}kotor</strong>), harus bersih!"
    assert clean_body_text(html_input) == expected

def test_cursive_short_and_long_phrases():
    # EBI C.15.b (1-3 kata)
    assert clean_body_text("Model <i>Project Based Learning</i>.") == (
        f"Model <i>{C1}Project {C1}Based {C1}Learning</i>."
    )
    # EBI C.15.c (>= 4 kata)
    assert clean_body_text("<em>Meski mata lahir gelap</em>.") == (
        f"<em>{C2}Meski mata lahir {C1}gelap</em>."
    )

def test_cursive_bold_skips_caption_and_allcaps():
    # Caption (Gambar/Tabel/Sumber) dan teks kapital penuh tidak diberi kursif
    assert clean_body_text("<b>Gambar 1.1 Peta Indonesia</b>") == "<b>Gambar 1.1 Peta Indonesia</b>"
    assert clean_body_text("<b>INDONESIA MERDEKA</b>") == "<b>INDONESIA MERDEKA</b>"


def test_capital_passage_three_or_more_words():
    # EBI C.14.d: kalimat kapital >= 3 kata
    assert clean_body_text("PROGRAM PENDIDIKAN INKLUSIF") == f"{cap_start}program pendidikan {cap_end}inklusif"

def test_is_continuation():
    assert is_continuation("melanjutkan kalimat sebelumnya yang terputus.") == True
    assert is_continuation("1. Ini kalimat baru.") == False
    assert is_continuation("A) Kalimat baru.") == False
    assert is_continuation("Kalimat diawali huruf kapital.") == False

def test_mixed_slash_caps_and_bold():
    assert clean_body_text("untuk SMP/MTs Kelas VII") == f"untuk {cap_end}smp/MTs Kelas VII"
    assert clean_body_text("untuk SMP/SMA") == "untuk SMP/SMA"
    assert clean_body_text("<b>SMP/MTs Kelas VII</b>") == f"<b>{C1}{cap_end}smp/MTs {C1}Kelas {C1}VII</b>"

def test_extract_page_number_hardening():
    assert extract_page_number("vii") == "vii"
    assert extract_page_number("Di sekolah dasar") == ""
    assert extract_page_number("Jakarta, Desember 2023") == ""
    assert extract_page_number("6 ILMU PENGETAHUAN SOSIAL") == "6"
    assert extract_page_number("1. Pendahuluan", strict=True) == ""
    assert extract_page_number("- 12 -", strict=True) == "12"