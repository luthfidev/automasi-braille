import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.api.endpoints import router as api_router

# Inisiasi Aplikasi FastAPI
app = FastAPI(
    title="Automasi Braille V2 API",
    description="REST API untuk Orkestrasi Pemrosesan Braille Asinkron",
    version="2.0.0"
)

# Pengaturan CORS (Penting jika Web UI dan API berjalan di port berbeda)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Memastikan infrastruktur folder data selalu tersedia
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.makedirs(os.path.join(BASE_DIR, "data", "uploads"), exist_ok=True)
os.makedirs(os.path.join(BASE_DIR, "data", "workdir"), exist_ok=True)
os.makedirs(os.path.join(BASE_DIR, "data", "outputs"), exist_ok=True)

# Mendaftarkan rute (endpoints)
app.include_router(api_router, prefix="/api/v1")

@app.get("/")
async def root():
    return {"message": "Automasi Braille V2 API System Online."}