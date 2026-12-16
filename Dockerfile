FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY requirements.txt requirements.lock ./
COPY tools/lock_requirements.py tools/
RUN python tools/lock_requirements.py --check --base-only \
    && pip install --disable-pip-version-check --no-cache-dir --only-binary=:all: --require-hashes -r requirements.lock \
    && pip check

COPY main main
COPY website website
COPY static static
COPY tools tools
COPY manage.py .

EXPOSE 8000
# shortcut: встроенный сервер Django годится для локального/лабораторного запуска; для публичного доступа — gunicorn + reverse proxy
CMD ["sh", "-c", "python manage.py migrate --noinput && python manage.py runserver 0.0.0.0:8000"]
