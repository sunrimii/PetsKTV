# syntax=docker/dockerfile:1
FROM denoland/deno:2.9.9 AS web-deps
WORKDIR /app/project/web
COPY web/package.json web/deno.lock ./
RUN deno install --frozen
FROM web-deps AS frontend
COPY web/ ./
RUN deno task build

FROM python:3.14-alpine AS models
WORKDIR /app
COPY scripts/download_models.py scripts/download_models.py
RUN python scripts/download_models.py

FROM python:3.11-slim-bookworm AS base
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg libsndfile1 libgomp1 ca-certificates \
    && rm -rf /var/lib/apt/lists/*
COPY --from=web-deps /usr/bin/deno /usr/local/bin/deno
WORKDIR /app
COPY pyproject.toml uv.lock ./
FROM base AS dependencies
RUN apt-get update && apt-get install -y --no-install-recommends build-essential
ARG DEVICE=cpu
RUN --mount=from=ghcr.io/astral-sh/uv:0.13.17,source=/uv,target=/bin/uv \
    --mount=type=cache,target=/root/.cache/uv \
    UV_LINK_MODE=copy uv sync --locked --extra "${DEVICE}"

FROM base AS backend
COPY --from=dependencies /app/.venv /app/.venv
ENV PATH="/app/.venv/bin:${PATH}" PYTHONUNBUFFERED=1
COPY --from=models /app/.tools .tools/

WORKDIR /app/project

FROM backend AS workspace
RUN apt-get update && apt-get install -y --no-install-recommends \
    git openssh-client curl procps less ripgrep fzf fd-find jq bash-completion \
    && ln -s /usr/bin/fdfind /usr/local/bin/fd \
    && useradd --create-home --shell /bin/bash developer \
    && ln -s /app/project/data-dev /app/data \
    && rm -rf /var/lib/apt/lists/*
COPY --from=web-deps /app/project/web/package.json /app/project/web/deno.lock /app/
COPY --from=web-deps --chown=developer:developer /app/project/web/node_modules /app/node_modules
ENV VIRTUAL_ENV=/app/.venv PYTHONPYCACHEPREFIX=/tmp/python-cache
USER developer

FROM backend AS runtime
COPY --from=frontend /app/project/web/dist web/dist
COPY server/ server/
EXPOSE 8765
ENTRYPOINT ["python", "-m", "server.ktv.main", "--host", "0.0.0.0", "--port", "8765"]
