FROM python:3.12-slim

# git is required at runtime: the ingestion step clones/pulls the source repo.
RUN apt-get update \
    && apt-get install -y --no-install-recommends git ca-certificates \
    && rm -rf /var/lib/apt/lists/*

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    WORLDCUP_DATA_DIR=/data

WORKDIR /app

# Install dependencies first (better layer caching), then the package.
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir .

# Runtime artifacts (cloned repo + SQLite index) live in a mounted volume.
RUN mkdir -p /data
VOLUME ["/data"]

# Serve over HTTP so it works as a long-running container/service.
ENV WORLDCUP_TRANSPORT=streamable-http \
    WORLDCUP_HOST=0.0.0.0 \
    WORLDCUP_PORT=8000
EXPOSE 8000

CMD ["worldcup-mcp"]
