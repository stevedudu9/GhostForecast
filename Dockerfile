ARG NODE_IMAGE=node:24.19.0-bookworm-slim@sha256:a9f5f7c91a432850b2a8a7797adf5eadb6c733ceed61167806cee7ea7fbc29df
ARG PYTHON_IMAGE=python:3.12.16-slim-trixie@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

FROM ${NODE_IMAGE} AS frontend-source
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/index.html frontend/tsconfig.json frontend/vite.config.ts ./
COPY frontend/src/ ./src/

FROM frontend-source AS frontend
RUN VITE_GHOSTFORECAST_DEMO_MODE=precomputed npm run build \
    && mkdir -p dist/licenses \
    && for package in react react-dom scheduler plotly.js-basic-dist-min @fontsource-variable/instrument-sans; do \
         cp "node_modules/${package}/LICENSE" "dist/licenses/${package##*/}.txt"; \
       done

FROM frontend-source AS frontend-live
RUN GHOSTFORECAST_LIVE_BUILD=1 VITE_GHOSTFORECAST_DEMO_MODE=precomputed npm run build \
    && mkdir -p dist/licenses \
    && for package in react react-dom scheduler plotly.js-basic-dist-min @fontsource-variable/instrument-sans; do \
         cp "node_modules/${package}/LICENSE" "dist/licenses/${package##*/}.txt"; \
       done

FROM ${PYTHON_IMAGE} AS data
WORKDIR /build
COPY deployment/bundle.py deployment/bundle.py
COPY release/demo-v1.zip /build/demo-v1.zip
ARG DEMO_BUNDLE_SHA256
RUN python -m deployment.bundle unpack demo-v1.zip /verified --sha256 "${DEMO_BUNDLE_SHA256}"

FROM ${PYTHON_IMAGE} AS runtime-base
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8080
RUN apt-get update \
    && apt-get install -y --no-install-recommends --only-upgrade 'libzstd1=1.5.7+dfsg-1+deb13u1' \
    && rm -rf /var/lib/apt/lists/*
COPY deployment/runtime.lock /app/runtime.lock
RUN pip install --disable-pip-version-check --no-cache-dir --only-binary=:all: --require-hashes -r runtime.lock \
    && pip check
COPY deployment/bundle.py deployment/serve.py /app/deployment/
COPY backend/ghostforecast/investigator.py backend/ghostforecast/scenario_*.py backend/ghostforecast/statistical.py backend/ghostforecast/model_ids.py backend/ghostforecast/vulnerability*.py /app/ghostforecast/
COPY LICENSE /app/LICENSE
COPY --from=data /verified /app/bundle
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=8s --start-period=30s --retries=3 \
  CMD ["python", "-c", "import os, socket; host = os.environ.get('GHOSTFORECAST_ALLOWED_HOSTS', 'localhost').split(',')[0].strip(); sock = socket.create_connection(('127.0.0.1', int(os.environ['PORT'])), timeout=5); sock.sendall(f'GET /api/health HTTP/1.1\\r\\nHost: {host}\\r\\nConnection: close\\r\\n\\r\\n'.encode()); raise SystemExit(sock.makefile('rb').readline().split()[1:2] != [b'200'])"]

FROM runtime-base AS live
ENV OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/*
COPY deployment/custom-requirements.txt /app/custom-requirements.txt
RUN pip install --disable-pip-version-check --no-cache-dir --only-binary=:all: -r custom-requirements.txt && pip check
COPY backend/ghostforecast/__init__.py backend/ghostforecast/custom_*.py backend/ghostforecast/lightgbm_model.py /app/ghostforecast/
COPY deployment/serve_live.py /app/deployment/
COPY --from=frontend-live /build/dist /app/static
USER 65532:65532
CMD ["python", "-m", "deployment.serve_live"]

# Keep the lightweight target last so existing default Docker and Render builds still select it.
FROM runtime-base AS production
COPY --from=frontend /build/dist /app/static
USER 65532:65532
CMD ["python", "-m", "deployment.serve"]
