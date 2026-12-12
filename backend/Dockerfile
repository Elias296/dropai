# DropAI backend (FastAPI). Not tested in this repository yet – see README, section "Docker".
FROM python:3.12-slim

# FFmpeg renders the short videos; fonts give Pillow readable text on generated images.
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev

COPY app ./app

ENV DROPAI_DATA_DIR=/data \
    DROPAI_HOST=0.0.0.0 \
    PATH="/app/.venv/bin:$PATH"
VOLUME ["/data"]
EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
