FROM python:3.13-slim
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg espeak-ng libsndfile1 fonts-dejavu-core curl \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
# Kokoro voice model (Apache-2.0), downloaded at build time so the container works offline
RUN python -c "from ytauto.production.tts import ensure_models; ensure_models()"
ENV YTAUTO_DATA_DIR=/data PYTHONUNBUFFERED=1
VOLUME /data
EXPOSE 8080
HEALTHCHECK --interval=5m --timeout=10s CMD curl -fs http://localhost:8080/health || exit 1
CMD ["python", "-m", "ytauto.cli", "dashboard", "--scheduler", "--port", "8080"]
