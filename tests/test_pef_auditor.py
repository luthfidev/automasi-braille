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

def test_audit_pef_simplex_custom_grid(tmp_path):
    pef_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <pef xmlns="http://www.daisy.org/ns/2008/pef" version="2008-1">
        <head><meta/></head>
        <body>
            <volume cols="32" rows="25" rowgap="0" duplex="false">
                <section>
                    <page>
                        <row>⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠼⠁</row>
                        <row>⠀⠀⠓⠁⠇⠕⠀⠙⠥⠝⠊⠁</row>
                        <row>⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠼⠁</row>
                    </page>
                    <page>
                        <row>⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠼⠃</row>
                        <row>⠀⠀⠓⠁⠇⠁⠍⠁⠝⠀⠙⠥⠁</row>
                        <row>⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠼⠃</row>
                    </page>
                </section>
            </volume>
        </body>
    </pef>"""
    pef_file = tmp_path / "simplex.pef"
    pef_file.write_text(pef_xml, encoding="utf-8")

    result = audit_pef(str(pef_file), expected_cols=32, expected_rows=25, binding_margin=2, duplex=False)
    report = result["report"]
    assert report["status"] == "PASS"
    assert report["summary"]["expected_grid"] == "32x25"
    assert report["summary"]["duplex"] is False
    assert report["issues"]["duplex_margin_warnings"] == []

def test_audit_pef_flags_unmapped_full_six_dot_cells(tmp_path):
    pef = tmp_path / "unmapped.pef"
    xhtml = tmp_path / "unmapped.xhtml"
    xhtml.write_text(
        '<html xmlns="http://www.w3.org/1999/xhtml"><body><p>id_user [ə]</p></body></html>',
        encoding="utf-8",
    )
    row_hdr = "⠀" * 37 + "⠼⠁"
    row_body = "⠀⠀⠀⠀⠊⠙⠿⠥⠎⠑⠗⠀⠿⠿⠿"
    row_ftr = "⠀" * 37 + "⠼⠁"
    pef.write_text(
        f"""<?xml version="1.0" encoding="UTF-8"?>
        <pef xmlns="http://www.daisy.org/ns/2008/pef" version="2008-1">
            <body><volume cols="39" rows="27" rowgap="0" duplex="true"><section><page>
                <row>{row_hdr}</row>
                <row>{row_body}</row>
                <row>{row_ftr}</row>
            </page></section></volume></body>
        </pef>""",
        encoding="utf-8",
    )

    res = audit_pef(str(pef), xhtml_path=str(xhtml))["report"]
    assert res["status"] == "NEEDS_REVIEW"
    assert res["summary"]["unmapped_symbol_count"] == 4
    assert res["summary"]["unmapped_symbols_breakdown"] == {"[": 1, "]": 1, "_": 1, "ə": 1}
    unmapped_item = next(c for c in res["checklist"] if c["id"] == "unmapped_symbols")
    assert unmapped_item["status"] == "WARNING"