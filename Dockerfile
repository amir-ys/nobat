FROM python:3.12-slim-bullseye

RUN apt-get update && apt-get install -y gcc libpq-dev && rm -rf /var/lib/apt/lists/*

# Install uv.
COPY --from=ghcr.io/astral-sh/uv:latest /uv /bin/uv

# Copy the application into the container.
COPY . /app

# Install the application dependencies.
WORKDIR /app
ENV PYTHONPATH=/app/src
RUN uv sync --frozen --no-cache --no-dev

# Run the application. --no-sync: use the environment built above as-is;
# plain `uv run` would re-sync and install the dev dependency group.
CMD ["uv", "run", "--no-sync", "fastapi", "run", "src/nobat/main.py", "--port", "80"]
