import os
from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from app.core.config import settings
from app.api.endpoints import router as api_router

app = FastAPI(
    title="Automasi Braille V2 API",
    description="REST API untuk Orkestrasi Pemrosesan Braille Asinkron",
    version="2.0.0",
)

FRONTEND_DIR = os.path.join(settings.BASE_DIR, "frontend")
STATIC_DIR = os.path.join(settings.BASE_DIR, "static")

os.makedirs(settings.OUTPUTS_DIR, exist_ok=True)
os.makedirs(settings.WORKDIR_DIR, exist_ok=True)
os.makedirs(settings.UPLOADS_DIR, exist_ok=True)

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Ekspos direktori outputs untuk unduh file hasil & laporan QC
app.mount("/data/outputs", StaticFiles(directory=settings.OUTPUTS_DIR), name="outputs")

app.include_router(api_router, prefix="/api/v1")

@app.get("/")
async def root():
    html_path = os.path.join(FRONTEND_DIR, "index.html")
    return FileResponse(html_path)

@app.get("/jobs/{task_id}")
async def job_page(task_id: str):
    return FileResponse(os.path.join(FRONTEND_DIR, "job.html"))


@app.get("/preview/{task_id}")
async def preview_page(task_id: str):
    return FileResponse(os.path.join(FRONTEND_DIR, "preview.html"))