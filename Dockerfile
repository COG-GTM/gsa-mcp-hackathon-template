# syntax=docker/dockerfile:1
# Container image for remote (streamable-HTTP) deployment.
#
# The server serves MCP over streamable-HTTP at :8080/mcp with a health check
# at :8080/health. app.py auto-selects HTTP because PORT is set below.
#
# Both base images are pinned by digest, so a rebuild cannot silently pick up
# a different image. Update the digests on purpose, in a reviewed change.

FROM ghcr.io/astral-sh/uv:0.13.10@sha256:a3ea1357342c1a4bf9a0c53a3deb1b55379aefa037338d8113d5771efa01774f AS uv

FROM python:3.11-slim@sha256:7032841967d07aa3353905945dc186901c89b6b319c61425f4439f677a4a8a34

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PORT=8080

WORKDIR /app

COPY --from=uv /uv /usr/local/bin/uv

# Install exactly what uv.lock records. --locked fails the build if the lock
# file and pyproject.toml disagree.
COPY pyproject.toml uv.lock README.md ./
COPY src ./src
RUN uv sync --locked --no-dev --no-editable --no-cache
ENV PATH="/app/.venv/bin:$PATH"

# Do not run as root.
RUN useradd --system --uid 10001 --no-create-home app
USER 10001

EXPOSE 8080

CMD ["python", "-m", "scorecard_mcp.app"]
