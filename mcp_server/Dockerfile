FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PYTHONPATH=/srv
WORKDIR /srv

COPY backend/pyproject.toml /srv/backend/pyproject.toml
RUN pip install --upgrade pip && pip install --retries 5 --timeout 120 "/srv/backend[dev]"
COPY backend/app /srv/app
COPY backend/fixtures /srv/fixtures
COPY mcp_server /srv/mcp_server

# Fixed numeric UID so orchestrators can verify runAsNonRoot. No secrets are copied: configuration comes from the environment at run time.
RUN useradd --uid 10001 --create-home appuser
USER 10001:10001
EXPOSE 9000
CMD ["python", "-m", "mcp_server.server"]
