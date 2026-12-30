# syntax=docker/dockerfile:1

# Lakshmi, on LiveKit Cloud. It follows LiveKit's own template:
# https://docs.livekit.io/deploy/agents/builds/
# No key is in this file. LiveKit adds them when it starts her.
FROM ghcr.io/astral-sh/uv:python3.13-bookworm-slim AS base
ENV PYTHONUNBUFFERED=1
ENV UV_COMPILE_BYTECODE=1

FROM base AS build
RUN apt-get update && apt-get install -y gcc g++ python3-dev \
  && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-default-groups
COPY agent ./agent

FROM base
RUN adduser --disabled-password --gecos "" --home /app --shell /sbin/nologin \
  --uid 10001 appuser
WORKDIR /app
COPY --from=build --chown=appuser:appuser /app /app
USER appuser
# The backend asks for her by this name, which is in render.yaml too.
ENV LAKSHMI_NAME=lakshmi-online
CMD ["uv", "run", "--no-sync", "-m", "agent", "start"]
