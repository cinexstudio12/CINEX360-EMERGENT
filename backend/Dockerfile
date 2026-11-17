# Cinex360 API. The same image runs the API, the database migrations and the background job runner
# (see deploy/docker-compose.prod.yml). Builds for both ARM (Oracle's free servers) and Intel/AMD.

FROM python:3.14-slim AS build
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
# Compilers only in this stage, in case a library has no ready-made wheel for this platform
RUN apt-get update && apt-get install -y --no-install-recommends build-essential libpq-dev && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY pyproject.toml poetry.lock ./
# Install the locked production dependencies (no test tools) into /venv.
# The optional build secret "extra_ca" adds a CA certificate, only for machines whose antivirus intercepts HTTPS.
RUN --mount=type=secret,id=extra_ca,required=false \
    if [ -s /run/secrets/extra_ca ]; then \
      cat /etc/ssl/certs/ca-certificates.crt /run/secrets/extra_ca > /tmp/ca.pem; \
      export PIP_CERT=/tmp/ca.pem REQUESTS_CA_BUNDLE=/tmp/ca.pem SSL_CERT_FILE=/tmp/ca.pem; \
    fi; \
    pip install "poetry==2.5.1" && python -m venv /venv && \
    VIRTUAL_ENV=/venv PATH=/venv/bin:$PATH POETRY_VIRTUALENVS_CREATE=false \
      poetry install --only main --no-root --no-interaction

FROM python:3.14-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PATH=/venv/bin:$PATH TZ=UTC
RUN useradd --create-home --uid 10001 app
COPY --from=build /venv /venv
# Security updates for the OS packages (e.g. zlib), and no pip in the running image: it isn't needed after the build,
# and it carries its own bundled copies of urllib3, msgpack and setuptools that security scanners flag
RUN apt-get update && apt-get upgrade -y --no-install-recommends && rm -rf /var/lib/apt/lists/*
RUN /usr/local/bin/python -m pip uninstall -y pip setuptools && \
    rm -rf /usr/local/bin/pip* \
           /venv/lib/python*/site-packages/pip /venv/lib/python*/site-packages/pip-* \
           /venv/lib/python*/site-packages/setuptools /venv/lib/python*/site-packages/setuptools-* /venv/bin/pip*
WORKDIR /app
COPY --chown=app:app . .
# Photo library (a Docker volume in production); owned by the app user so uploads can be written
RUN mkdir -p /app/media && chown app:app /app/media
ENV MEDIA_DIR=/app/media
USER app
EXPOSE 8000
# Behind Caddy: trust its X-Forwarded-For so rate limits see the visitor's real IP.
# The API port isn't published outside the Docker network, so only Caddy can set that header.
CMD ["uvicorn", "server:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "2", "--proxy-headers", "--forwarded-allow-ips", "*"]
