ARG NODE_IMAGE=node:24.19.0-bookworm-slim@sha256:a9f5f7c91a432850b2a8a7797adf5eadb6c733ceed61167806cee7ea7fbc29df
ARG PYTHON_IMAGE=python:3.12.16-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64

FROM ${NODE_IMAGE} AS frontend
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/index.html frontend/tsconfig.json frontend/vite.config.ts ./
COPY frontend/src/ ./src/
RUN VITE_GHOSTFORECAST_DEMO_MODE=precomputed npm run build \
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

FROM ${PYTHON_IMAGE} AS production
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8080
COPY deployment/runtime.lock /app/runtime.lock
RUN pip install --disable-pip-version-check --no-cache-dir --only-binary=:all: --require-hashes -r runtime.lock \
    && pip check
COPY deployment/bundle.py deployment/serve.py /app/deployment/
COPY backend/ghostforecast/investigator.py /app/ghostforecast/
COPY LICENSE /app/LICENSE
COPY --from=frontend /build/dist /app/static
COPY --from=data /verified /app/bundle
USER 65532:65532
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 \
  CMD ["python", "-c", "import os, urllib.request; host = os.environ.get('GHOSTFORECAST_ALLOWED_HOSTS', 'localhost').split(',')[0].strip(); url = f\"http://127.0.0.1:{os.environ['PORT']}/api/health\"; urllib.request.urlopen(urllib.request.Request(url, headers={'Host': host}), timeout=2).close()"]
CMD ["python", "-m", "deployment.serve"]
