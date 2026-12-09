FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    KEIHI_DATA_DIR=/data

WORKDIR /app
COPY pyproject.toml README.en.md LICENSE ./
COPY keihi keihi
RUN pip install --no-cache-dir .

RUN useradd --create-home app && mkdir -p /data && chown app /data
USER app
VOLUME ["/data"]
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=3s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health')" || exit 1
CMD ["ai-keihi", "--host", "0.0.0.0", "--port", "8000"]
