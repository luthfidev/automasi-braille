from app.qc.pef_auditor import EBIBrailleDecoder, audit_pef

def test_ebi_decoder_capital_passage_multiline_and_numbers():
    dec = EBIBrailleDecoder()
    assert dec.decode_line("⠠⠠⠠⠅⠑⠍⠑⠝⠞⠑⠗⠊⠁⠝⠀⠏⠑⠝⠙⠊⠙⠊⠅⠁⠝⠂") == "KEMENTERIAN PENDIDIKAN,"
    assert dec.decode_line("⠗⠑⠏⠥⠃⠇⠊⠅⠀⠠⠠⠊⠝⠙⠕⠝⠑⠎⠊⠁⠂⠀⠼⠃⠚⠃⠉⠂⠀⠠⠊⠇⠍⠥") == "REPUBLIK INDONESIA, 2023, Ilmu"
    assert dec.decode_line("⠠⠛⠁⠍⠃⠁⠗⠀⠼⠁⠂⠁⠀⠼⠁⠚⠨⠑") == "Gambar 1.1 10,5"

def test_ebi_decoder_cursive_toggle():
    dec = EBIBrailleDecoder()
    assert dec.decode_line("⠨⠨⠠⠁⠙⠁⠅⠁⠓⠀⠏⠕⠞⠑⠝⠎⠊⠀⠨⠎⠑⠅⠊⠞⠁⠗⠍⠥⠦", show_cursive=True) == "__Adakah potensi _sekitarmu?"
    assert dec.decode_line("⠨⠨⠠⠁⠙⠁⠅⠁⠓⠀⠏⠕⠞⠑⠝⠎⠊⠀⠨⠎⠑⠅⠊⠞⠁⠗⠍⠥⠦", show_cursive=False) == "Adakah potensi sekitarmu?"

def test_audit_pef_detects_eight_dot_and_broken_isbn(tmp_path):
    pef_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <pef xmlns="http://www.daisy.org/ns/2008/pef" version="2008-1">
      <head><meta/></head>
      <body>
        <volume cols="39" rows="27" rowgap="0" duplex="true">
          <section>
            <page>
              <row>⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠼⠁</row>
              <row>⠀⠀⠀⠀⠠⠠⠊⠎⠃⠝⠀⠼⠊⠛⠓⠤</row>
              <row>⠀⠀⠀⠀⠋⠃⠉⠤⠁⠁⠓⠤⠙⠉⠋⠤⠓</row>
              <row>⠀⠀⠀⠀⠼⠁⠁⠄⡳⠭⠚⠚⠃⠚⠄</row>
              <row>⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠼⠁</row>
            </page>
          </section>
        </volume>
      </body>
    </pef>"""
    pef_file = tmp_path / "sample.pef"
    pef_file.write_text(pef_xml, encoding="utf-8")

    report = audit_pef(str(pef_file))["report"]
    checklist = {c["id"]: c["status"] for c in report["checklist"]}

    assert report["status"] == "FAIL"
    assert checklist["six_dot_braille"] == "FAIL"
    assert checklist["broken_hyphen_numbers"] == "WARNING"
    assert len(report["issues"]["eight_dot_errors"]) == 1
    assert len(report["issues"]["broken_number_warnings"]) == 1