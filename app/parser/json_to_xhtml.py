import json
import re
import xml.etree.ElementTree as ET
from xml.dom import minidom
from .builder import XHTMLBuilder
from .cleaners import get_raw_text

def convert_json_to_xhtml(json_path, output_path):
    print(f"Membaca file JSON: {json_path}...")
    with open(json_path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    ET.register_namespace('epub', 'http://www.idpf.org/2007/ops')
    html = ET.Element("html", {"xmlns": "http://www.w3.org/1999/xhtml", "xml:lang": "en", "lang": "en"})
    head = ET.SubElement(html, "head")
    title = ET.SubElement(head, "title")
    title.text = "Dokumen Skripsi Braille"
    style = ET.SubElement(head, "style", {"type": "text/css", "media": "embossed"})
    style.text = "" 
    body = ET.SubElement(html, "body")
    
    builder = XHTMLBuilder()
    current_section = "frontmatter"
    current_section_node = ET.SubElement(body, "section", {"class": current_section})

    pages = data.get('children') or []
    for page in pages:
        if page.get('block_type') == 'Page':
            page_num = ""
            force_mainmatter = False
            
            # SCANNER TAHAP 1: Cari Nomor Halaman & Trigger Konten
            for block in page.get('children') or []:
                if not block: continue
                
                b_type = block.get('block_type')
                raw_text = get_raw_text(block.get('html', '')).strip()
                
                # Cek Nomor Halaman
                if b_type in ['PageFooter', 'PageHeader']:
                    match = re.search(r'\b(\d+|[ivxlcdm]+)\s*$', raw_text, re.IGNORECASE) or \
                            re.search(r'^([ivxlcdm]+|\d+)\b', raw_text, re.IGNORECASE)
                    if match:
                        page_num = match.group(1) or match.group(2)
                
                # CONTENT-BASED TRIGGER: Tangkap indikasi awal Bab/Tema
                if b_type in ['SectionHeader', 'Text']:
                    if re.match(r'^(BAB|TEMA|BAGIAN)\s+[IVXLCDM\d]+', raw_text, re.IGNORECASE):
                        force_mainmatter = True

            # LOGIKA TRANSISI SECTION
            is_roman = False
            if page_num:
                pn_lower = page_num.lower()
                is_roman = pn_lower.isalpha() and all(c in 'ivxlcdm' for c in pn_lower)
            
            # Jika terdeteksi kata "BAB" atau "TEMA", PAKSA masuk mainmatter meski nomor hilang
            new_section = "mainmatter" if force_mainmatter else ("frontmatter" if is_roman else "mainmatter")
            
            if new_section != current_section:
                current_section = new_section
                if len(current_section_node) == 0:
                    current_section_node.set("class", current_section)
                else:
                    current_section_node = ET.SubElement(body, "section", {"class": current_section})

            # SCANNER TAHAP 2: Injeksi Blok ke Builder
            page_div = ET.SubElement(current_section_node, "div", {"class": "page"})
            if page_num:
                page_div.set("data-page", page_num)
                page_div.set("{http://www.idpf.org/2007/ops}type", "pagebreak")
                page_div.set("title", page_num)
                page_div.set("id", f"p_{page_num}")

            for block in page.get('children') or []:
                if block:
                    builder.process_block(block, page_div)

    # Render XML
    xml_str = ET.tostring(html, encoding='utf-8', method='xml')
    parsed = minidom.parseString(xml_str)
    pretty_xml = parsed.toprettyxml(indent="  ")

    with open(output_path, 'w', encoding='utf-8') as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE html>\n')
        f.write('\n'.join(pretty_xml.split('\n')[1:]))