FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

COPY pyproject.toml ./
COPY app ./app
COPY scripts ./scripts
RUN pip install --no-cache-dir .

COPY alembic.ini ./
COPY alembic ./alembic

# A API não precisa de privilégios de root.
RUN useradd --system --no-create-home app
USER app

EXPOSE 8000

# A hospedagem informa a porta em PORT.
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
