FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOME=/data
WORKDIR /app
COPY requirements*.txt ./
RUN pip install --no-cache-dir -r requirements-dashboard.txt \
    && mkdir /data && chown 10001:10001 /data
COPY --chown=10001:10001 src/__init__.py src/data_fetcher.py ./src/
COPY --chown=10001:10001 dashboard ./dashboard
COPY --chown=10001:10001 config/dashboard.yaml config/settings.yaml ./config/
ARG MARKTRADAR_VERSION=
ENV MARKTRADAR_VERSION=$MARKTRADAR_VERSION
USER 10001:10001
CMD ["python", "-m", "uvicorn", "dashboard.app:app", "--host", "0.0.0.0", "--port", "8090", "--no-access-log"]
