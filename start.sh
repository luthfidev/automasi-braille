#!/bin/bash

echo "Menjalankan program Automasi Braille..."

WIN_PATH=$(wslpath -w "$PWD")
PROFILE_NAME="Ubuntu"

(cd /mnt/c && cmd.exe /c "wt.exe" -w last \
  -p "$PROFILE_NAME" -d "$WIN_PATH" --title "API FASTAPI" --suppressApplicationTitle \
  wsl.exe -e bash -c "source .venv/bin/activate && uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload || bash" \
\; split-pane -V \
  -p "$PROFILE_NAME" -d "$WIN_PATH" --title "WORKER GPU (MARKER)" --suppressApplicationTitle \
  wsl.exe -e bash -c "source .venv/bin/activate && celery -A app.core.celery_app worker -Q heavy_gpu_queue --concurrency=1 --loglevel=info || bash" \
\; split-pane -H \
  -p "$PROFILE_NAME" -d "$WIN_PATH" --title "CELERY BEAT (GC)" --suppressApplicationTitle \
  wsl.exe -e bash -c "source .venv/bin/activate && celery -A app.core.celery_app beat -s data/celerybeat-schedule --loglevel=info || bash" \
\; move-focus first \
\; split-pane -H \
  -p "$PROFILE_NAME" -d "$WIN_PATH" --title "WORKER CPU (DAISY)" --suppressApplicationTitle \
  wsl.exe -e bash -c "source .venv/bin/activate && celery -A app.core.celery_app worker -Q light_cpu_queue --concurrency=4 --loglevel=info || bash" \
\; move-focus first)