FROM python:3.13.7-slim
WORKDIR /app
ENV PYTHONPATH=/app/src PYTHONDONTWRITEBYTECODE=1
COPY requirements-dev.txt .
RUN pip install --no-cache-dir -r requirements-dev.txt
COPY . .
CMD ["sh", "-c", "python -m pytest -q -p no:cacheprovider && python -m bondengine.cli data/sample.json && python scripts/benchmark.py"]
