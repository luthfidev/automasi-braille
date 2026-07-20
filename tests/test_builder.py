from app.parser.builder import XHTMLBuilder, TableProcessor
import xml.etree.ElementTree as ET

def test_stateful_table_processor():
    builder = XHTMLBuilder()
    parent = ET.Element("div")
    processor = TableProcessor()
    
    table_block_1 = {
        "block_type": "Table",
        "html": "<table><thead><tr><th>No</th><th>Nama</th></tr></thead><tbody><tr><td>1</td><td>A</td></tr></tbody></table>"
    }
    table_block_2 = {
        "block_type": "Table",
        # Halaman 2, AI Marker mengulang headernya
        "html": "<table><thead><tr><th>No</th><th>Nama</th></tr></thead><tbody><tr><td>2</td><td>B</td></tr></tbody></table>"
    }
    
    # Proses tabel 1 (Harus ada Header & Garis)
    processor.process(table_block_1, parent, builder)
    assert builder.last_table_headers == ["No", "Nama"]
    
    # Proses tabel 2 (Header harus diabaikan, langsung ke Data)
    processor.process(table_block_2, parent, builder)
    
    # Pastikan teks "2 kolom: No; Nama" hanya muncul 1 kali di XML
    xml_str = ET.tostring(parent, encoding='unicode')
    assert xml_str.count("2 kolom: No; Nama") == 1
    assert "2: B" in xml_str