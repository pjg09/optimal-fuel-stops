# Application image (ADR 0015, ADR 0020). Every version is pinned; Dependabot proposes updates.
FROM python:3.15.3-slim-trixie

COPY --from=ghcr.io/astral-sh/uv:0.13.14 /uv /uvx /usr/local/bin/

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    # The virtualenv lives outside /app so the source bind mount of compose.yaml does not hide it.
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH="/opt/venv/bin:$PATH"

# Run as a non-root user with the host's UID and GID, so files written through the bind mount
# (coverage data, generated datasets) belong to the developer, not to root.
ARG HOST_UID=1000
ARG HOST_GID=1000
RUN groupadd --gid "$HOST_GID" app \
    && useradd --uid "$HOST_UID" --gid "$HOST_GID" --create-home app

WORKDIR /app

# Dependencies first, so editing the code does not reinstall them. --frozen fails if uv.lock does
# not match pyproject.toml instead of silently resolving new versions.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-install-project

COPY . .

USER app
EXPOSE 8000
ENTRYPOINT ["docker/entrypoint.sh"]
CMD ["gunicorn", "config.wsgi", "--config", "config/gunicorn_hooks.py", "--bind", "0.0.0.0:8000", "--workers", "2"]
