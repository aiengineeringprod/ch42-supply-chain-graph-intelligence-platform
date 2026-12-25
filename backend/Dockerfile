FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /srv/backend

COPY pyproject.toml ./
RUN pip install --upgrade pip && pip install --retries 5 --timeout 120 ".[dev]"

COPY alembic.ini ./
COPY alembic ./alembic
COPY app ./app
COPY tests ./tests
COPY fixtures ./fixtures

# Fixed numeric UID so orchestrators can verify runAsNonRoot. No secrets are copied: configuration comes from the environment at run time.
RUN useradd --uid 10001 --create-home appuser
USER 10001:10001
ENV PYTHONPATH=/srv/backend
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
