# --- frontend build ---
FROM node:24-slim AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# --- backend runtime ---
FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PYTHONUNBUFFERED=1
WORKDIR /app/backend
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY backend/ ./
COPY lessons/ /app/lessons/
COPY --from=web /web/dist /app/frontend/dist
RUN useradd --system --uid 10001 app && mkdir -p /app/data && chown app /app/data
USER app
ENV EI_DATABASE_URL=sqlite:////app/data/emergent.db
# Reported by /api/health; set by deploy/auto-update.sh (compose passes GIT_SHA through).
ARG GIT_SHA=dev
ENV EI_BUILD_SHA=$GIT_SHA
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health')"
CMD ["/app/backend/.venv/bin/uvicorn", "app.main:factory", "--factory", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
