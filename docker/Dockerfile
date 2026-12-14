# The builder output (a pure-Python wheel with the compiled frontend, and the
# exported requirements) does not depend on the target architecture: build it on
# the build machine's platform so multi-platform images only emulate the runtime stage.
FROM --platform=$BUILDPLATFORM python:3.11-slim AS builder

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends nodejs npm build-essential \
    && rm -rf /var/lib/apt/lists/*

COPY package.json package-lock.json ./
RUN npm ci

COPY . .
# The wheel build compiles frontend assets and all translation catalogs.
RUN python -m pip install --upgrade pip \
    && python -m pip wheel . -w /wheels --no-deps

# Export the exact dependency versions recorded in uv.lock, with their hashes,
# with and without the optional MCP extra.
COPY --from=ghcr.io/astral-sh/uv:0.13.13 /uv /usr/local/bin/uv
RUN uv export --locked --no-emit-project -o /wheels/requirements.txt \
    && uv export --locked --no-emit-project --extra mcp -o /wheels/requirements-mcp.txt

FROM python:3.11-slim AS runtime
# The MCP extra is installed by default; the plugin is only enabled when
# wirecloud.mcp is listed in WIRECLOUD_INSTALLED_APPS. Build with false to leave it out.
ARG WIRECLOUD_INSTALL_MCP=true

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/docker

WORKDIR /app

COPY --from=builder /wheels /wheels
# Install the locked dependencies first, then the WireCloud wheel itself, so the
# image is reproducible.
RUN requirements=/wheels/requirements.txt \
    && if [ "$WIRECLOUD_INSTALL_MCP" = "true" ]; then requirements=/wheels/requirements-mcp.txt; fi \
    && python -m pip install --no-cache-dir --require-hashes -r "$requirements" \
    && python -m pip install --no-cache-dir --no-deps /wheels/wirecloud-*.whl \
    && rm -rf /wheels

COPY docker/settings.py /app/docker/settings.py
COPY docker/entrypoint.sh /app/docker/entrypoint.sh
RUN chmod +x /app/docker/entrypoint.sh

EXPOSE 8000

ENTRYPOINT ["/app/docker/entrypoint.sh"]
CMD ["uvicorn", "wirecloud.main:app", "--host", "0.0.0.0", "--port", "8000"]
