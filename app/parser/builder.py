import re
import xml.etree.ElementTree as ET
import logging
from abc import ABC, abstractmethod
from bs4 import BeautifulSoup
from .cleaners import clean_heading_text, clean_body_text, get_raw_text, is_continuation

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
        html_content = block.get('html', '')
        raw_text = get_raw_text(html_content).strip()
        
        pattern = r'^([ivxlcdm]+|\d+)\b|\b([ivxlcdm]+|\d+)$'
        match = re.search(pattern, raw_text, re.IGNORECASE)
        
        if match:
            page_num = match.group(1) or match.group(2)
            builder_context.current_page_number = page_num
            pn_lower = page_num.lower()
            is_roman = pn_lower.isalpha() and all(c in 'ivxlcdm' for c in pn_lower)
            
            if is_roman:
                parent_node.set("class", "page frontmatter")
            else:
                parent_node.set("class", "page mainmatter")

class ListProcessor(BlockProcessor):
    def can_process(self, block: dict, context: 'XHTMLBuilder') -> bool:
        return block.get('block_type') == 'ListGroup'
    
    def process(self, block: dict, parent_node, builder_context: 'XHTMLBuilder'):
        from bs4 import BeautifulSoup
        
        children = block.get('children') or []
        for child in children:
            if child.get('block_type') == 'ListItem':
                li_html = child.get('html', '')
                li_text = get_raw_text(li_html)
                
                if is_continuation(li_text):
                    all_lis = parent_node.findall(".//li")
                    if all_lis:
                        target_li = all_lis[-1]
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
                
                if builder_context.last_list_node is None:
                    builder_context.last_list_node = ET.SubElement(parent_node, "ul")
                
                soup = BeautifulSoup(li_html, "html.parser")
                contents_to_parse = soup.contents
                if len(soup.contents) == 1 and soup.contents[0].name == 'li':
                    contents_to_parse = soup.contents[0].contents
                    
                new_li = ET.SubElement(builder_context.last_list_node, "li")
                for elem in contents_to_parse:
                    self._convert_soup_to_et(elem, new_li)

    def _convert_soup_to_et(self, soup_node, et_node):
        from bs4 import NavigableString
        import re
        
        if isinstance(soup_node, NavigableString):
            text = str(soup_node).replace('\n', ' ')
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
        
        # Ekstrak semua blok tabel (bisa tunggal atau dalam group)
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
            html_content = tbl.get('html', '')
            soup = BeautifulSoup(html_content, "html.parser")
            rows = soup.find_all('tr')
            
            # =========================================================
            # FALLBACK PENYELAMAT: Jika AI Marker gagal membuat tag <tr>
            # =========================================================
            if not rows and tbl.get('children'):
                has_line = False
                for child in tbl.get('children'):
                    if child.get('block_type') == 'Line':
                        has_line = True
                        line_text = get_raw_text(child.get('html', ''))
                        if line_text.strip():
                            p_data = ET.SubElement(parent_node, "p")
                            p_data.set("class", "tabel-linear")
                            # Ubah spasi ganda menjadi titik koma
                            p_data.text = line_text.replace('   ', '; ').replace('  ', '; ')
                if has_line:
                    continue # Jika fallback berhasil, lanjut ke tabel berikutnya

            if not rows:
                continue

            # =========================================================
            # PARSING TABEL NORMAL
            # =========================================================
            if "TableOfContents" in str(tbl) or "—" in html_content or "..." in html_content:
                try:
                    for row in rows:
                        row_text = row.get_text(separator=" ", strip=True)
                        if row_text:
                            p_tag = ET.SubElement(parent_node, "p")
                            p_tag.text = row_text
                    continue
                except Exception:
                    pass

            try:
                headers = []
                thead = soup.find('thead')
                if thead:
                    headers = [th.get_text(separator=" ", strip=True) for th in thead.find_all(['th', 'td'])]
                    tbody = soup.find('tbody')
                    rows = tbody.find_all('tr') if tbody else [r for r in rows if r.parent != thead]
                else:
                    headers = [td.get_text(separator=" ", strip=True) for td in rows[0].find_all(['th', 'td'])]
                    rows = rows[1:]

                num_cols = len(headers)
                
                if builder_context.last_table_headers == headers:
                    pass 
                else:
                    header_str = f"{num_cols} kolom: " + "; ".join(headers)
                    p_header = ET.SubElement(parent_node, "p")
                    p_header.set("class", "tabel-linear")
                    p_header.text = header_str

                    p_line = ET.SubElement(parent_node, "p")
                    p_line.set("class", "garis-tabel")
                    p_line.text = ":" * 35
                    builder_context.last_table_headers = headers

                for row in rows:
                    cells = [c.get_text(separator=" ", strip=True) for c in row.find_all(['th', 'td'])]
                    if not cells: continue
                    row_str = cells[0] + ":" if len(cells) > 0 else ""
                    row_str += " " + "; ".join(cells[1:]) if len(cells) > 1 else ""

                    p_data = ET.SubElement(parent_node, "p")
                    p_data.set("class", "tabel-linear")
                    p_data.text = row_str

            except Exception:
                fallback_node = ET.SubElement(parent_node, "p")
                fallback_node.text = soup.get_text(separator=" | ", strip=True)

class HeaderProcessor(BlockProcessor):
    def can_process(self, block: dict, context: 'XHTMLBuilder') -> bool:
        return block.get('block_type') == 'SectionHeader'
    
    def process(self, block: dict, parent_node, builder_context: 'XHTMLBuilder'):
        builder_context.last_list_node = None
        builder_context.last_toc_node = None
        
        html_content = block.get('html', '')
        raw_text = get_raw_text(html_content).strip()
        
        # =========================================================
        # PENYARINGAN HEURISTIK (HEURISTIC FILTER) UNTUK HEADING
        # =========================================================
        is_valid_heading = True
        
        # 1. Aturan Panjang Karakter: 
        # Jika teks terlalu panjang (> 120 karakter), ini pasti paragraf yang salah dilabeli AI.
        if len(raw_text) > 120:
            is_valid_heading = False
            
        # 2. Aturan Tanda Baca Akhir: 
        # Heading sejati jarang diakhiri titik (.) penuh, kecuali titik-titik leader (...).
        # Berlaku jika teks cukup panjang (mencegah salah deteksi pada "A." atau "1.")
        if raw_text.endswith('.') and not raw_text.endswith('...') and len(raw_text) > 25:
            is_valid_heading = False

        if is_valid_heading:
            # Jika lolos sensor heuristik, cetak sebagai Heading (h1-h6)
            match = re.search(r'<h(\d)>', html_content, re.IGNORECASE)
            level = match.group(1) if match else '2'
            
            node = ET.SubElement(parent_node, f"h{level}")
            node.text = clean_heading_text(html_content)
        else:
            # DOWNGRADE: Jika gagal validasi, jatuhkan pangkatnya menjadi paragraf biasa <p>
            builder_context.append_rich_text(parent_node, "p", html_content)

class TextProcessor(BlockProcessor):
    def can_process(self, block: dict, context: 'XHTMLBuilder') -> bool:
        return block.get('block_type') == 'Text'
    
    def process(self, block: dict, parent_node, builder_context: 'XHTMLBuilder'):
        html_content = block.get('html', '')
        raw_text = get_raw_text(html_content)
        
        if len(raw_text) > 40:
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
                # CETAK LANGSUNG: Tidak ada lagi penundaan memori!
                node = ET.SubElement(parent_node, "p")
                node.set("class", "gambar")
                node.text = "(Gambar/Ilustrasi)"
        elif b_type == 'Caption':
            builder_context.append_rich_text(parent_node, "p", block.get('html', ''))

class TOCProcessor(BlockProcessor):
    def can_process(self, block: dict, context: 'XHTMLBuilder') -> bool:
        b_type = block.get('block_type')
        text = get_raw_text(block.get('html', '')).strip()

        if b_type in ['TableOfContents', 'TOCItem']:
            context.is_in_toc_mode = True
            return True

        if context.is_in_toc_mode:
            # SENSOR PINTAR: Jika mendeteksi awal BAB baru, matikan mode TOC!
            if b_type == 'SectionHeader' and re.match(r'^(BAB|TEMA|BAGIAN)\s+[IVXLCDM\d]+', text, re.IGNORECASE):
                context.is_in_toc_mode = False
                return False
                
            if re.search(r'(?:[\—\–\-\.]\s*)*(\d+)\s*$', text): return True 
            if b_type in ['ListGroup', 'List', 'ListItem'] and len(text) < 150: return True
            if b_type == 'SectionHeader' and len(text) < 100: return True
            if b_type == 'Text' and len(text) > 80 and not re.search(r'\d+$', text):
                context.is_in_toc_mode = False
                return False

        return False
    
    def process(self, block: dict, parent_node, builder_context: 'XHTMLBuilder'):
        builder_context.last_list_node = None
        html_content = block.get('html', '')
        if not html_content:
            for child in block.get('children') or []:
                if child: builder_context.process_block(child, parent_node)
            return

        soup = BeautifulSoup(html_content, "html.parser")
        
        if builder_context.last_toc_node is not None and builder_context.last_toc_node in list(parent_node):
            ul_node = builder_context.last_toc_node
        else:
            ul_node = ET.SubElement(parent_node, "ul")
            ul_node.set("class", "toc-static")
            builder_context.last_toc_node = ul_node

        if soup.find('table'):
            for row in soup.find_all('tr'):
                cells = [td.get_text(separator=" ", strip=True) for td in row.find_all(['td', 'th'])]
                if cells: self._extract_toc_item(" ".join(cells), ul_node)
        else:
            blocks = soup.find_all(['p', 'div', 'li', 'h1', 'h2', 'h3'])
            if blocks:
                for b in blocks:
                    text = b.get_text(separator=" ", strip=True)
                    if text: self._extract_toc_item(text, ul_node)
            else:
                text = soup.get_text(separator=" ", strip=True)
                if text: self._extract_toc_item(text, ul_node)

    def _extract_toc_item(self, text, ul_node):
        import re
        match = re.search(r'^(.*?)\s*(?:[\—\–\-\.]\s*)*(\d+)\s*$', text)
        li_node = ET.SubElement(ul_node, "li")
        
        if match:
            span_title = ET.SubElement(li_node, "span")
            span_title.set("class", "toc-title")
            span_title.text = match.group(1).strip()
            
            span_print_page = ET.SubElement(li_node, "span")
            span_print_page.set("class", "toc-print-page")
            span_print_page.text = match.group(2).strip()

            # Link dinamis agar Dotify menghitung Halaman Braille
            a_braille_page = ET.SubElement(li_node, "a")
            a_braille_page.set("href", f"#p_{match.group(2).strip()}")
            a_braille_page.set("class", "toc-braille-page")
            a_braille_page.text = ""
        else:
            li_node.text = text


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
        try:
            temp_xml = f"<root>{clean_html}</root>"
            temp_node = ET.fromstring(temp_xml)
            new_node = ET.SubElement(parent_node, tag_name)
            new_node.text = temp_node.text
            for child in temp_node: new_node.append(child)
            return new_node
        except Exception:
            node = ET.SubElement(parent_node, tag_name)
            node.text = get_raw_text(html_str)
            return node

    def process_block(self, block: dict, parent_node):
        b_type = block.get('block_type')
        if not b_type: return
        
        for strategy in self.strategies:
            if strategy.can_process(block, self):
                strategy.process(block, parent_node, self)
                return
        
        logger.debug(f"No processor found for block type: {b_type}")