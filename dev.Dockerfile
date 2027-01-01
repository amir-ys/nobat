FROM python:3.12-slim-bullseye

RUN apt-get update && apt-get install -y gcc libpq-dev && rm -rf /var/lib/apt/lists/*

# Install uv.
COPY --from=ghcr.io/astral-sh/uv:latest /uv /bin/uv

# Copy the application into the container.
COPY . /app

# Install the application dependencies.
WORKDIR /app
ENV PYTHONPATH=/app/src
RUN uv sync --frozen --no-cache

# Run the application. Plain `uv run` (with sync) is intentional here:
# the source tree is volume-mounted in development, so dependencies are
# re-synced, including the dev group, on container start.
CMD ["uv", "run", "fastapi", "run", "src/nobat/main.py", "--port", "80", "--reload"]
