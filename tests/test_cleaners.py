import pytest
from app.parser.cleaners import clean_body_text, is_continuation

def test_tag_merger():
    # Menguji apakah tag yang terpecah oleh Marker berhasil digabung
    html_input = "Ini adalah <strong>teks</strong> <strong>tebal</strong>."
    expected = "Ini adalah <strong>teks tebal</strong>."
    assert clean_body_text(html_input) == expected

def test_smart_quotes_and_apostrophe():
    # Menguji konversi kutip lurus menjadi melengkung, tapi membiarkan apostrof (Jum'at)
    html_input = 'Dia berkata, "Ini hari Jum\'at, mari membaca \'Buku\'!"'
    expected = 'Dia berkata, “Ini hari Jum\'at, mari membaca ‘Buku’!”'
    assert clean_body_text(html_input) == expected

def test_tight_typography():
    # Menguji pembersihan spasi berlebih di sekitar kurung dan tanda baca
    html_input = "Teks ( <strong> kotor </strong> ) , harus bersih !"
    expected = "Teks (<strong>kotor</strong>), harus bersih!"
    assert clean_body_text(html_input) == expected

def test_is_continuation():
    # Menguji logika penyambungan list lintas halaman
    assert is_continuation("melanjutkan kalimat sebelumnya yang terputus.") == True
    assert is_continuation("1. Ini kalimat baru.") == False
    assert is_continuation("A) Kalimat baru.") == False
    assert is_continuation("Kalimat diawali huruf kapital.") == False