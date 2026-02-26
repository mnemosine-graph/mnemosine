FROM python:3.12-slim

WORKDIR /app

RUN apt-get update && apt-get install -y \
    libpq-dev gcc \
    && rm -rf /var/lib/apt/lists/*

COPY . .
RUN pip install "uv==0.5.26" && uv sync --frozen --extra dev

CMD ["sh", "-c", "python -m mnemosine.db.init && uvicorn mnemosine.api.main:app --host 0.0.0.0 --port 8000"]
