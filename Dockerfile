# syntax=docker/dockerfile:1
# Container image for remote (streamable-HTTP) deployment.
#
# Used by:
#   - IBM Code Engine (deploy/ibm/)
#   - cloud.gov (docker image path) and any other container host
#
# The server serves MCP over streamable-HTTP at :8080/mcp with a health check
# at :8080/health. app.py auto-selects HTTP because PORT is set below.

# Base image and uv are pinned by digest so a rebuild gets the same bytes.
# To update: docker buildx imagetools inspect <image>:<tag>
FROM python:3.11-slim@sha256:7032841967d07aa3353905945dc186901c89b6b319c61425f4439f677a4a8a34

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PYTHONPATH=/app/src
ENV PORT=8080

WORKDIR /app

# uv 0.13.10, pinned by digest.
COPY --from=ghcr.io/astral-sh/uv:0.13.10@sha256:a3ea1357342c1a4bf9a0c53a3deb1b55379aefa037338d8113d5771efa01774f /uv /usr/local/bin/uv

# Use the image's Python, and fail the build if uv.lock is missing or stale
# instead of resolving new versions.
ENV UV_PYTHON_DOWNLOADS=never
ENV UV_NO_CACHE=1
ENV PATH=/app/.venv/bin:$PATH

# Install only the locked, hash-checked dependencies. The project itself is
# not built (that would fetch an unlocked build backend); it runs from
# /app/src through PYTHONPATH.
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project

COPY src ./src

EXPOSE 8080

# PORT=8080 (set above) makes app.py run HTTP on that port automatically.
CMD ["python", "-m", "datagov_catalog_mcp.app"]
