# Build context: thư mục gốc dự án (cần cả gateway/ và ui/)
FROM python:3.12-slim
WORKDIR /app
COPY gateway/gateway.py ./gateway.py
COPY ui ./ui
ENV UI_DIR=/app/ui
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --retries=5 CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8000/login.html')" || exit 1
CMD ["python", "-u", "gateway.py"]
