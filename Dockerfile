# Production server image for x3d_mcp.
#
# Runs the MCP server in Streamable HTTP mode by default, so the image
# is deploy-ready for hosts that auto-detect a Dockerfile at the repo
# root (Render, Fly.io, Railway, Cloud Run, etc.). The host injects the
# PORT environment variable; HOST defaults to 0.0.0.0.
#
# Local quickstart:
#   docker build -t x3d-mcp .
#   docker run --rm -p 127.0.0.1:8000:8000 x3d-mcp
#   # then point an MCP client at http://localhost:8000/mcp
#
# The CI / pytest image lives in Dockerfile.test.

FROM python:3.12-slim AS build
WORKDIR /build
COPY pyproject.toml PYPI.md LICENSE ./
COPY src/ ./src/
RUN python -m pip wheel --no-cache-dir --no-deps --wheel-dir /wheel .

FROM python:3.12-slim
ARG VERSION
ARG REVISION
LABEL org.opencontainers.image.source="https://github.com/Web3DConsortium/x3d_mcp" \
      org.opencontainers.image.description="X3D authoring and validation over MCP" \
      org.opencontainers.image.version="${VERSION}" \
      org.opencontainers.image.revision="${REVISION}"

WORKDIR /app
COPY --from=build /wheel/ /wheel/
RUN python -m pip install --no-cache-dir /wheel/*.whl && rm -r /wheel
COPY LICENSE ./

ENV PYTHONUNBUFFERED=1 MCP_TRANSPORT=streamable-http PORT=8000
USER 10001:10001
EXPOSE 8000

CMD ["x3d-mcp"]
