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
# TABLE_MODEL=1 (default) adds the table model (SC-5.50, Docling TableFormer, CPU PyTorch, ~1.5 GB larger image,
# reading needs >= 4 GB of memory or it stays off by itself). Build with --build-arg TABLE_MODEL=0 for a
# small host: the image then reads exactly as before.
ARG TABLE_MODEL=1
RUN if [ "$TABLE_MODEL" = 1 ]; then echo "--extra layout --extra docling" > /tmp/extras; \
    else echo "--extra layout" > /tmp/extras; fi \
    && cd backend && uv sync --frozen --no-dev $(cat /tmp/extras) --no-install-project
# Table model weights (TableFormer: CDLA-Permissive-2.0, Ale's OK 19 Dec; layout: Apache-2.0), at the
# revisions docling 2.148.0 pins. Fetched once here, never at run time (HF_HUB_OFFLINE in tablemodel).
RUN mkdir -p /app/models/docling && if [ "$TABLE_MODEL" = 1 ]; then \
      backend/.venv/bin/docling-tools models download -o /app/models/docling layout tableformer; fi
# Page layout model (SC-5.40, Apache-2.0): fetched once here at a pinned revision, never at run time.
# Kept outside PCE_DATA_DIR so a mounted data volume does not hide it. Used only with >= 1 GB of memory.
ARG HERON=https://huggingface.co/docling-project/docling-layout-heron-onnx/resolve/40bde044036bb181c130ddf6c51792187268748f
RUN mkdir -p /app/models/heron && cd /app/models/heron && for f in model.onnx config.json; do \
      python -c "import sys,urllib.request; urllib.request.urlretrieve(sys.argv[1], sys.argv[2])" "$HERON/$f" "$f"; \
    done
# Document search models (SC-21.4, docs/research/QA_SEARCH.md), 270 MB, fetched once here at pinned revisions,
# never at run time: multilingual-e5-small (MIT) and mmarco-mMiniLMv2-L12 (Apache-2.0). Used only with >= 2 GB.
ARG ENCODER=https://huggingface.co/intfloat/multilingual-e5-small/resolve/614241f622f53c4eeff9890bdc4f31cfecc418b3
ARG RERANKER=https://huggingface.co/cross-encoder/mmarco-mMiniLMv2-L12-H384-v1/resolve/1427fd652930e4ba29e8149678df786c240d8825
RUN mkdir -p /app/models/search/encoder /app/models/search/reranker && cd /app/models/search && \
    get() { python -c "import sys,urllib.request; urllib.request.urlretrieve(sys.argv[1], sys.argv[2])" "$1" "$2"; } && \
    get "$ENCODER/onnx/model_qint8_avx512_vnni.onnx" encoder/model.onnx && \
    get "$ENCODER/1_Pooling/config.json" encoder/pool.json && \
    get "$RERANKER/onnx/model_quint8_avx2.onnx" reranker/model.onnx && \
    for f in config.json tokenizer.json; do get "$ENCODER/$f" encoder/$f && get "$RERANKER/$f" reranker/$f || exit 1; done
COPY backend/ backend/
COPY data/ data/
RUN cd backend && uv sync --frozen --no-dev $(cat /tmp/extras)
COPY --from=ui /app/frontend/dist frontend/dist
# OMP_THREAD_LIMIT=1: Tesseract threads thrash on small shared CPUs (free tiers).
ENV PCE_DATA_DIR=/app/var PCE_ALLOW_EXTERNAL_AI=false PCE_LAYOUT_MODEL=/app/models/heron/model.onnx PORT=8000 \
    PCE_TABLE_MODEL_DIR=/app/models/docling PCE_SEARCH_MODELS=/app/models/search OMP_THREAD_LIMIT=1
# The app never runs as root (SC-11.34): the entrypoint hands the data folder to this user, then drops to it.
RUN useradd --uid 10001 --no-create-home --home-dir /tmp feelens
COPY deployment/entrypoint.sh /usr/local/bin/feelens-entrypoint
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=90s --start-interval=2s CMD ["python", "-c", \
  "import os,urllib.request as r; r.urlopen('http://127.0.0.1:'+os.environ['PORT']+'/api/health', timeout=4)"]
ENTRYPOINT ["feelens-entrypoint"]
# --proxy-headers: behind Render's proxy the client address (login throttling) comes from X-Forwarded-For.
CMD ["sh", "-c", "cd backend && exec .venv/bin/uvicorn pce.serve:app --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips '*' --no-server-header"]
