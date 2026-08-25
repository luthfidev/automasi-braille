import os
from celery import Celery
from kombu import Queue, Exchange
from dotenv import load_dotenv

# 1. Load variabel lingkungan dari .env
load_dotenv()

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")

# 2. Inisiasi instance Celery
celery_app = Celery(
    "automasi_braille",
    broker=REDIS_URL,
    backend=REDIS_URL,
    include=['app.worker.tasks'] # File tempat kita akan menulis fungsi task nanti
)

# 3. DEFINISI ISOLASI ANTREAN (The Core Architecture)
celery_app.conf.task_queues = (
    Queue('heavy_gpu_queue', Exchange('heavy_gpu_queue'), routing_key='heavy_gpu_queue'),
    Queue('light_cpu_queue', Exchange('light_cpu_queue'), routing_key='light_cpu_queue'),
)

# 4. ROUTING OTOMATIS: Mesin pemisah jalan
# Semua tugas ekstraksi Marker wajib masuk GPU queue, sisanya masuk CPU queue
celery_app.conf.task_routes = {
    'app.worker.tasks.run_marker_task': {'queue': 'heavy_gpu_queue'},
    'app.worker.tasks.process_dom_and_daisy_task': {'queue': 'light_cpu_queue'},
}

# 5. PENGATURAN STABILITAS PRODUKSI (Wajib untuk WSL2)
celery_app.conf.update(
    task_acks_late=True,          # Cegah task hilang jika worker tiba-tiba mati/OOM di tengah jalan
    worker_prefetch_multiplier=1, # Paksa worker hanya mengambil 1 task dalam satu waktu (Sangat krusial untuk GPU)
    task_track_started=True,      # Melacak status "STARTED" untuk dimunculkan di UI nanti
    result_expires=86400,         # Hapus hasil dari memori Redis setelah 24 jam (Garbage Collection awal)
)