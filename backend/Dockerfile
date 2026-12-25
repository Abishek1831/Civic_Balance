FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /workspace

# Install minimal system dependencies for psycopg/argon2/ortools
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    libgomp1 \
    && rm -rf /var/lib/apt/lists/*

# Copy pinned dependencies first for layer caching
COPY backend/requirements.txt /workspace/backend/requirements.txt
RUN pip install --upgrade pip && pip install -r /workspace/backend/requirements.txt

# Copy backend code plus policy configs and synthetic datasets
COPY backend /workspace/backend
COPY config /workspace/config
COPY data /workspace/data

RUN useradd --create-home --uid 10001 appuser && chown -R appuser:appuser /workspace
USER appuser

WORKDIR /workspace/backend

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=25s --retries=3 \
    CMD sh -c 'curl -fsS "http://localhost:${PORT:-8000}/health" || exit 1'

CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
