import os
from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from app.api.endpoints import router as api_router

app = FastAPI(
    title="Automasi Braille V2 API",
    description="REST API untuk Orkestrasi Pemrosesan Braille Asinkron",
    version="2.0.0"
)

app.mount("/static", StaticFiles(directory="static"), name="static")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Definisi Direktori
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUTPUT_DIR = os.path.join(BASE_DIR, "data", "outputs")
FRONTEND_DIR = os.path.join(BASE_DIR, "frontend")

# Memastikan infrastruktur data tersedia
os.makedirs(OUTPUT_DIR, exist_ok=True)
os.makedirs(os.path.join(BASE_DIR, "data", "workdir"), exist_ok=True)
os.makedirs(os.path.join(BASE_DIR, "data", "uploads"), exist_ok=True)

# MOUNTING: Mengizinkan akses publik ke folder outputs untuk fitur Download
app.mount("/data/outputs", StaticFiles(directory=OUTPUT_DIR), name="outputs")

# Mendaftarkan API
app.include_router(api_router, prefix="/api/v1")

# Merender Dasbor UI di halaman depan
@app.get("/")
async def root():
    html_path = os.path.join(FRONTEND_DIR, "index.html")
    return FileResponse(html_path)