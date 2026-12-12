# ---------- 1. Frontend (React + Vite) ----------
FROM node:22-slim AS frontend
WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build -- --outDir /static

# ---------- 2. Backend (FastAPI) ----------
FROM python:3.12-slim
RUN useradd --create-home --uid 1000 app
WORKDIR /app
ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    FASTEMBED_CACHE_PATH=/app/modelos

# MODELO_LOCAL=1 instala FastEmbed y descarga el modelo de embeddings en la imagen
# (EMBEDDINGS=fastembed, ~1 GB de RAM). Por defecto se usan los embeddings de la API de
# Gemini, y la imagen cabe en los planes gratuitos de 512 MB.
ARG MODELO_LOCAL=0
COPY backend/pyproject.toml ./
RUN mkdir app && touch app/__init__.py \
    && if [ "$MODELO_LOCAL" = "1" ]; then pip install ".[embeddings]"; else pip install .; fi \
    && rm -rf app
RUN if [ "$MODELO_LOCAL" = "1" ]; then python -c "from fastembed import TextEmbedding; \
    TextEmbedding('sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2')"; fi

COPY backend/app ./app
COPY backend/datos ./datos
COPY --from=frontend /static ./static
RUN mkdir -p /app/modelos && chown -R app /app/modelos
USER app

# Render indica el puerto en la variable PORT
ENV PORT=7860
EXPOSE 7860
CMD uvicorn app.main:crear_app --factory --host 0.0.0.0 --port $PORT --proxy-headers --forwarded-allow-ips '*'
