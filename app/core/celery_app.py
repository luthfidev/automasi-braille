import os
from celery import Celery
from celery.schedules import crontab
from kombu import Queue, Exchange
from dotenv import load_dotenv

load_dotenv()

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")

celery_app = Celery(
    "automasi_braille",
    broker=REDIS_URL,
    backend=REDIS_URL,
    include=['app.worker.tasks']
)

# Isolasi antrean GPU dan CPU
celery_app.conf.task_queues = (
    Queue('heavy_gpu_queue', Exchange('heavy_gpu_queue'), routing_key='heavy_gpu_queue'),
    Queue('light_cpu_queue', Exchange('light_cpu_queue'), routing_key='light_cpu_queue'),
)

# Routing task per antrean
celery_app.conf.task_routes = {
    'app.worker.tasks.run_marker_task': {'queue': 'heavy_gpu_queue'},
    'app.worker.tasks.process_dom_and_daisy_task': {'queue': 'light_cpu_queue'},
}

# Konfigurasi worker untuk stabilitas WSL2
celery_app.conf.update(
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_track_started=True,
    result_expires=86400,
    
    timezone='Asia/Jakarta',
    enable_utc=False,
)

# Jadwal garbage collection
celery_app.conf.beat_schedule = {
    'daily-garbage-collection': {
        'task': 'app.worker.tasks.periodic_garbage_collection',
        'schedule': crontab(minute=0, hour=0),
    },
}