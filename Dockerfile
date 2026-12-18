
# ==========================================
# Stage 1: Build React + Vite frontend
# ==========================================
FROM node:22-alpine AS frontend-builder

WORKDIR /app/frontend

COPY frontend/package*.json ./
RUN npm ci

COPY frontend/ ./
RUN npm run build


# ==========================================
# Stage 2: Python backend + frontend
# ==========================================
FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PORT=10000

# Install backend dependencies
COPY backend/requirements.txt ./requirements.txt

RUN pip install --no-cache-dir -r requirements.txt

# Copy backend application
COPY backend/app ./app

# Copy frontend production build
COPY --from=frontend-builder \
     /app/frontend/dist \
     ./frontend/dist

# Create persistent data directory
RUN mkdir -p /var/data

EXPOSE 10000

# IMPORTANT:
# Assumes backend/app/main.py exposes a FastAPI
# instance named "app".
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-10000}"]
