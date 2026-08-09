FROM python:3.11-slim

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

# Copy and install requirements
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application files
COPY . .

# Expose MCP HTTP port
EXPOSE 8765

# Environment defaults
ENV MCP_HOST=0.0.0.0
ENV MCP_PORT=8765

# Healthcheck
HEALTHCHECK --interval=15s --timeout=5s --start-period=5s --retries=3 \
  CMD curl -f http://localhost:8765/health || exit 1

# Run server
CMD ["python", "mcp_server/server.py"]
