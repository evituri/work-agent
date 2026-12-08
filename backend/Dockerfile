# Backend image, two targets:
#   dev   development and tests: the app, the test tools (dev dependency group) and tests/
#   prod  production: the app only, no test tools and no tests
FROM python:3.12-slim AS base

COPY --from=ghcr.io/astral-sh/uv:0.9.5 /uv /usr/local/bin/uv
ENV PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH=/opt/venv/bin:$PATH

# WeasyPrint (PDFs) needs Pango and HarfBuzz; DejaVu covers Croatian letters.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0 fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
RUN useradd --create-home --uid 1000 app && mkdir -p /data/photos && chown -R app /data
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]


FROM base AS dev
RUN uv sync --frozen --no-install-project
ENV PYTHONDONTWRITEBYTECODE=1
COPY . .
USER app


FROM base AS prod
COPY alembic.ini ./
COPY app ./app
COPY migrations ./migrations
COPY prompts ./prompts
COPY knowledge ./knowledge
USER app
