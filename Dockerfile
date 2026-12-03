FROM python:3.12-slim AS dashboard
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
RUN useradd --create-home --uid 10001 app
# The research dashboard is a self-contained HTML file; serve the reports folder as-is.
COPY --chown=app:app reports/ ./reports/
USER app
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/requests_dashboard.html', timeout=4)"
CMD ["python", "-m", "http.server", "8080", "--bind", "0.0.0.0", "--directory", "reports"]

FROM python:3.12-slim AS pipeline
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY --chown=app:app . .
USER app
CMD ["python", "run_pipeline.py", "--reports-only"]

FROM pipeline AS live
EXPOSE 8600
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8600/api/config', timeout=4)"
CMD ["python", "run_live.py", "--host", "0.0.0.0", "--port", "8600", "--no-browser"]
