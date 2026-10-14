# syntax=docker/dockerfile:1.7
# Open Market Flow backend image. Build context: repository root.
ARG PYTHON_VERSION=3.12
ARG UV_VERSION=0.13.1

FROM ghcr.io/astral-sh/uv:${UV_VERSION} AS uv

# ---- build: resolve the locked environment into /app/.venv -------------------
FROM python:${PYTHON_VERSION}-slim AS build
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/app/.venv
WORKDIR /app/backend
COPY backend/pyproject.toml backend/uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-install-project
COPY backend/ ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-editable

# ---- runtime ------------------------------------------------------------------
FROM python:${PYTHON_VERSION}-slim AS runtime
RUN apt-get update \
 && apt-get install -y --no-install-recommends tzdata \
 && rm -rf /var/lib/apt/lists/* \
 && groupadd --system --gid 10001 omf \
 && useradd --system --uid 10001 --gid omf --home-dir /app --no-create-home --shell /usr/sbin/nologin omf
ENV PATH=/app/.venv/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    TZ=Asia/Kolkata \
    HOME=/tmp \
    OMF_CONFIG_DIR=/app/config \
    OMF_TRUST_PROXY=1
WORKDIR /app
COPY --from=build /app/.venv /app/.venv
COPY config/ /app/config/
COPY data/ /app/data/
COPY scripts/ /app/scripts/
COPY backend/docker-entrypoint.sh /usr/local/bin/omf-entrypoint
RUN chmod 0755 /usr/local/bin/omf-entrypoint \
 && mkdir -p /app/var \
 && chown omf:omf /app/var
USER omf:omf
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=5s --start-period=30s --retries=4 \
  CMD python -c "import sys, urllib.request; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4).status == 200 else 1)"
ENTRYPOINT ["omf-entrypoint"]
CMD ["omf", "serve", "--host", "0.0.0.0", "--port", "8000"]
