FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 TZ=Asia/Tehran UNIDESK_DATA=/data PLAYWRIGHT_BROWSERS_PATH=/opt/browsers
WORKDIR /app
COPY requirements.txt requirements-push.txt ./
RUN pip install --no-cache-dir -r requirements.txt -r requirements-push.txt && python -m playwright install --with-deps chromium && rm -rf /var/lib/apt/lists/* && useradd --create-home --uid 10001 desk && install -d -o desk -g desk -m 700 /data && chmod -R a+rX /opt/browsers
COPY *.py *.html ./
COPY static ./static
COPY portal ./portal
COPY migrations ./migrations
COPY tests/postgres_check.py ./tests/postgres_check.py
USER desk
CMD ["uvicorn","main:app","--host","0.0.0.0","--port","8766","--workers","1","--no-access-log","--ws-max-size","4096","--ws-max-queue","4"]
