import os
from dotenv import load_dotenv

load_dotenv()

class Settings:
    PROJECT_NAME: str = "Automasi Braille V2"

    # URL layanan
    GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "")
    REDIS_URL: str = os.getenv("REDIS_URL", "redis://localhost:6379/0")
    DAISY_API_URL: str = os.getenv("DAISY_API_URL", "http://localhost:8181/ws")

    # Path direktori project
    BASE_DIR: str = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    DATA_DIR: str = os.path.join(BASE_DIR, "data")
    UPLOADS_DIR: str = os.path.join(DATA_DIR, "uploads")
    WORKDIR_DIR: str = os.path.join(DATA_DIR, "workdir")
    OUTPUTS_DIR: str = os.path.join(DATA_DIR, "outputs")

    # Resource Braille & DAISY
    RESOURCES_DIR: str = os.path.join(BASE_DIR, "resources")
    CUSTOM_TABLE_PATH: str = os.path.join(RESOURCES_DIR, "id-g1.utb")
    GLOBAL_SCSS_PATH: str = os.path.join(RESOURCES_DIR, "layout.scss")

    # Grid Braille (sinkron dengan layout.scss & pef_auditor.py)
    BRAILLE_COLS: int = 39
    BRAILLE_ROWS: int = 27
    BRAILLE_BINDING_MARGIN: int = 4

    # Token intervensi parser ke id-g1.utb
    CAP_PASSAGE_START_TOKEN: str = "\ue003"
    CAP_PASSAGE_END_TOKEN: str = "\ue004"
    CURSIVE_SINGLE_TOKEN: str = "\ue001"  # Titik 4-6 (⠨)
    CURSIVE_DOUBLE_TOKEN: str = "\ue002"  # Titik 4-6, 4-6 (⠨⠨)

settings = Settings()