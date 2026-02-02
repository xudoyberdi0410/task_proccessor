FROM python:3.11-bookworm

COPY --from=ghcr.io/astral-sh/uv:latest /uv /bin/uv

WORKDIR /app

ENV UV_COMPILE_BYTECODE=1

COPY pyproject.toml uv.lock README.md ./

RUN uv export --format requirements-txt --frozen > requirements.txt && \
    uv pip install --system -r requirements.txt
COPY . .

RUN uv pip install --system --no-deps -e .

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]