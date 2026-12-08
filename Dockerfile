# One image for localhost and any container cloud (Render, Cloud Run, ...).
# Configure with environment variables only; see .env.example.
FROM python:3.14-slim@sha256:f57c4c23b985d95deea5bc5249e2f9c8a512b4cc9d5d3fd31900cbd2f5f0a604
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 RESEARCHROOTS_ROOT=/app HOST=0.0.0.0 PORT=8000 STATE_DIR=/app/state
WORKDIR /app
COPY requirements.lock pyproject.toml ./
RUN pip install --no-cache-dir -r requirements.lock
COPY src ./src
COPY config ./config
COPY data/snapshots ./data/snapshots
COPY evaluation ./evaluation
COPY frontend ./frontend
COPY experiments/stage41_qwen_frozen/evaluation_results.json ./experiments/stage41_qwen_frozen/
COPY experiments/sprint_compact_frozen_v2/evaluation_results.json ./experiments/sprint_compact_frozen_v2/
RUN pip install --no-cache-dir --no-deps . && useradd --uid 10001 --create-home app && mkdir /app/state && chown app /app/state
USER app
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import os,urllib.request;urllib.request.urlopen(f'http://127.0.0.1:{os.environ[\"PORT\"]}/health',timeout=4)"
CMD ["python", "-m", "researchroots.app"]
