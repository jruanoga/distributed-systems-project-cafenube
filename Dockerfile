# Una sola imagen para las APIs, los baristas, el modo central y el cliente de pruebas.
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY src/ ./src/
COPY loadgen/ ./loadgen/
COPY tests/ ./tests/
ENV PYTHONPATH=/app/src:/app \
    PYTHONUNBUFFERED=1
CMD ["uvicorn", "cafenube.api:app", "--host", "0.0.0.0", "--port", "8000", "--log-level", "warning"]
