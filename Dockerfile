# Backend production image for 码帮智 · 教育智能体平台
# Tuned for Tencent Cloud Lighthouse Ubuntu 4C4G with local BGE-M3 ONNX (mounted at /app/models/bge-m3).

FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    OMP_NUM_THREADS=2

WORKDIR /app

# Install runtime dependencies (core + MySQL auth cryptography + local BGE-M3 ONNX CPU)
COPY requirements.txt ./
RUN pip install --upgrade pip \
    && pip install -r requirements.txt \
    && pip install "cryptography>=42.0" "onnxruntime>=1.18" "tokenizers>=0.19" "numpy>=1.26,<3.0"

# Copy application source (models/ and storage/ are mounted as volumes at runtime)
COPY api ./api
COPY shared ./shared
COPY contexts ./contexts
COPY data ./data
COPY scripts ./scripts
COPY alembic ./alembic
COPY alembic.ini ./alembic.ini
COPY deploy/backend/entrypoint.sh /usr/local/bin/mbz-entrypoint.sh

RUN sed -i 's/\r$//' /usr/local/bin/mbz-entrypoint.sh \
    && chmod +x /usr/local/bin/mbz-entrypoint.sh \
    && mkdir -p /app/storage/teaching /app/storage/knowledge /app/models

EXPOSE 8008

ENTRYPOINT ["/usr/local/bin/mbz-entrypoint.sh"]
