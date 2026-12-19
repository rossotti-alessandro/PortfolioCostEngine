# FeeLens demo: one container, API + built UI on port 8000. SYNTHETIC data only on any public deployment.
FROM node:22-slim AS ui
WORKDIR /app/frontend
RUN corepack enable
COPY frontend/package.json frontend/pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile
COPY frontend/ ./
RUN pnpm exec vite build

FROM python:3.12-slim
# Tesseract (eng/ita/deu/fra) for scanned statements; ocrmypdf is called as a CLI, never imported.
RUN apt-get update && apt-get install -y --no-install-recommends \
      tesseract-ocr tesseract-ocr-eng tesseract-ocr-ita tesseract-ocr-deu tesseract-ocr-fra \
      ghostscript qpdf libmagic1 \
    && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:0.9.5 /uv /usr/local/bin/uv
WORKDIR /app
COPY backend/pyproject.toml backend/uv.lock backend/README.md backend/
RUN cd backend && uv sync --frozen --no-dev --extra layout --no-install-project
# Page layout model (SC-5.40, Apache-2.0): fetched once here at a pinned revision, never at run time.
# Kept outside PCE_DATA_DIR so a mounted data volume does not hide it. Used only with >= 1 GB of memory.
ARG HERON=https://huggingface.co/docling-project/docling-layout-heron-onnx/resolve/40bde044036bb181c130ddf6c51792187268748f
RUN mkdir -p /app/models/heron && cd /app/models/heron && for f in model.onnx config.json; do \
      python -c "import sys,urllib.request; urllib.request.urlretrieve(sys.argv[1], sys.argv[2])" "$HERON/$f" "$f"; \
    done
COPY backend/ backend/
COPY data/ data/
RUN cd backend && uv sync --frozen --no-dev --extra layout
COPY --from=ui /app/frontend/dist frontend/dist
# OMP_THREAD_LIMIT=1: Tesseract threads thrash on small shared CPUs (free tiers).
ENV PCE_DATA_DIR=/app/var PCE_ALLOW_EXTERNAL_AI=false PCE_LAYOUT_MODEL=/app/models/heron/model.onnx PORT=8000 OMP_THREAD_LIMIT=1
EXPOSE 8000
# --proxy-headers: behind Render's proxy the client address (login throttling) comes from X-Forwarded-For.
CMD ["sh", "-c", "cd backend && exec .venv/bin/uvicorn pce.serve:app --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips '*' --no-server-header"]
