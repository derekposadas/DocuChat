# ---------- 1. Frontend (React + Vite) ----------
FROM node:22-slim AS frontend
WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build -- --outDir /static

# ---------- 2. Backend (FastAPI) ----------
FROM python:3.12-slim
# Hugging Face Spaces ejecuta el contenedor con el usuario 1000
RUN useradd --create-home --uid 1000 app
WORKDIR /app
ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    FASTEMBED_CACHE_PATH=/app/modelos

COPY backend/pyproject.toml ./
RUN mkdir app && touch app/__init__.py && pip install ".[embeddings]" && rm -rf app

# Descarga el modelo de embeddings al construir la imagen, para que el arranque sea rápido
ARG DESCARGAR_MODELO=1
RUN if [ "$DESCARGAR_MODELO" = "1" ]; then python -c "from fastembed import TextEmbedding; \
    TextEmbedding('sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2')"; fi

COPY backend/app ./app
COPY backend/datos ./datos
COPY --from=frontend /static ./static
RUN mkdir -p /app/modelos && chown -R app /app/modelos
USER app

ENV PORT=7860
EXPOSE 7860
CMD uvicorn app.main:crear_app --factory --host 0.0.0.0 --port $PORT --proxy-headers --forwarded-allow-ips '*'
