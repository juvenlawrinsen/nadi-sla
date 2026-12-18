# Build with the backend directory as the context.
FROM python:3.10-slim AS builder
WORKDIR /build
COPY pyproject.toml ./
COPY nadi/ ./nadi/
RUN python -m pip install --no-cache-dir --no-compile --target /app .

FROM python:3.10-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
WORKDIR /app
COPY --from=builder /app/ ./
COPY sql/ ./sql/
COPY benchmarks/latest.json ./benchmarks/latest.json

USER 10001:10001
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD ["python", "-c", "from urllib.request import urlopen; urlopen('http://127.0.0.1:8000/api/health', timeout=4).close()"]
CMD ["python", "-m", "uvicorn", "nadi.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
