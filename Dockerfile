# The ready-made package. GitHub builds it for each release (.github/workflows/release.yml).
# To build your own:  docker build -t ghcr.io/fennlands/waraqa:latest .
FROM python:3.12-slim
WORKDIR /app
# FriBiDi lets the cover shape Arabic headlines properly.
RUN apt-get update && apt-get install -y --no-install-recommends libfribidi0 && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir --root-user-action=ignore -r requirements.txt
COPY waraqa ./waraqa
COPY assets ./assets
COPY config.example.toml LICENSE start.py ./
# Settings, issues and updates live in /data. WARAQA_REPO is where "Check for an update" looks.
ENV WARAQA_CONFIG=/data/config.toml WARAQA_DATA=/data WARAQA_PACKAGED=1 WARAQA_REPO=fennlands/waraqa PYTHONUNBUFFERED=1
VOLUME /data
EXPOSE 8423
CMD ["python", "start.py"]
