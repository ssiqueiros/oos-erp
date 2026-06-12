FROM python:3.12-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    curl \
    libpango-1.0-0 \
    libpangoft2-1.0-0 \
    fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --upgrade pip pip-tools

COPY requirements.in requirements-dev.in ./
RUN pip-compile requirements.in -o requirements.txt --resolver=backtracking \
    && pip-compile requirements-dev.in -o requirements-dev.txt --resolver=backtracking \
    && pip install -r requirements.txt -r requirements-dev.txt

COPY . .

RUN useradd -m -u 1000 oos && chown -R oos:oos /app
USER oos

EXPOSE 8000

CMD ["python", "manage.py", "runserver", "0.0.0.0:8000"]
