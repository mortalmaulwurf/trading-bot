FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY src ./src
COPY config ./config
# Cache and results live in /app/data (mount a volume there).
VOLUME /app/data
CMD ["python", "-m", "src.weekly_scan"]
