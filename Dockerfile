# Stage 1: Build admin UI
FROM node:20-slim AS admin-build
WORKDIR /admin-ui
COPY admin-ui/package.json admin-ui/package-lock.json ./
RUN npm ci
COPY admin-ui/ ./
RUN npm run build

# Stage 2: Python app
FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.10.6 /uv /uvx /bin/

RUN apt-get update && apt-get install -y \
    libpq-dev gcc g++ \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY pyproject.toml uv.lock ./
COPY mnemosine mnemosine/
COPY --from=admin-build /admin-ui/dist admin-ui/dist/

ENV UV_NO_DEV=1
RUN uv sync --locked

CMD ["sh", "-c", "uv run python -m mnemosine.db.init && uv run uvicorn mnemosine.api.main:app --host 0.0.0.0 --port 8000"]
