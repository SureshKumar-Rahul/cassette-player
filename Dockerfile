FROM python:3.11-slim

# Install system dependencies required for building C++ extensions (like hnswlib for ChromaDB)
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

# Install uv package manager directly from astral-sh
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

WORKDIR /app

# Copy dependency definitions first to leverage Docker layer caching
COPY pyproject.toml uv.lock ./

# Install dependencies without installing the project itself
RUN uv sync --frozen --no-install-project --all-extras

# Copy the rest of the source code
COPY . .

# Install the project (registers the 'cassette' CLI entrypoint)
RUN uv sync --frozen --all-extras

# Set the entrypoint so the container behaves exactly like the CLI tool
ENTRYPOINT ["uv", "run", "cassette"]

# Default to showing the help menu if no arguments are passed
CMD ["--help"]
