FROM ollama/ollama:latest
RUN apt-get update && apt-get install -y --no-install-recommends python3 python3-venv ca-certificates curl && rm -rf /var/lib/apt/lists/*
# cloudflared, to reach Ollama on the owner's Mac through a Cloudflare Tunnel (used only when FELIXA_OLLAMA_CF_HOST is set). If this step fails the build goes on without it.
RUN (A=$(dpkg --print-architecture) && curl -fsSL -o /usr/local/bin/cloudflared "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-$A" && chmod +x /usr/local/bin/cloudflared) || echo "cloudflared not installed"
WORKDIR /app
COPY requirements.txt .
RUN python3 -m venv /opt/venv && /opt/venv/bin/pip install --no-cache-dir -r requirements.txt
# Speech-to-text for voice recordings. The small "base" model is downloaded into the image once, so the first recording is not slow. If this step fails the build goes on and voice says it is not installed.
COPY requirements-voice.txt .
ENV HF_HOME=/opt/hf
RUN (/opt/venv/bin/pip install --no-cache-dir -r requirements-voice.txt && /opt/venv/bin/python -c "from faster_whisper import WhisperModel; WhisperModel('base', device='cpu', compute_type='int8')") || echo "faster-whisper not installed"
# The browser speech models (Whisper tiny and base) are fetched once here, so the first person to use voice does not wait for the server to download them.
ENV FELIXA_WHISPER_DIR=/opt/whisper-models
COPY whisper_models.py config.py ./
RUN (/opt/venv/bin/python -c "import whisper_models as w; [w.get(m + '/resolve/main/' + f) for m in w.MODELS for f in w.FILES]") || echo "speech models not prefetched"
COPY . .
ENV PATH="/opt/venv/bin:$PATH" FELIXA_DATA_DIR=/data OLLAMA_MODELS=/data/models OLLAMA_HOST=127.0.0.1:11434 FELIXA_REQUIRE_AUTH=1
EXPOSE 8080
ENTRYPOINT ["python", "start_online.py"]
