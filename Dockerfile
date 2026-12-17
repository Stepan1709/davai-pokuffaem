FROM python:3.14-slim

COPY --from=ghcr.io/astral-sh/uv:0.13 /uv /usr/local/bin/uv

WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1

COPY pyproject.toml uv.lock README.md ./
RUN uv sync --locked --no-dev --no-install-project

COPY alembic.ini ./
COPY migrations migrations
COPY src src
RUN uv sync --locked --no-dev

RUN useradd --system --no-create-home app
USER app

CMD ["uvicorn", "--factory", "davai_pokuffaem.main:create_app", "--host", "0.0.0.0", "--port", "8000"]
