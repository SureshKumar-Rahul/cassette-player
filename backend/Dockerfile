# Build stage
FROM python:3.11-slim AS builder

# Install system dependencies required for building C++ extensions
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

# Install uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

WORKDIR /app

# Copy dependency definitions
COPY pyproject.toml uv.lock ./

# Install core dependencies into a virtual environment
# We DON'T install --all-extras to save ~2GB of space and significant RAM
RUN uv sync --frozen --no-install-project

# Final stage
FROM python:3.11-slim

WORKDIR /app

# Copy the virtual environment and uv from the builder
COPY --from=builder /app/.venv /app/.venv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

# Copy the source code
COPY . .

# Set the entrypoint
ENTRYPOINT ["uv", "run", "cassette"]

# Default to help
CMD ["--help"]
