from app.qc.structure_evaluator import evaluate_structure, extract_xhtml_elements

def test_extract_xhtml_elements_handles_nested_lists_toc_and_pua(tmp_path):
    xhtml = """<?xml version="1.0" encoding="UTF-8"?>
    <html xmlns="http://www.w3.org/1999/xhtml">
        <body>
            <section class="frontmatter">
                <div role="doc-pagebreak" aria-label="i"/>
                <h1>\ue003JUDUL\ue004</h1>
                <nav role="doc-toc">
                    <h2>DAFTAR ISI</h2>
                    <ul><li><a href="#p_1">Bab 1</a></li></ul>
                </nav>
            </section>
            <section class="mainmatter">
                <div role="doc-pagebreak" aria-label="1"/>
                <p>Paragraf <i>\ue001miring</i>.</p>
                <ul>
                    <li>Item induk<ul><li>Sub item</li></ul></li>
                </ul>
                <table><thead><tr><th>No</th></tr></thead><tbody><tr><td>1</td></tr></tbody></table>
                <p class="gambar">(Gambar/Ilustrasi)</p>
                <div class="print-page-end" data-page="1"></div>
                <hr class="final-border"/>
            </section>
        </body>
    </html>"""
    p = tmp_path / "sample.xhtml"
    p.write_text(xhtml, encoding="utf-8")

    elems = extract_xhtml_elements(str(p))
    assert elems == [
        {"label": "pagebreak", "text": "i"},
        {"label": "heading", "text": "JUDUL"},
        {"label": "heading", "text": "DAFTAR ISI"},
        {"label": "toc_entry", "text": "Bab 1"},
        {"label": "pagebreak", "text": "1"},
        {"label": "paragraph", "text": "Paragraf miring."},
        {"label": "list_item", "text": "Item induk"},
        {"label": "list_item", "text": "Sub item"},
        {"label": "table", "text": "No 1"},
        {"label": "figure", "text": "(Gambar/Ilustrasi)"},
    ]

def test_evaluate_structure_f1_and_confusion_matrix():
    gt = [
        {"label": "heading", "text": "BAB I PENDAHULUAN"},
        {"label": "paragraph", "text": "Ini paragraf utama yang cukup panjang."},
        {"label": "list_item", "text": "Butir pertama"},
        {"label": "pagebreak", "text": "1"},
    ]
    pred = [
        {"label": "paragraph", "text": "BAB I PENDAHULUAN"},
        {"label": "paragraph", "text": "Ini paragraf utama yang cukup panjang."},
        {"label": "pagebreak", "text": "1"},
        {"label": "paragraph", "text": "Footer liar yang bocor"},
    ]

    res = evaluate_structure(gt, pred)
    cm = res["confusion_matrix"]

    assert cm["heading"]["paragraph"] == 1
    assert cm["paragraph"]["paragraph"] == 1
    assert cm["list_item"]["NONE"] == 1
    assert cm["NONE"]["paragraph"] == 1
    assert cm["pagebreak"]["pagebreak"] == 1

    assert res["per_class"]["heading"]["f1"] == 0.0
    assert res["per_class"]["pagebreak"]["f1"] == 1.0
    assert res["per_class"]["paragraph"]["tp"] == 1
    assert res["per_class"]["paragraph"]["fp"] == 2
    assert res["summary"]["missed_count"] == 1
    assert res["summary"]["extra_count"] == 1