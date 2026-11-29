# syntax=docker/dockerfile:1
# Container image for remote (streamable-HTTP) deployment.
#
# Used by:
#   - IBM Code Engine (deploy/ibm/)
#   - cloud.gov (docker image path) and any other container host
#
# The server serves MCP over streamable-HTTP at :8080/mcp with a health check
# at :8080/health. app.py auto-selects HTTP because PORT is set below.

FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PYTHONPATH=/app/src
ENV PORT=8080

WORKDIR /app

# Install uv (fast, reproducible installs).
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

# Install dependencies first for better layer caching.
COPY pyproject.toml uv.lock README.md ./
COPY src ./src
# Install the exact versions in uv.lock, the ones the dependency scan checks.
# --locked fails the build if uv.lock is out of step with pyproject.toml.
RUN uv export --locked --no-dev --no-emit-project -o /tmp/locked.txt \
    && uv pip install --system --no-cache --require-hashes -r /tmp/locked.txt \
    && uv pip install --system --no-cache --no-deps . \
    # Build tools are not needed to run the server, and the container scan
    # flagged the copies in the base image.
    && pip uninstall --yes setuptools wheel

EXPOSE 8080

# PORT=8080 (set above) makes app.py run HTTP on that port automatically.
CMD ["python", "-m", "datagov_catalog_mcp.app"]
