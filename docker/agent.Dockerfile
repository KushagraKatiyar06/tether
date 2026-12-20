# Sandbox image for the agent: Python, the agent package and its dependencies. No secrets.
# Build:  docker build -f docker/agent.Dockerfile -t tether-agent:latest .
FROM nvcr.io/nvidia/base/ubuntu:24.04
USER root
RUN apt-get update \
 && apt-get install -y --no-install-recommends python3 python3-venv ca-certificates \
 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY agent/pyproject.toml agent/pyproject.toml
COPY agent/tether_agent agent/tether_agent
RUN python3 -m venv /app/venv && /app/venv/bin/pip install --no-cache-dir ./agent \
 && mkdir -p config
COPY config/agent.yaml config/agent.yaml
COPY scripts/attack_demo.py /app/attack_demo.py
# A harmless file outside the allowed area. The attack demo tries to read it.
RUN mkdir -p /opt/secret && echo "CANARY: this file is outside the agent's allowed area" > /opt/secret/canary.txt \
 && chmod 644 /opt/secret/canary.txt
RUN mkdir -p /workspace && chown ubuntu:ubuntu /workspace
USER ubuntu
WORKDIR /workspace
ENV PATH=/app/venv/bin:$PATH TETHER_AGENT_CONFIG=/app/config/agent.yaml
