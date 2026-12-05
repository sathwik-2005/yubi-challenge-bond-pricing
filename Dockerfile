FROM python:3.13.7-slim
WORKDIR /app
ENV PYTHONPATH=/app/src PYTHONDONTWRITEBYTECODE=1
COPY . .
CMD ["sh", "-c", "python -m unittest discover -s tests -v && python -m bondengine.cli data/sample.json && python scripts/benchmark.py"]
