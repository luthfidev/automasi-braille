import os
from dotenv import load_dotenv
from celery import Celery

load_dotenv()

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")

celery_app = Celery(
    "braille_tasks", 
    broker=REDIS_URL, 
    backend=REDIS_URL,
    include=['app.tasks.worker']
)

celery_app.conf.worker_concurrency = 1