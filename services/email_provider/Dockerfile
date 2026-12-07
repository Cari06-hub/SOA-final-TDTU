FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY provider ./provider
EXPOSE 9000
HEALTHCHECK --interval=10s --timeout=3s --retries=5 CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:9000/health')" || exit 1
# 1 worker: trạng thái idempotency / rate limit được giữ trong bộ nhớ của tiến trình
CMD ["uvicorn", "provider.main:app", "--host", "0.0.0.0", "--port", "9000", "--no-access-log"]
