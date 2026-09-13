import os
from dotenv import load_dotenv

# Memuat file .env
load_dotenv()

class Settings:
    PROJECT_NAME: str = "Automasi Braille V2"
    
    # Kredensial & URL
    GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "")
    REDIS_URL: str = os.getenv("REDIS_URL", "redis://localhost:6379/0")
    DAISY_API_URL: str = os.getenv("DAISY_API_URL", "http://localhost:8181/ws")
    
    # Path Dinamis
    BASE_DIR: str = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    UPLOADS_DIR: str = os.path.join(BASE_DIR, "data", "uploads")
    WORKDIR_DIR: str = os.path.join(BASE_DIR, "data", "workdir")
    OUTPUTS_DIR: str = os.path.join(BASE_DIR, "data", "outputs")

# Instansiasi objek pengaturan untuk dipanggil dari file lain
settings = Settings()