FROM ghcr.io/astral-sh/uv:python3.13-bookworm-slim
WORKDIR /app

# curl is used by the health check (Coolify also runs it inside the container)
RUN apt-get update \
    && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=0

# Dependencies first, so code changes reuse this layer
COPY pyproject.toml uv.lock README.md LICENSE ./
RUN uv sync --frozen --no-dev --no-cache --no-install-project

COPY gsc_mcp ./gsc_mcp
RUN uv sync --frozen --no-dev --no-cache --no-editable

RUN useradd --system --uid 10001 --no-create-home app
USER app

ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    MCP_TRANSPORT=streamable-http \
    MCP_HOST=0.0.0.0 \
    MCP_PORT=3001 \
    MCP_REQUIRE_AUTH=true \
    GSC_SKIP_OAUTH=true

EXPOSE 3001
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD curl -fsS "http://127.0.0.1:${MCP_PORT}/health" || exit 1

CMD ["mcp-gsc"]
