import jiwer
import logging

logger = logging.getLogger(__name__)

def calculate_cer(reference_text: str, hypothesis_text: str) -> float:
    """
    Menghitung Character Error Rate (CER).
    - reference_text: Teks asli (Ground Truth) yang benar.
    - hypothesis_text: Teks hasil ekstraksi AI (Marker).
    Makin mendekati 0.0, makin sempurna hasil ekstraksinya.
    """
    try:
        # Menstandardisasi format (huruf kecil dan menghapus spasi ekstra) agar adil
        ref_clean = jiwer.RemoveMultipleSpaces()(reference_text.lower().strip())
        hyp_clean = jiwer.RemoveMultipleSpaces()(hypothesis_text.lower().strip())
        
        cer_score = jiwer.cer(ref_clean, hyp_clean)
        logger.info(f"Kalkulasi CER selesai. Skor: {cer_score:.4f}")
        return cer_score
    except Exception as e:
        logger.error(f"Gagal menghitung CER: {e}")
        return 1.0 # Mengembalikan tingkat error 100% jika gagal