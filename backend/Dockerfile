FROM python:3.11-slim

WORKDIR /code

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Download the small embedding model at build time
RUN python -c "from chromadb.utils.embedding_functions import DefaultEmbeddingFunction as F; F()(['warm up'])"

COPY alembic.ini .
COPY alembic ./alembic
COPY app ./app
COPY evals ./evals
COPY scripts ./scripts

CMD ["sh", "-c", "alembic upgrade head && python -m scripts.prepare_demo && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
