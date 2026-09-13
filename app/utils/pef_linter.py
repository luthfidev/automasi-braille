from lxml import etree
import logging

logger = logging.getLogger(__name__)

def validate_pef_layout(pef_path: str, max_cols: int = 39, max_rows: int = 27) -> dict:
    """
    Memvalidasi kepatuhan tata letak spasial 2D file PEF terhadap Standar Braille.
    """
    report = {
        "is_valid": True,
        "total_pages": 0,
        "errors": []
    }
    
    try:
        # Parsing struktur XML dari file PEF
        tree = etree.parse(pef_path)
        root = tree.getroot()
        
        # Namespace PEF standar DAISY
        ns = {"pef": "http://www.daisy.org/ns/2008/pef"}
        
        pages = root.findall(".//pef:page", namespaces=ns)
        report["total_pages"] = len(pages)
        
        for page_index, page in enumerate(pages, start=1):
            rows = page.findall("./pef:row", namespaces=ns)
            
            # Validasi Jumlah Baris (Maksimal 27 baris per halaman)
            if len(rows) > max_rows:
                report["is_valid"] = False
                report["errors"].append(f"Halaman {page_index}: Jumlah baris ({len(rows)}) melebihi batas {max_rows}.")
                
            for row_index, row in enumerate(rows, start=1):
                row_text = row.text or ""
                
                # Validasi Panjang Karakter (Maksimal 39 kolom per baris)
                # Karakter Braille Unicode dianggap 1 karakter
                if len(row_text) > max_cols:
                    report["is_valid"] = False
                    report["errors"].append(
                        f"Halaman {page_index}, Baris {row_index}: "
                        f"Panjang karakter ({len(row_text)}) melebihi batas {max_cols} kolom."
                    )
                    
        if report["is_valid"]:
            logger.info(f"Linter LULUS. {report['total_pages']} halaman PEF memenuhi standar tata letak.")
        else:
            logger.warning(f"Linter GAGAL. Ditemukan {len(report['errors'])} pelanggaran tata letak.")
            
        return report

    except Exception as e:
        logger.error(f"Gagal mem-parsing file PEF: {e}")
        return {"is_valid": False, "total_pages": 0, "errors": [f"XML Parsing Error: {str(e)}"]}