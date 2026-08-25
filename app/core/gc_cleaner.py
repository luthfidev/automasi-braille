import os
import shutil
import time
import logging

logger = logging.getLogger(__name__)

def run_garbage_collection(max_age_hours: int = 24):
    """
    Menyapu bersih file dan folder temporer yang usianya melebihi batas waktu (default 24 jam).
    """
    # Mengambil path root project
    BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    
    # Target direktori yang akan dibersihkan
    target_dirs = [
        os.path.join(BASE_DIR, "data", "uploads"),
        os.path.join(BASE_DIR, "data", "workdir"),
        os.path.join(BASE_DIR, "data", "outputs")
    ]
    
    current_time = time.time()
    max_age_seconds = max_age_hours * 3600
    
    deleted_count = 0
    
    for directory in target_dirs:
        if not os.path.exists(directory):
            continue
            
        for item in os.listdir(directory):
            item_path = os.path.join(directory, item)
            
            # Abaikan file .gitkeep atau file sistem
            if item.startswith('.'):
                continue
                
            item_age = current_time - os.path.getmtime(item_path)
            
            if item_age > max_age_seconds:
                try:
                    if os.path.isfile(item_path) or os.path.islink(item_path):
                        os.unlink(item_path)
                    elif os.path.isdir(item_path):
                        shutil.rmtree(item_path)
                    
                    deleted_count += 1
                    logger.info(f"[GC] Dihapus: {item_path} (Usia: {item_age/3600:.1f} jam)")
                except Exception as e:
                    logger.error(f"[GC] Gagal menghapus {item_path}: {e}")
                    
    logger.info(f"Garbage Collection selesai. Total item dihapus: {deleted_count}")