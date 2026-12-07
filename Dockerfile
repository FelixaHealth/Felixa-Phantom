FROM ollama/ollama:latest
RUN apt-get update && apt-get install -y --no-install-recommends python3 python3-venv ca-certificates curl && rm -rf /var/lib/apt/lists/*
# Tailscale, to reach Ollama on the owner's Mac (used only when TS_OLLAMA_HOST is set). If this step fails the build goes on without it.
RUN (A=$(dpkg --print-architecture) && curl -fsSL "https://pkgs.tailscale.com/stable/tailscale_1.80.2_$A.tgz" | tar -xz -C /tmp && cp /tmp/tailscale_1.80.2_$A/tailscale /tmp/tailscale_1.80.2_$A/tailscaled /usr/local/bin/ && rm -rf /tmp/tailscale_*) || echo "Tailscale not installed"
WORKDIR /app
COPY requirements.txt .
RUN python3 -m venv /opt/venv && /opt/venv/bin/pip install --no-cache-dir -r requirements.txt
COPY . .
ENV PATH="/opt/venv/bin:$PATH" FELIXA_DATA_DIR=/data OLLAMA_MODELS=/data/models OLLAMA_HOST=127.0.0.1:11434 FELIXA_REQUIRE_AUTH=1
EXPOSE 8080
ENTRYPOINT ["python", "start_online.py"]
