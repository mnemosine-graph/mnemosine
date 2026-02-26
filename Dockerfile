FROM python:3.12-slim

WORKDIR /app

RUN apt-get update && apt-get install -y \
    libpq-dev gcc \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml .
RUN pip install uv && uv pip install --system -e ".[dev]"

COPY . .

CMD ["sh", "-c", "python -m mnemosine.db.init && uvicorn mnemosine.api.main:app --host 0.0.0.0 --port 8000"]
