# StoryWorld AI - image de déploiement de production
FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright

WORKDIR /app

# Dépendances système pour Pillow, ReportLab et Chromium (rendu SVG)
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    curl \
    libjpeg62-turbo-dev \
    zlib1g-dev \
    libfreetype6-dev \
    liblcms2-dev \
    libwebp-dev \
    libharfbuzz0b \
    libfribidi0 \
    libgl1 \
    libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

# Installer le projet puis le navigateur utilisé pour rasteriser les SVG
COPY pyproject.toml ./
COPY src/ ./src/
RUN pip install --upgrade pip && \
    pip install . && \
    playwright install --with-deps chromium

# Données et répertoires d'écriture
COPY data/ /app/data/
RUN mkdir -p /app/data/media /app/data/lab /app/data/exports

EXPOSE 8000

CMD ["uvicorn", "storyworld.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
