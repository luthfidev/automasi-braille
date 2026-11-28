import re
import xml.etree.ElementTree as ET
import logging
from abc import ABC, abstractmethod
from bs4 import BeautifulSoup, NavigableString
from .cleaners import (
    clean_heading_text,
    clean_body_text,
    get_raw_text,
    is_continuation,
    sanitize_xml_chars,
    extract_page_number,
)

logger = logging.getLogger(__name__)

class BlockProcessor(ABC):
    @abstractmethod
    def can_process(self, block: dict, context: 'XHTMLBuilder') -> bool:
        pass
    
    @abstractmethod
    def process(self, block: dict, parent_node, builder_context: 'XHTMLBuilder'):
        pass

class PageProcessor(BlockProcessor):
    def can_process(self, block: dict, context: 'XHTMLBuilder') -> bool:
        return block.get('block_type') in ['PageFooter', 'PageHeader']
    
    def process(self, block: dict, parent_node, builder_context: 'XHTMLBuilder'):
        raw_text = get_raw_text(block.get('html', '')).strip()
        page_num = extract_page_number(raw_text)
        if page_num:
            builder_context.current_page_number = page_num

class ListProcessor(BlockProcessor):
    def can_process(self, block: dict, context: 'XHTMLBuilder') -> bool:
        return block.get('block_type') == 'ListGroup'
    
    def process(self, block: dict, parent_node, builder_context: 'XHTMLBuilder'):
        children = block.get('children') or []
        for child in children:
            if child.get('block_type') == 'ListItem':
                li_html = child.get('html', '')
                li_text = get_raw_text(li_html)
                if not li_text:
                    continue

                if is_continuation(li_text) and builder_context.last_list_node is not None:
                    active_lis = builder_context.last_list_node.findall("./li")
                    if active_lis:
                        target_li = active_lis[-1]
                        prev_text = "".join(target_li.itertext()).strip()
                        is_list_conjunction = bool(re.search(r';\s*(dan|serta|atau)$', prev_text, re.IGNORECASE))
                        if prev_text and prev_text[-1] not in (';', '.', '?', '!', ':') and not is_list_conjunction:
                            clean_append = clean_body_text(li_html)
                            try:
                                temp = ET.fromstring(f"<root>{clean_append}</root>")
                                last_child = list(target_li)
                                if last_child:
                                    last_child[-1].tail = (last_child[-1].tail or "") + " " + (temp.text or "")
                                else:
                                    target_li.text = (target_li.text or "") + " " + (temp.text or "")
                                for sub in temp:
                                    target_li.append(sub)
                            except Exception:
                                target_li.text = (target_li.text or "") + " " + li_text
                            continue
                
                if builder_context.last_list_node is None or builder_context.last_list_node not in list(parent_node):
                    builder_context.last_list_node = ET.SubElement(parent_node, "ul")
                
                soup = BeautifulSoup(sanitize_xml_chars(li_html), "html.parser")
                contents_to_parse = soup.contents
                if len(soup.contents) == 1 and getattr(soup.contents[0], 'name', None) == 'li':
                    contents_to_parse = soup.contents[0].contents
                    
                new_li = ET.SubElement(builder_context.last_list_node, "li")
                for elem in contents_to_parse:
                    self._convert_soup_to_et(elem, new_li)

    def _convert_soup_to_et(self, soup_node, et_node):
        if isinstance(soup_node, NavigableString):
            text = sanitize_xml_chars(str(soup_node)).replace('\n', ' ')
            text = re.sub(r'\s+', ' ', text)
            if text.strip() or text == ' ':
                if len(et_node) == 0:
                    et_node.text = (et_node.text or "") + text
                else:
                    last_et = et_node[-1]
                    last_et.tail = (last_et.tail or "") + text
            return

        tag = soup_node.name.lower() if soup_node.name else ''
        if tag == 'span':
            attrs = soup_node.attrs
            style = attrs.get('style', '').lower()
            classes = " ".join(attrs.get('class', [])).lower()
            if 'underline' in style or 'underline' in classes: tag = 'u'
            elif 'bold' in style or 'bold' in classes or '700' in style: tag = 'strong'
            elif 'italic' in style or 'italic' in classes: tag = 'em'
        
        if tag in ['b', 'strong']: tag = 'strong'
        if tag in ['i', 'em']: tag = 'em'
        
        if tag in ['ul', 'ol']:
            if len(et_node) > 0 and et_node[-1].tag == tag:
                target_node = et_node[-1]
            else:
                target_node = ET.SubElement(et_node, tag)
            for child in getattr(soup_node, 'contents', []):
                self._convert_soup_to_et(child, target_node)
        elif tag in ['li', 'strong', 'em', 'u']:
            new_et = ET.SubElement(et_node, tag)
            for child in getattr(soup_node, 'contents', []):
                self._convert_soup_to_et(child, new_et)
        else:
            for child in getattr(soup_node, 'contents', []):
                self._convert_soup_to_et(child, et_node)

class TableProcessor(BlockProcessor):
    def can_process(self, block: dict, context: 'XHTMLBuilder') -> bool:
        return block.get('block_type') in ['TableGroup', 'Table']
    
    def process(self, block: dict, parent_node, builder_context: 'XHTMLBuilder'):
        builder_context.last_list_node = None
        
        tables = []
        if block.get('block_type') == 'TableGroup':
            for c in block.get('children') or []:
                if c.get('block_type') == 'Caption':
                    builder_context.append_rich_text(parent_node, "p", c.get('html', ''))
                elif c.get('block_type') == 'Table':
                    tables.append(c)
        else:
            tables.append(block)
        
        for tbl in tables:
            html_content = sanitize_xml_chars(tbl.get('html', ''))
            soup = BeautifulSoup(html_content, "html.parser")
            rows = soup.find_all('tr')
            
            # Fallback jika Marker tidak membentuk <tr>
            if not rows and tbl.get('children'):
                for child in tbl.get('children'):
                    if child.get('block_type') == 'Line':
                        line_text = get_raw_text(child.get('html', ''))
                        if line_text.strip():
                            p_data = ET.SubElement(parent_node, "p")
                            p_data.text = line_text
                continue

            if not rows:
                continue

            # Bangun tabel semantik untuk _tables.scss
            table_el = ET.SubElement(parent_node, "table")
            thead_soup = soup.find('thead')
            tbody_soup = soup.find('tbody')

            if thead_soup:
                header_rows = thead_soup.find_all('tr')
                body_rows = tbody_soup.find_all('tr') if tbody_soup else [r for r in rows if r.parent != thead_soup]
            else:
                header_rows = [rows[0]]
                body_rows = rows[1:]

            if header_rows:
                thead_el = ET.SubElement(table_el, "thead")
                for r in header_rows:
                    tr_el = ET.SubElement(thead_el, "tr")
                    for cell in r.find_all(['th', 'td']):
                        th_el = ET.SubElement(tr_el, "th")
                        if cell.get('colspan') and str(cell.get('colspan')).isdigit():
                            th_el.set("colspan", str(cell.get('colspan')))
                        if cell.get('rowspan') and str(cell.get('rowspan')).isdigit():
                            th_el.set("rowspan", str(cell.get('rowspan')))
                        th_el.text = sanitize_xml_chars(cell.get_text(separator=" ", strip=True))

            if body_rows:
                tbody_el = ET.SubElement(table_el, "tbody")
                for r in body_rows:
                    cells = r.find_all(['th', 'td'])
                    if not any(c.get_text(strip=True) for c in cells):
                        continue
                    tr_el = ET.SubElement(tbody_el, "tr")
                    for cell in cells:
                        td_el = ET.SubElement(tr_el, "td")
                        if cell.get('colspan') and str(cell.get('colspan')).isdigit():
                            td_el.set("colspan", str(cell.get('colspan')))
                        if cell.get('rowspan') and str(cell.get('rowspan')).isdigit():
                            td_el.set("rowspan", str(cell.get('rowspan')))
                        td_el.text = sanitize_xml_chars(cell.get_text(separator=" ", strip=True))

class HeaderProcessor(BlockProcessor):
    def can_process(self, block: dict, context: 'XHTMLBuilder') -> bool:
        return block.get('block_type') == 'SectionHeader'
    
    def process(self, block: dict, parent_node, builder_context: 'XHTMLBuilder'):
        builder_context.last_list_node = None
        builder_context.last_toc_node = None
        
        html_content = block.get('html', '')
        raw_text = get_raw_text(html_content).strip()
        if not raw_text:
            return
        
        is_valid_heading = True
        if len(raw_text) > 120:
            is_valid_heading = False
        if raw_text.endswith('.') and not raw_text.endswith('...') and len(raw_text) > 25:
            is_valid_heading = False
        if re.match(r'^\d{1,2}$', raw_text):
            is_valid_heading = False

        if is_valid_heading:
            match = re.search(r'<h(\d)>', html_content, re.IGNORECASE)
            level = match.group(1) if match else '2'

            if re.search(r'^(BAB|TEMA|BAGIAN)\s+[IVXLCDM\d]+\b|\bTEMA\s+[IVXLCDM\d]+\b', raw_text, re.IGNORECASE):
                level = '2'
            elif re.match(r'^[A-Z]\.\s+', raw_text):
                level = '3'
            
            node = ET.SubElement(parent_node, f"h{level}")
            node.text = clean_heading_text(html_content)
        else:
            builder_context.append_rich_text(parent_node, "p", html_content)

class TextProcessor(BlockProcessor):
    def can_process(self, block: dict, context: 'XHTMLBuilder') -> bool:
        return block.get('block_type') in ['Text', 'Blockquote', 'Footnote', 'Code', 'Equation']
    
    def process(self, block: dict, parent_node, builder_context: 'XHTMLBuilder'):
        html_content = block.get('html', '')
        raw_text = get_raw_text(html_content).strip()
        if not raw_text:
            return
        
        builder_context.last_list_node = None
        builder_context.last_toc_node = None
        builder_context.append_rich_text(parent_node, "p", html_content)

class PictureProcessor(BlockProcessor):
    def can_process(self, block: dict, context: 'XHTMLBuilder') -> bool:
        return block.get('block_type') in ['Picture', 'Figure', 'PictureGroup', 'Caption']
    
    def process(self, block: dict, parent_node, builder_context: 'XHTMLBuilder'):
        builder_context.last_list_node = None
        builder_context.last_toc_node = None
        
        b_type = block.get('block_type')
        if b_type in ['PictureGroup', 'Figure']:
            for child in block.get('children') or []:
                if child: builder_context.process_block(child, parent_node)
        elif b_type == 'Picture':
            bbox = block.get('bbox')
            is_decorative = False
            if bbox and len(bbox) == 4:
                if (bbox[2] - bbox[0]) < 50 or (bbox[3] - bbox[1]) < 50:
                    is_decorative = True
            
            if not is_decorative:
                node = ET.SubElement(parent_node, "p")
                node.set("class", "gambar")
                node.text = "(Gambar/Ilustrasi)"
        elif b_type == 'Caption':
            raw_text = get_raw_text(block.get('html', '')).strip()
            if raw_text:
                builder_context.append_rich_text(parent_node, "p", block.get('html', ''))

class TOCProcessor(BlockProcessor):
    def can_process(self, block: dict, context: 'XHTMLBuilder') -> bool:
        b_type = block.get('block_type')
        text = get_raw_text(block.get('html', '')).strip()

        # Masuk mode TOC pada blok TableOfContents atau heading DAFTAR ISI
        if b_type in ['TableOfContents', 'TOCItem']:
            context.is_in_toc_mode = True
            return True

        if b_type == 'SectionHeader' and re.match(r'^daftar\s+isi$', text, re.IGNORECASE):
            context.is_in_toc_mode = True
            return True

        if context.is_in_toc_mode:
            # Keluar mode TOC saat bertemu heading baru di luar daftar isi
            if b_type == 'SectionHeader' and not re.search(r'[—–\-]\s*(\d+|[ivxlcdm]+)\s*$', text, re.IGNORECASE):
                context.is_in_toc_mode = False
                context.last_toc_node = None
                return False

            if re.search(r'(?:[—–\-]+|\.{2,})\s*(\d+|[ivxlcdm]+)(?=\s|$)', text, re.IGNORECASE):
                return True

            context.is_in_toc_mode = False
            context.last_toc_node = None
            return False

        return False
    
    def process(self, block: dict, parent_node, builder_context: 'XHTMLBuilder'):
        builder_context.last_list_node = None
        b_type = block.get('block_type')
        html_content = block.get('html', '')
        raw_text = get_raw_text(html_content).strip()

        if b_type == 'SectionHeader' and re.match(r'^daftar\s+isi$', raw_text, re.IGNORECASE):
            nav_node = ET.SubElement(parent_node, "nav", {"role": "doc-toc"})
            h2_node = ET.SubElement(nav_node, "h2")
            h2_node.text = clean_heading_text(html_content)
            ul_node = ET.SubElement(nav_node, "ul")
            builder_context.last_toc_node = ul_node
            return

        if not html_content:
            for child in block.get('children') or []:
                if child: builder_context.process_block(child, parent_node)
            return

        if builder_context.last_toc_node is not None:
            ul_node = builder_context.last_toc_node
        else:
            nav_node = ET.SubElement(parent_node, "nav", {"role": "doc-toc"})
            ul_node = ET.SubElement(nav_node, "ul")
            builder_context.last_toc_node = ul_node

        # Pecah entri TOC yang digabung dalam satu paragraf oleh Marker
        entries = re.findall(
            r'(.+?)\s*(?:[—–\-]+|\.{2,})\s*(\d+|[ivxlcdm]+)(?=\s|$)',
            raw_text,
            flags=re.IGNORECASE,
        )

        if entries:
            for title_part, page_part in entries:
                clean_title = title_part.strip()
                clean_page = page_part.strip()
                if not clean_title or not clean_page:
                    continue
                li_node = ET.SubElement(ul_node, "li")
                a_node = ET.SubElement(li_node, "a")
                safe_id = re.sub(r'[^a-zA-Z0-9_-]', '', clean_page)
                a_node.set("href", f"#p_{safe_id}")

                is_roman = clean_page.lower().isalpha() and all(c in 'ivxlcdm' for c in clean_page.lower())
                if is_roman:
                    a_node.set("class", "toc-roman")
                a_node.text = clean_title
        elif raw_text:
            li_node = ET.SubElement(ul_node, "li")
            li_node.text = raw_text

class XHTMLBuilder:
    def __init__(self):
        self.last_list_node = None
        self.last_toc_node = None
        self.last_table_headers = None
        self.is_in_toc_mode = False
        self.current_page_number = "1"
        
        self.strategies: list[BlockProcessor] = [
            PageProcessor(),
            TOCProcessor(),
            ListProcessor(),
            TableProcessor(),
            HeaderProcessor(),
            TextProcessor(),
            PictureProcessor(),
        ]

    def append_rich_text(self, parent_node, tag_name: str, html_str: str):
        clean_html = clean_body_text(html_str)
        if not clean_html:
            return None
        try:
            temp_xml = f"<root>{clean_html}</root>"
            temp_node = ET.fromstring(temp_xml)
            new_node = ET.SubElement(parent_node, tag_name)
            new_node.text = temp_node.text
            for child in temp_node: new_node.append(child)
            return new_node
        except Exception:
            raw = get_raw_text(html_str)
            if not raw:
                return None
            node = ET.SubElement(parent_node, tag_name)
            node.text = raw
            return node

    def process_block(self, block: dict, parent_node):
        b_type = block.get('block_type')
        if not b_type: return
        
        for strategy in self.strategies:
            if strategy.can_process(block, self):
                strategy.process(block, parent_node, self)
                return
        
        logger.debug(f"No processor found for block type: {b_type}")