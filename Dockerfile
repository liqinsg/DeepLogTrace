FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HOME=/home/app \
    HF_HOME=/home/app/.cache/huggingface

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --system app \
    && useradd --system --gid app --create-home app \
    && mkdir -p /app/data/logs /app/data/vector_db /home/app/.cache/huggingface \
    && chown -R app:app /app /home/app

COPY requirements.txt .
RUN python -m pip install --upgrade pip \
    && python -m pip install --index-url https://download.pytorch.org/whl/cpu "torch>=2.3.0" \
    && python -m pip install -r requirements.txt

COPY --chown=app:app . .

USER app

EXPOSE 8501 8123

CMD ["uvicorn", "app.api:app", "--host", "0.0.0.0", "--port", "8123"]
