import json
import re
import xml.etree.ElementTree as ET
from xml.dom import minidom
from .builder import XHTMLBuilder
from .cleaners import get_raw_text

def reorder_page_blocks(blocks):
    """
    Algoritma 'Cluster Y-Sorting': 
    Mengelompokkan Media (Gambar/Tabel) dengan Keterangan & Sumbernya menjadi satu Klaster,
    lalu mengurutkan SELURUH halaman murni berdasarkan titik Y paling atas agar layout sempurna.
    """
    media_blocks = []
    captions = []
    normal_blocks = []

    for b in blocks:
        if not b: continue
        b_type = b.get('block_type')
        raw_text = get_raw_text(b.get('html', '')).strip().lower()

        is_caption = (b_type == 'Caption') or (b_type == 'Text' and raw_text.startswith(
            ('gambar ', 'tabel ', 'sumber:', 'sumber :', 'ilustrasi ', 'grafik ')
        ))

        if is_caption:
            captions.append(b)
        elif b_type in ['Picture', 'Figure', 'PictureGroup', 'Table', 'TableGroup']:
            media_blocks.append(b)
        else:
            normal_blocks.append(b)

    if not media_blocks:
        normal_blocks.extend(captions)
        captions = []

    def get_y(block):
        return block.get('bbox')[1] if block.get('bbox') and len(block.get('bbox')) >= 2 else 0

    cluster_map = {id(m): [m] for m in media_blocks}
    for cap in captions:
        cap_y = get_y(cap)
        closest_media = min(media_blocks, key=lambda m: abs(get_y(m) - cap_y))
        cluster_map[id(closest_media)].append(cap)

    page_entities = []

    for b in normal_blocks:
        page_entities.append({'y': get_y(b), 'blocks': [b]})

    for m in media_blocks:
        cluster_blocks = cluster_map[id(m)]
        sorted_cluster = sorted(cluster_blocks, key=get_y)
        cluster_y = get_y(sorted_cluster[0])
        page_entities.append({'y': cluster_y, 'blocks': sorted_cluster})

    page_entities = sorted(page_entities, key=lambda e: e['y'])

    final_blocks = []
    for entity in page_entities:
        final_blocks.extend(entity['blocks'])

    return final_blocks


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
            
            raw_blocks = page.get('children') or []
            
            # SCANNER TAHAP 1: Cari Nomor Halaman & Trigger Konten
            for block in raw_blocks:
                if not block: continue
                b_type = block.get('block_type')
                raw_text = get_raw_text(block.get('html', '')).strip()
                
                if b_type in ['PageFooter', 'PageHeader']:
                    match = re.search(r'\b(\d+|[ivxlcdm]+)\s*$', raw_text, re.IGNORECASE) or \
                            re.search(r'^([ivxlcdm]+|\d+)\b', raw_text, re.IGNORECASE)
                    if match:
                        page_num = match.group(1) or match.group(2)
                
                if b_type in ['SectionHeader', 'Text']:
                    if re.match(r'^(BAB|TEMA|BAGIAN)\s+[IVXLCDM\d]+', raw_text, re.IGNORECASE):
                        force_mainmatter = True

            # LOGIKA TRANSISI SECTION
            is_roman = False
            if page_num:
                pn_lower = page_num.lower()
                is_roman = pn_lower.isalpha() and all(c in 'ivxlcdm' for c in pn_lower)
            
            new_section = "mainmatter" if force_mainmatter else ("frontmatter" if is_roman else "mainmatter")
            if new_section != current_section:
                current_section = new_section
                builder.is_in_toc_mode = False # FORCE RESET TOC MODE AGAR TIDAK BOCOR
                if len(current_section_node) == 0:
                    current_section_node.set("class", current_section)
                else:
                    current_section_node = ET.SubElement(body, "section", {"class": current_section})

            # 1. JANGKAR ID UNTUK DAFTAR ISI (DI AWAL HALAMAN)
            if page_num:
                page_anchor = ET.SubElement(current_section_node, "div")
                page_anchor.set("id", f"p_{page_num}")

            # 2. RENDER KONTEN (Tanpa duplikat)
            smart_blocks = reorder_page_blocks(raw_blocks)
            for block in smart_blocks:
                builder.process_block(block, current_section_node)

            # 3. SPAN PAGEBREAK ASLI (DI AKHIR HALAMAN)
            # Ini akan diproses oleh CSS lama tanpa error,
            # dan mencetak garis batas DI BAWAH konten.
            if page_num:
                page_span = ET.SubElement(current_section_node, "span", {"class": "pagebreak"})
                page_span.set("data-page", page_num)
                page_span.set("{http://www.idpf.org/2007/ops}type", "pagebreak")
                page_span.set("title", page_num)
                page_span.text = ""

    # 4. GARIS TUTUP AKHIR NASKAH (EBI D.15)
    final_hr = ET.SubElement(current_section_node, "hr")
    final_hr.set("class", "final-border")

    # Render XML
    xml_str = ET.tostring(html, encoding='utf-8', method='xml')
    parsed = minidom.parseString(xml_str)
    pretty_xml = parsed.toprettyxml(indent="  ")

    with open(output_path, 'w', encoding='utf-8') as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE html>\n')
        f.write('\n'.join(pretty_xml.split('\n')[1:]))