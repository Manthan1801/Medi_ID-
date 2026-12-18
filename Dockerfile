# Stage 1: Build React + Vite production frontend
FROM node:20-alpine AS frontend-builder
WORKDIR /frontend
COPY frontend/package*.json ./
RUN npm ci
COPY frontend ./
RUN npm run build

# Stage 2: Python FastAPI + OpenCV + RapidOCR + SPA static server (Hugging Face Spaces compatible)
FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    libgl1 \
    libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

# Create non-root user (UID 1000) required by Hugging Face Spaces
RUN useradd -m -u 1000 user

WORKDIR /app

COPY backend/requirements.txt ./backend/requirements.txt
COPY ai-service/requirements.txt ./ai-service/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt -r ai-service/requirements.txt email-validator

COPY backend ./backend
COPY ai-service ./ai-service
COPY --from=frontend-builder /frontend/dist ./frontend/dist

RUN mkdir -p /app/data /app/backend/storage_private && chown -R user:user /app

USER user

ENV HOME=/home/user \
    PATH=/home/user/.local/bin:$PATH \
    PYTHONPATH=/app/backend:/app/ai-service \
    PORT=7860 \
    MEDI_ID_ENV=staging \
    DATABASE_URL=sqlite+aiosqlite:////app/data/medi_id.db \
    PRIVATE_STORAGE_DIR=/app/backend/storage_private \
    GEMINI_VISION_MODE=parallel \
    GEMINI_VISION_MODEL=gemini-3.5-flash-lite \
    GEMINI_VISION_TIMEOUT_SEC=8

EXPOSE 7860

CMD ["sh", "-c", "uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port ${PORT:-7860}"]
