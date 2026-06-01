# syntax=docker/dockerfile:1

# ---- Stage 1: build the React/Vite frontend into static assets ----
FROM public.ecr.aws/docker/library/node:20-slim AS frontend
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json* ./
RUN npm install
COPY frontend/ ./
RUN npm run build   # emits /web/dist

# ---- Stage 2: Python API image, serving the built SPA ----
FROM public.ecr.aws/docker/library/python:3.11-slim

WORKDIR /app
COPY pyproject.toml ./
COPY agent ./agent
COPY api ./api
COPY skills ./skills

RUN pip install --no-cache-dir -e .

# Static frontend bundle (served by FastAPI when present — see api/main.py).
COPY --from=frontend /web/dist ./frontend/dist

ENV PYTHONUNBUFFERED=1
# Deployed defaults — overridable via task-definition environment variables.
ENV API_HOST=0.0.0.0 \
    API_PORT=8787 \
    STORE_BACKEND=dynamodb

EXPOSE 8787

CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8787"]
