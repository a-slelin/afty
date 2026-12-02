# Единый образ для всех сервисов: docker build --build-arg SERVICE=auth -f services/Dockerfile .
FROM python:3.11-slim

ARG SERVICE
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /srv

COPY services/${SERVICE}/requirements.txt /tmp/requirements.txt
RUN pip install -r /tmp/requirements.txt

COPY libs/affinity_common /tmp/affinity_common
RUN pip install /tmp/affinity_common && rm -rf /tmp/affinity_common

COPY services/${SERVICE}/ /srv/

EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --start-period=20s --retries=5 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')"

# Миграции при старте, затем приложение. Шлюз отдаёт сервис по /api/... — отсюда root-path.
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --root-path /api --proxy-headers --forwarded-allow-ips='*'"]
