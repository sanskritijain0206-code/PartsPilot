# PartsPilot Embedded Runner Image
# Isolated runner for PlatformIO and Arduino-CLI firmware builds
FROM python:3.11-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    curl \
    git \
    tar \
    && rm -rf /var/lib/apt/lists/*

# Install PlatformIO
RUN pip install --no-cache-dir platformio

# Install Arduino CLI
RUN curl -fsSL https://raw.githubusercontent.com/arduino/arduino-cli/master/install.sh | BINDIR=/usr/local/bin sh

# Create non-root user
RUN groupadd -g 1000 sandboxgroup && \
    useradd -u 1000 -g sandboxgroup -m -s /bin/bash sandboxuser

RUN mkdir -p /workspace /tmp/sandbox && \
    chown -R sandboxuser:sandboxgroup /workspace /tmp/sandbox

WORKDIR /workspace
USER sandboxuser

ENV HOME=/tmp/sandbox \
    PATH="/home/sandboxuser/.local/bin:${PATH}"

CMD ["pio", "--version"]
