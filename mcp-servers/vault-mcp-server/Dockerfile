FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app/ ./app/

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    HOST=0.0.0.0 \
    PORT=8090 \
    LOG_LEVEL=INFO \
    MCP_CONNECT_TIMEOUT=10

EXPOSE 8090

CMD ["python", "-m", "app.main"]
