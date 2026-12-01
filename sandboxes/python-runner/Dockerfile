# PartsPilot Python Runner Image
# Isolated, non-root runner for Python test & build execution
FROM python:3.11-slim

# Install system utilities needed for building packages
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Install common testing harnesses pre-baked into image (so no network needed at runtime)
RUN pip install --no-cache-dir \
    "pytest>=8.0.0" \
    "pytest-cov>=5.0.0" \
    "pytest-asyncio>=0.23.0" \
    unittest-xml-reporting \
    coverage

# Create non-root user
RUN groupadd -g 1000 sandboxgroup && \
    useradd -u 1000 -g sandboxgroup -m -s /bin/bash sandboxuser

# Create workspace and temp home directory with proper ownership
RUN mkdir -p /workspace /tmp/sandbox && \
    chown -R sandboxuser:sandboxgroup /workspace /tmp/sandbox

WORKDIR /workspace
USER sandboxuser

# Set standard environment variables
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    HOME=/tmp/sandbox \
    PATH="/home/sandboxuser/.local/bin:${PATH}"

CMD ["pytest", "-v"]
