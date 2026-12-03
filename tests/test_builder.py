import xml.etree.ElementTree as ET
from app.core.config import settings
from app.parser.builder import XHTMLBuilder, TableProcessor, ListProcessor, TOCProcessor
from app.parser.json_to_xhtml import reorder_page_blocks

def test_semantic_table_processor():
    builder = XHTMLBuilder()
    parent = ET.Element("div")
    processor = TableProcessor()

    table_block = {
        "block_type": "Table",
        "html": "<table><thead><tr><th>No</th><th>Nama</th></tr></thead><tbody><tr><td>1</td><td>A</td></tr></tbody></table>"
    }

    processor.process(table_block, parent, builder)
    table_el = parent.find("table")
    assert table_el is not None
    assert [th.text for th in table_el.findall("./thead/tr/th")] == ["No", "Nama"]
    assert [td.text for td in table_el.findall("./tbody/tr/td")] == ["1", "A"]

def test_list_and_table_apply_ebi_cleaners():
    builder = XHTMLBuilder()
    parent = ET.Element("div")

    list_block = {
        "block_type": "ListGroup",
        "children": [
            {"block_type": "ListItem", "html": "<li>Kelas 5a di <i>SMP/MTs</i></li>"}
        ],
    }
    ListProcessor().process(list_block, parent, builder)
    li_xml = ET.tostring(parent.find(".//li"), encoding="unicode")
    assert '<span class="nonum"' in li_xml
    assert settings.CURSIVE_SINGLE_TOKEN in li_xml
    assert f"{settings.CAP_PASSAGE_END_TOKEN}smp/MTs" in li_xml

    table_block = {
            "block_type": "Table",
            "html": "<table><thead><tr><th>Kode</th><th>Ket</th></tr></thead><tbody><tr><td>5a SMP/MTs</td><td>Aktif</td></tr></tbody></table>",
        }
    TableProcessor().process(table_block, parent, builder)
    td_xml = ET.tostring(parent.find(".//td"), encoding="unicode")
    assert '<span class="nonum"' in td_xml
    assert f"{settings.CAP_PASSAGE_END_TOKEN}smp/MTs" in td_xml

def test_toc_plain_entry_and_invalid_roman():
    builder = XHTMLBuilder()
    parent = ET.Element("div")
    toc = TOCProcessor()

    header_block = {"block_type": "SectionHeader", "html": "<h2>DAFTAR ISI</h2>"}
    plain_block = {"block_type": "Text", "html": "<p>Bab 1 Pendahuluan 1</p>"}
    roman_block = {"block_type": "Text", "html": "<p>Kata Pengantar ... vii</p>"}
    invalid_roman = {"block_type": "TOCItem", "html": "<p>Belajar ... di</p>"}

    assert toc.can_process(header_block, builder)
    toc.process(header_block, parent, builder)
    assert toc.can_process(plain_block, builder)
    toc.process(plain_block, parent, builder)
    assert toc.can_process(roman_block, builder)
    toc.process(roman_block, parent, builder)
    toc.process(invalid_roman, parent, builder)

    links = parent.findall(".//a")
    assert [(a.get("href"), a.get("class"), a.text) for a in links] == [
        ("#p_1", None, "Bab 1 Pendahuluan"),
        ("#p_vii", "toc-roman", "Kata Pengantar"),
    ]

def test_reorder_preserves_marker_order_without_media():
    blocks = [
        {"block_type": "Text", "html": "<p>Kolom 1 bawah</p>", "bbox": [10, 500, 200, 550]},
        {"block_type": "Text", "html": "<p>Kolom 2 atas</p>", "bbox": [300, 50, 500, 100]},
    ]
    result = reorder_page_blocks(blocks)
    assert [b["html"] for b in result] == ["<p>Kolom 1 bawah</p>", "<p>Kolom 2 atas</p>"]

def test_toc_processor_ignores_isbn_and_figure_list_and_parses_table():
    builder = XHTMLBuilder()
    section = ET.Element("section")

    toc_header = {"block_type": "SectionHeader", "html": "<h2>Daftar Isi</h2>"}
    toc_table = {
        "block_type": "TableOfContents",
        "html": (
            "<table>"
            "<tr><th>Kata Pengantar</th><th>iii</th></tr>"
            "<tr><td>A. Keberagaman Sosial dan</td><td>65</td></tr>"
            "<tr><td>Budaya</td><td></td></tr>"
            "<tr><td>B. Gotong Royong</td><td>73</td></tr>"
            "</table>"
        ),
    }
    fig_list = {
        "block_type": "TableOfContents",
        "html": "<p>Gambar 3.2 Kehidupan masyarakat pada zaman Kerajaan Majapahit ... 68</p>",
    }
    isbn_block = {
        "block_type": "Text",
        "html": "<p>ISBN: 978-623-194-650-8 (jil.4 PDF)</p>",
    }

    for blk in (toc_header, toc_table, fig_list, isbn_block):
        builder.process_block(blk, section)

    navs = section.findall("nav")
    assert len(navs) == 1
    links = navs[0].findall(".//a")
    assert [(a.get("href"), "".join(a.itertext())) for a in links] == [
        ("#p_iii", "Kata Pengantar"),
        ("#p_65", "A. Keberagaman Sosial dan Budaya"),
        ("#p_73", "B. Gotong Royong"),
    ]

def test_table_processor_unwraps_single_col_and_marks_non_empty_th():
    builder = XHTMLBuilder()
    section = ET.Element("section")

    one_col = {"block_type": "Table", "html": "<table><thead><tr><th>Judul Salah Tabel</th></tr></thead></table>"}
    multi_col = {
        "block_type": "Table",
        "html": "<table><thead><tr><th></th><th>Huruf</th></tr></thead><tbody><tr><td>A</td><td>a</td></tr></tbody></table>",
    }

    builder.process_block(one_col, section)
    builder.process_block(multi_col, section)

    assert len(section.findall("p")) == 1
    assert len(section.findall("table")) == 1
    ths = section.findall(".//th")
    assert ths[0].get("class") is None
    assert ths[1].get("class") == "has-label"