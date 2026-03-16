import os
from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from app.api.endpoints import router as api_router

app = FastAPI(title="Braille Orchestrator")

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUTPUT_DIR = os.path.join(BASE_DIR, "data", "outputs")
os.makedirs(OUTPUT_DIR, exist_ok=True)

app.mount("/data/outputs", StaticFiles(directory=OUTPUT_DIR), name="outputs")

app.mount("/static", StaticFiles(directory=os.path.join(BASE_DIR, "frontend")), name="static")

app.include_router(api_router, prefix="/api/v1")

@app.get("/")
async def get_index():
    html_path = os.path.join(BASE_DIR, "frontend", "index.html")
    return FileResponse(html_path)