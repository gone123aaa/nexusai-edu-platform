#!/usr/bin/env sh
set -eu

echo "[mbz] Running Alembic migrations..."
alembic upgrade head

echo "[mbz] Ensuring initial admin accounts exist..."
python scripts/init_db.py

WORKERS="${UVICORN_WORKERS:-1}"
echo "[mbz] Starting uvicorn on 0.0.0.0:8008 with ${WORKERS} workers..."
exec uvicorn api.main:app \
    --host 0.0.0.0 \
    --port 8008 \
    --workers "${WORKERS}" \
    --proxy-headers \
    --forwarded-allow-ips='*'
