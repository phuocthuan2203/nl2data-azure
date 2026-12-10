FROM python:3.13-slim@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7
WORKDIR /srv/nl2data
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 TIKTOKEN_CACHE_DIR=/srv/nl2data/.cache/tiktoken
RUN pip install --no-cache-dir uv==0.11.28
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
COPY app ./app
COPY migrations ./migrations
COPY prompts ./prompts
COPY data/financial/schema/schema.sql ./data/financial/schema/schema.sql
COPY data/financial/schema/physical-schema.json ./data/financial/schema/physical-schema.json
COPY data/financial/knowledge/canonical/i1-financial-v1/ ./data/financial/knowledge/canonical/i1-financial-v1/
COPY tools/financial/public/schema.sql ./tools/financial/public/schema.sql
RUN .venv/bin/python -c "import tiktoken; tiktoken.encoding_for_model('gpt-4.1-mini')" \
    && useradd --system --uid 10001 --home-dir /nonexistent appuser
USER 10001
EXPOSE 8080
CMD [".venv/bin/uvicorn", "app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8080", "--workers", "1"]
