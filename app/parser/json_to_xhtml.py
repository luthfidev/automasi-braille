import json
import re
import xml.etree.ElementTree as ET
from xml.dom import minidom
from .builder import XHTMLBuilder
from .cleaners import get_raw_text, extract_page_number, is_valid_roman_page

CAPTION_PREFIXES = ('gambar ', 'tabel ', 'sumber:', 'sumber :', 'ilustrasi ', 'grafik ')

LEAF_BLOCK_TAGS = {'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'p', 'li'}

def find_first_leaf_block(node):
    if node.tag == 'table':
        return None
    if node.tag in LEAF_BLOCK_TAGS:
        if "".join(node.itertext()).strip():
            return node
        return None
    for child in node:
        found = find_first_leaf_block(child)
        if found is not None:
            return found
    return None

def reorder_page_blocks(blocks):
    valid_blocks = [b for b in blocks if b]
    media_indices = []
    caption_indices = []

    for idx, b in enumerate(valid_blocks):
        b_type = b.get('block_type')
        raw_text = get_raw_text(b.get('html', '')).strip().lower()
        is_caption = (b_type == 'Caption') or (b_type == 'Text' and raw_text.startswith(CAPTION_PREFIXES))
        if is_caption:
            caption_indices.append(idx)
        elif b_type in ('Picture', 'Figure', 'PictureGroup', 'Table', 'TableGroup'):
            media_indices.append(idx)

    if not media_indices or not caption_indices:
        return valid_blocks

    def get_y(block):
        bbox = block.get('bbox')
        return bbox[1] if bbox and len(bbox) >= 2 else 0

    def get_center(block):
        bbox = block.get('bbox')
        if bbox and len(bbox) >= 4:
            return ((bbox[0] + bbox[2]) / 2, (bbox[1] + bbox[3]) / 2)
        return (0, get_y(block))

    attached_captions = {m_idx: [] for m_idx in media_indices}
    caption_set = set(caption_indices)

    for c_idx in caption_indices:
        cx, cy = get_center(valid_blocks[c_idx])
        closest_m = min(
            media_indices,
            key=lambda m_idx: (get_center(valid_blocks[m_idx])[0] - cx) ** 2
            + (get_center(valid_blocks[m_idx])[1] - cy) ** 2,
        )
        attached_captions[closest_m].append(valid_blocks[c_idx])

    final_blocks = []
    for idx, b in enumerate(valid_blocks):
        if idx in caption_set:
            continue
        if idx in attached_captions:
            cluster = [b] + attached_captions[idx]
            cluster.sort(key=get_y)
            final_blocks.extend(cluster)
        else:
            final_blocks.append(b)

    return final_blocks

def convert_json_to_xhtml(json_path, output_path):
    print(f"Memproses JSON: {json_path}")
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

    # Pre-scan halaman untuk interpolasi nomor halaman
    raw_pages = [p for p in (data.get('children') or []) if p and p.get('block_type') == 'Page']
    parsed_pages = []

    for page in raw_pages:
        page_num = ""
        force_mainmatter = False

        page_bbox = page.get('bbox') or [0, 0, 541.0, 751.0]
        page_height = page_bbox[3] if len(page_bbox) >= 4 and page_bbox[3] > 0 else 751.0
        footer_y_threshold = 0.88 * page_height
        header_y_threshold = 0.08 * page_height

        raw_blocks = page.get('children') or []
        content_blocks = []

        for block in raw_blocks:
            if not block: continue
            b_type = block.get('block_type')
            raw_text = get_raw_text(block.get('html', '')).strip()
            lower_text = raw_text.lower()
            bbox = block.get('bbox') or [0, 0, 0, 0]
            y0 = bbox[1] if len(bbox) >= 2 else 0
            y1 = bbox[3] if len(bbox) >= 4 else 0

            in_footer_zone = y0 >= footer_y_threshold
            in_header_zone = y1 > 0 and y1 <= header_y_threshold
            is_caption_text = lower_text.startswith(CAPTION_PREFIXES)

            if b_type in ['PageFooter', 'PageHeader'] and (is_caption_text or (not in_footer_zone and not in_header_zone)):
                repaired_block = dict(block)
                repaired_block['block_type'] = 'Caption' if is_caption_text else 'Text'
                content_blocks.append(repaired_block)
                continue

            if (b_type in ['PageFooter', 'PageHeader'] or in_footer_zone or in_header_zone) and not is_caption_text:
                is_header_footer = b_type in ['PageFooter', 'PageHeader']
                candidate_pn = extract_page_number(raw_text, strict=not is_header_footer)
                if candidate_pn:
                    page_num = candidate_pn
                    continue
                elif is_header_footer:
                    continue

            if b_type in ['SectionHeader', 'Text']:
                if re.search(r'^(BAB|TEMA|BAGIAN)\s+[IVXLCDM\d]+\b|\bTEMA\s+[IVXLCDM\d]+\b', raw_text, re.IGNORECASE):
                    force_mainmatter = True

            content_blocks.append(block)

        parsed_pages.append({
            "page_num": page_num,
            "force_mainmatter": force_mainmatter,
            "content_blocks": content_blocks,
        })

    # Look-ahead 1 halaman untuk nomor halaman pembuka yang kosong
    for idx, p_info in enumerate(parsed_pages):
        if not p_info["page_num"] and idx + 1 < len(parsed_pages):
            next_pn = parsed_pages[idx + 1]["page_num"]
            if next_pn.isdigit() and int(next_pn) > 1 and (p_info["force_mainmatter"] or idx > 2):
                p_info["page_num"] = str(int(next_pn) - 1)

    # Tentukan section frontmatter/mainmatter per halaman
    has_roman_pages = any(is_valid_roman_page(p["page_num"]) for p in parsed_pages)
    running_section = "frontmatter" if has_roman_pages else "mainmatter"
    for p_info in parsed_pages:
        pn = p_info["page_num"]
        if running_section == "frontmatter":
            if pn and not is_valid_roman_page(pn):
                running_section = "mainmatter"
            elif p_info["force_mainmatter"]:
                running_section = "mainmatter"
        p_info["section"] = running_section

    # Render XHTML dengan marker pagebreak
    for idx, p_info in enumerate(parsed_pages):
        page_num = p_info["page_num"]
        content_blocks = p_info["content_blocks"]
        new_section = p_info["section"]

        if new_section != current_section:
            current_section = new_section
            builder.is_in_toc_mode = False
            builder.last_list_node = None
            builder.last_toc_node = None
            if len(current_section_node) == 0:
                current_section_node.set("class", current_section)
            else:
                current_section_node = ET.SubElement(body, "section", {"class": current_section})

        start_idx = len(current_section_node)
        smart_blocks = reorder_page_blocks(content_blocks)
        for block in smart_blocks:
            builder.process_block(block, current_section_node)

        has_new_nodes = len(current_section_node) > start_idx

        # Sisipkan marker halaman hanya jika halaman menghasilkan konten
        # Hindari marker kosong pada halaman lanjutan TOC
        if page_num and has_new_nodes:
            page_marker = ET.Element("div")
            page_marker.set("role", "doc-pagebreak")
            page_marker.set("{http://www.idpf.org/2007/ops}type", "pagebreak")
            page_marker.set("aria-label", page_num)
            page_marker.set("title", page_num)
            current_section_node.insert(start_idx, page_marker)

            safe_page_id = re.sub(r'[^a-zA-Z0-9_-]', '', page_num)
            if safe_page_id:
                for node in list(current_section_node)[start_idx + 1:]:
                    target_leaf = find_first_leaf_block(node)
                    if target_leaf is not None:
                        target_leaf.set("id", f"p_{safe_page_id}")
                        break

        # Garis pemisah halaman cetak (skip jika kosong, akhir section, atau akhir dokumen)
        is_last_in_section = (
            idx + 1 >= len(parsed_pages)
            or parsed_pages[idx + 1]["section"] != current_section
        )
        if page_num and has_new_nodes and not is_last_in_section:
            page_end = ET.SubElement(current_section_node, "div", {"class": "print-page-end"})
            page_end.set("data-page", page_num)
            page_end.text = ""

    # Garis tutup akhir naskah (EBI D.15)
    final_hr = ET.SubElement(current_section_node, "hr")
    final_hr.set("class", "final-border")

    _CONTAINER_TAGS = {
        "html", "head", "body", "section", "nav",
        "ul", "ol", "table", "thead", "tbody", "tfoot", "tr",
    }

    def _indent_containers(elem: ET.Element, level: int = 0):
        tag_name = elem.tag.split("}")[-1].lower()
        if tag_name not in _CONTAINER_TAGS or len(elem) == 0:
            return
        indent = "\n" + "  " * (level + 1)
        if not elem.text or not elem.text.strip():
            elem.text = indent
        for idx_c, child in enumerate(elem):
            _indent_containers(child, level + 1)
            if not child.tail or not child.tail.strip():
                child.tail = indent if idx_c < len(elem) - 1 else ("\n" + "  " * level)

    _indent_containers(html, level=0)
    xml_bytes = ET.tostring(html, encoding='utf-8', method='xml')
    xml_str = xml_bytes.decode('utf-8', errors='ignore')

    xml_str = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x84\x86-\x9f\ufffd\ufffe\uffff]', '', xml_str)
    xml_str = re.sub(r'&(?!(?:amp|lt|gt|quot|apos|#\d+|#x[0-9a-fA-F]+);)', '&amp;', xml_str)

    with open(output_path, 'w', encoding='utf-8') as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE html>\n')
        f.write(xml_str)