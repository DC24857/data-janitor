# syntax=docker/dockerfile:1

# --- Etapa 1: compilar el frontend (React + Vite) -------------------------
FROM node:22-slim AS frontend
WORKDIR /build
COPY webapp/frontend/package.json webapp/frontend/package-lock.json ./
RUN npm ci
COPY webapp/frontend/ ./
RUN npm run build

# --- Etapa 2: aplicación FastAPI ------------------------------------------
FROM python:3.12-slim
WORKDIR /app

# Instalación de la herramienta (paquete data_janitor) primero para
# aprovechar la caché de capas.
COPY pyproject.toml README.md ./
COPY data_janitor/ ./data_janitor/
RUN pip install --no-cache-dir ".[web]"

# Código del webapp + frontend compilado en la etapa anterior.
COPY webapp/ ./webapp/
COPY --from=frontend /build/dist ./webapp/frontend/dist

# En Render/Railway el puerto llega en $PORT; fuera usa 8000.
ENV DJ_DATA_DIR=/tmp/.data \
    PYTHONUNBUFFERED=1
EXPOSE 8000
CMD ["sh", "-c", "uvicorn webapp.main:app --host 0.0.0.0 --port ${PORT:-8000}"]