# --- Build del frontend ---------------------------------------------------------------
FROM node:22-alpine AS frontend
WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
# Il titolo viene incorporato nella build (Vite legge VITE_* in fase di build)
ARG VITE_SITE_TITLE="Aule del Dipartimento"
ENV VITE_SITE_TITLE=${VITE_SITE_TITLE}
RUN npm run build

# --- Backend ----------------------------------------------------------------------------
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    DATABASE_URL=sqlite:////data/aule.db \
    LOCK_FILE=/data/sync.lock \
    FRONTEND_DIST=/app/frontend/dist \
    FORWARDED_ALLOW_IPS=*

WORKDIR /app/backend
COPY backend/requirements.txt ./
RUN pip install -r requirements.txt
COPY backend/ ./
COPY --from=frontend /frontend/dist /app/frontend/dist

RUN mkdir -p /data
VOLUME /data
EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
