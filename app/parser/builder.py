import re
import xml.etree.ElementTree as ET
import logging
from abc import ABC, abstractmethod
from bs4 import BeautifulSoup
from .cleaners import (
    is_valid_roman_page,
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
            if child.get('block_type') != 'ListItem':
                continue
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
                        builder_context.populate_rich_element(target_li, li_html, prefix=" ")
                        continue

            if builder_context.last_list_node is None or builder_context.last_list_node not in list(parent_node):
                builder_context.last_list_node = ET.SubElement(parent_node, "ul")

            soup = BeautifulSoup(sanitize_xml_chars(li_html), "html.parser")
            contents_to_parse = soup.contents
            if len(soup.contents) == 1 and getattr(soup.contents[0], 'name', None) == 'li':
                contents_to_parse = soup.contents[0].contents

            new_li = ET.SubElement(builder_context.last_list_node, "li")
            self._populate_li(contents_to_parse, new_li, builder_context)

    def _populate_li(self, nodes, target_li, builder_context: 'XHTMLBuilder'):
        inline_buffer = []

        def flush_buffer():
            if not inline_buffer:
                return
            chunk_html = "".join(inline_buffer).strip()
            inline_buffer.clear()
            if chunk_html:
                builder_context.populate_rich_element(target_li, chunk_html)

        for elem in nodes:
            tag_name = getattr(elem, 'name', None)
            if tag_name and tag_name.lower() in ('ul', 'ol'):
                flush_buffer()
                list_tag = tag_name.lower()
                if len(target_li) > 0 and target_li[-1].tag == list_tag:
                    sub_list = target_li[-1]
                else:
                    sub_list = ET.SubElement(target_li, list_tag)
                for sub_child in elem.find_all('li', recursive=False):
                    sub_li = ET.SubElement(sub_list, "li")
                    self._populate_li(sub_child.contents, sub_li, builder_context)
            else:
                inline_buffer.append(str(elem))

        flush_buffer()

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
                        builder_context.append_rich_text(parent_node, "p", child.get('html', ''))
                continue

            if not rows:
                continue

            max_cols = max((len(r.find_all(['th', 'td'])) for r in rows), default=0)
            if max_cols <= 1:
                for r in rows:
                    for cell in r.find_all(['th', 'td']):
                        if cell.get_text(strip=True):
                            builder_context.append_rich_text(parent_node, "p", cell.decode_contents())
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
                        builder_context.populate_rich_element(th_el, cell.decode_contents())
                        if "".join(th_el.itertext()).strip():
                            th_el.set("class", "has-label")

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
                        builder_context.populate_rich_element(td_el, cell.decode_contents())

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
    _TOC_DASH_RE = re.compile(r'(?<!\d)(?:[—–\-]+|\.{2,})\s*(\d+|[ivxlc]+)(?=\s|$)', re.IGNORECASE)
    _NEW_TOC_ITEM_RE = re.compile(r'^(?:Bab|Bagian|Tema|[A-Z]\.\s|\d+\.\s)', re.IGNORECASE)

    @classmethod
    def _is_non_toc_list_block(cls, text: str) -> bool:
        has_fig_or_tbl = bool(re.search(r'\b(?:Gambar|Tabel|Bagan)\s+\d+(?:\.\d+)?\b', text))
        has_real_toc = bool(re.search(r'\b(?:Bab\s+\d+|Bab\s+[IVX]+|Kata\s+Pengantar|Daftar\s+Isi|Prakata)\b', text, re.IGNORECASE))
        return has_fig_or_tbl and not has_real_toc

    @classmethod
    def _extract_table_toc_entries(cls, html_content: str) -> list[tuple[str, str]]:
        rows = re.findall(r'<tr[^>]*>(.*?)</tr>', html_content, flags=re.IGNORECASE | re.DOTALL)
        entries: list[tuple[str, str]] = []
        pending_title_parts: list[str] = []

        for row in rows:
            cells = [
                get_raw_text(c).strip()
                for c in re.findall(r'<t[hd][^>]*>(.*?)</t[hd]>', row, flags=re.IGNORECASE | re.DOTALL)
            ]
            non_empty = [c for c in cells if c]
            if not non_empty:
                continue

            last_cell = cells[-1] if cells else ""
            is_page_last = bool(
                re.fullmatch(r'\d+|[ivxlc]+', last_cell, flags=re.IGNORECASE)
                and (last_cell.isdigit() or is_valid_roman_page(last_cell))
            )

            if is_page_last and len(cells) >= 2:
                left_text = " ".join(c for c in cells[:-1] if c).strip()
                if left_text and cls._NEW_TOC_ITEM_RE.match(left_text) and pending_title_parts:
                    pending_title_parts = []
                if left_text:
                    pending_title_parts.append(left_text)
                title = " ".join(pending_title_parts).strip()
                if title:
                    entries.append((title, last_cell))
                    pending_title_parts = []
            else:
                row_text = " ".join(non_empty).strip()
                m_inline = re.match(r'^(.+?)\s+(\d+|[ivxlc]+)$', row_text, flags=re.IGNORECASE)
                if m_inline and (m_inline.group(2).isdigit() or is_valid_roman_page(m_inline.group(2))):
                    if cls._NEW_TOC_ITEM_RE.match(m_inline.group(1).strip()) and pending_title_parts:
                        pending_title_parts = []
                    pending_title_parts.append(m_inline.group(1).strip())
                    entries.append((" ".join(pending_title_parts).strip(), m_inline.group(2).strip()))
                    pending_title_parts = []
                elif cls._NEW_TOC_ITEM_RE.match(row_text):
                    pending_title_parts = [row_text]
                elif not pending_title_parts and entries:
                    prev_title, prev_page = entries[-1]
                    entries[-1] = (f"{prev_title} {row_text}".strip(), prev_page)
                else:
                    pending_title_parts.append(row_text)

        return entries

    def can_process(self, block: dict, context: 'XHTMLBuilder') -> bool:
        b_type = block.get('block_type')
        text = get_raw_text(block.get('html', '')).strip()

        if re.search(r'\bISBN\b', text, re.IGNORECASE):
            if context.is_in_toc_mode:
                context.is_in_toc_mode = False
                context.last_toc_node = None
            return False

        if b_type in ['TableOfContents', 'TOCItem']:
            if self._is_non_toc_list_block(text):
                context.is_in_toc_mode = False
                context.last_toc_node = None
                return False
            context.is_in_toc_mode = True
            return True

        if b_type == 'SectionHeader' and re.match(r'^daftar\s+isi$', text, re.IGNORECASE):
            context.is_in_toc_mode = True
            return True

        if context.is_in_toc_mode:
            if b_type == 'SectionHeader' and not re.search(r'(?<!\d)[—–\-]\s*(\d+|[ivxlc]+)\s*$', text, re.IGNORECASE):
                context.is_in_toc_mode = False
                context.last_toc_node = None
                return False

            if self._is_non_toc_list_block(text):
                context.is_in_toc_mode = False
                context.last_toc_node = None
                return False

            if self._TOC_DASH_RE.search(text):
                return True

            m_plain = re.match(r'^(.+?)\s+(\d+|[ivxlc]+)$', text, flags=re.IGNORECASE)
            if m_plain and len(text) <= 120:
                cand_page = m_plain.group(2).strip()
                if cand_page.isdigit() or is_valid_roman_page(cand_page):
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
                if child:
                    builder_context.process_block(child, parent_node)
            return

        if builder_context.last_toc_node is not None:
            ul_node = builder_context.last_toc_node
        else:
            nav_node = ET.SubElement(parent_node, "nav", {"role": "doc-toc"})
            ul_node = ET.SubElement(nav_node, "ul")
            builder_context.last_toc_node = ul_node

        entries: list[tuple[str, str]] = []
        if re.search(r'<table\b', html_content, flags=re.IGNORECASE):
            entries = self._extract_table_toc_entries(html_content)

        if not entries:
            entries = re.findall(
                r'(.+?)\s*(?<!\d)(?:[—–\-]+|\.{2,})\s*(\d+|[ivxlc]+)(?=\s|$)',
                raw_text,
                flags=re.IGNORECASE,
            )

        if not entries:
            m_plain = re.match(r'^(.+?)\s+(\d+|[ivxlc]+)$', raw_text, flags=re.IGNORECASE)
            if m_plain:
                cand_page = m_plain.group(2).strip()
                if cand_page.isdigit() or is_valid_roman_page(cand_page):
                    entries = [(m_plain.group(1), cand_page)]

        if entries:
            for title_part, page_part in entries:
                clean_title = re.sub(r'\.{2,}|…+|·{2,}', ' ', title_part)
                clean_title = re.sub(r'[\s\.—–\-]+$', '', clean_title)
                clean_title = re.sub(r'\s{2,}', ' ', clean_title).strip()
                clean_page = page_part.strip()
                if not clean_title or not clean_page:
                    continue
                if clean_page.isalpha() and not is_valid_roman_page(clean_page):
                    continue
                li_node = ET.SubElement(ul_node, "li")
                a_node = ET.SubElement(li_node, "a")
                safe_id = re.sub(r'[^a-zA-Z0-9_-]', '', clean_page)
                a_node.set("href", f"#p_{safe_id}")

                if clean_page.isalpha():
                    a_node.set("class", "toc-roman")
                builder_context.populate_rich_element(a_node, clean_title)
        elif raw_text:
            li_node = ET.SubElement(ul_node, "li")
            builder_context.populate_rich_element(li_node, html_content)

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

    def populate_rich_element(self, elem: ET.Element, html_str: str, prefix: str = "") -> bool:
        normalized = re.sub(r'<br\s*/?>', ' ', html_str, flags=re.IGNORECASE)
        normalized = re.sub(r'</p>\s*<p[^>]*>', ' ', normalized, flags=re.IGNORECASE)
        clean_html = clean_body_text(normalized)
        if not clean_html:
            return False

        def append_text(text_val: str):
            if not text_val:
                return
            if len(elem) == 0:
                elem.text = (elem.text or "") + text_val
            else:
                elem[-1].tail = (elem[-1].tail or "") + text_val

        try:
            temp_node = ET.fromstring(f"<root>{clean_html}</root>")
            append_text(prefix + (temp_node.text or ""))
            for child in temp_node:
                elem.append(child)
            return True
        except Exception:
            raw = get_raw_text(normalized)
            if not raw:
                return False
            append_text(prefix + raw)
            return True

    def append_rich_text(self, parent_node, tag_name: str, html_str: str):
        node = ET.Element(tag_name)
        if not self.populate_rich_element(node, html_str):
            return None
        parent_node.append(node)
        return node

    def process_block(self, block: dict, parent_node):
        b_type = block.get('block_type')
        if not b_type: return
        
        for strategy in self.strategies:
            if strategy.can_process(block, self):
                strategy.process(block, parent_node, self)
                return
        
        logger.debug(f"No processor found for block type: {b_type}")