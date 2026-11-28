import xml.etree.ElementTree as ET
from app.parser.builder import XHTMLBuilder, TableProcessor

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