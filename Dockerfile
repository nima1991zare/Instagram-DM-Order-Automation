FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /srv/app

# system deps for Pillow (instagrapi dependency)
RUN apt-get update && apt-get install -y --no-install-recommends \
        libjpeg62-turbo zlib1g && \
    rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .

# session files & sqlite live here; mount it as a volume
RUN mkdir -p /srv/app/data && chmod 700 /srv/app/data

# generate the xlsx template artifact at build time
RUN python -m scripts.make_template

CMD ["python", "main.py"]
