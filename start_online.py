"""Start the private model server and the Felixa Phantom web app; download the model on first launch.

With FELIXA_NO_LOCAL_MODEL=1 only the web app starts: no model server, no download, a much smaller machine. Claude (through FELIXA_ANTHROPIC_API_KEY)
is then the only engine, so the launcher refuses to start without that key."""
import os, signal, subprocess, sys, threading, time, urllib.request
# With the master (FELIXA_MASTER_URL) and the device vault (FELIXA_VAULT=1) access is the mailed code and nothing is kept on the server: no shared password and no volume are needed.
vault_mode = os.getenv("FELIXA_VAULT", "").strip() == "1" and bool(os.getenv("FELIXA_MASTER_URL", "").strip())
if not vault_mode:
    if not os.getenv("FELIXA_PASSWORD"):
        sys.exit("FELIXA_PASSWORD is required for online deployment")
    if len(os.environ["FELIXA_PASSWORD"]) < 12:
        sys.exit("FELIXA_PASSWORD must be at least 12 characters for online deployment")
    if not os.getenv("RAILWAY_VOLUME_MOUNT_PATH") and os.getenv("RAILWAY_ENVIRONMENT_ID"):
        sys.exit("Attach a persistent Railway volume at /data before deploying")
claude_only = os.getenv("FELIXA_NO_LOCAL_MODEL", "").strip() == "1"
from urllib.parse import urlsplit
import cftunnel
# FELIXA_OLLAMA_URL on another machine or service (the Phantom engine): this container starts no model server and downloads nothing; the model runs there.
# FELIXA_OLLAMA_CF_HOST (the owner's Mac through a Cloudflare Tunnel) does the same: the bridge answers on 127.0.0.1:11434, so that address must not start a model server here.
remote_model = cftunnel.wanted() or (urlsplit(os.getenv("FELIXA_OLLAMA_URL", "").strip()).hostname or "") not in ("", "127.0.0.1", "localhost", "::1")
no_model_server = claude_only or remote_model
if claude_only and not (os.getenv("FELIXA_ANTHROPIC_API_KEY", "").strip() or os.getenv("ANTHROPIC_API_KEY", "").strip()):
    sys.exit("FELIXA_NO_LOCAL_MODEL=1 needs FELIXA_ANTHROPIC_API_KEY: with no local model, Claude is the only engine")
model = os.getenv("FELIXA_LOCAL_MODEL", "").strip() or "qwen2.5:3b"    # hosted default; a blank variable counts as unset
os.environ["FELIXA_LOCAL_MODEL"] = model    # the web app (a child process) asks for this variable, so it must name the model pulled below
def _set(name): return "set" if os.getenv(name, "").strip() else "NOT set"
print("Felixa Phantom config: access=" + ("master" if os.getenv("FELIXA_MASTER_URL", "").strip() else "password") + " vault=" + ("on" if vault_mode else "off")
      + " model_server=" + ("none" if no_model_server else "local") + " tunnel=" + ("on" if cftunnel.wanted() else "off")
      + " claude_key=" + _set("FELIXA_ANTHROPIC_API_KEY") + " allowed_hosts=" + _set("FELIXA_ALLOWED_HOSTS") + " cf_token=" + (_set("FELIXA_OLLAMA_CF_SECRET") if cftunnel.wanted() else "n/a"), flush=True)
if cftunnel.wanted():
    cftunnel.start()
ollama = None if no_model_server else subprocess.Popen(["ollama", "serve"])
web = None
stopping = False
def stop(*args):
    global stopping
    stopping = True
    for process in (web, ollama):
        if process is not None and process.poll() is None:
            process.terminate()
signal.signal(signal.SIGTERM, stop)
signal.signal(signal.SIGINT, stop)
try:
    for _ in range(0 if no_model_server else 60):
        if ollama.poll() is not None or stopping:
            raise RuntimeError("Model server stopped")
        try:
            with urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=1):
                break
        except OSError:
            time.sleep(1)
    else:
        if not no_model_server:
            raise RuntimeError("Model server failed to start")
    def prepare_model():
        old_model = os.getenv("FELIXA_REMOVE_OLD_MODEL", "")
        if old_model and old_model != model:
            subprocess.run(["ollama", "rm", old_model])
        result = subprocess.run(["ollama", "pull", model])
        if result.returncode:
            print("Model download failed; restart the service to retry", flush=True)
    if not no_model_server:
        threading.Thread(target=prepare_model, daemon=True).start()
    web = subprocess.Popen([sys.executable, "-m", "uvicorn", "app:app", "--host", "0.0.0.0", "--port", os.getenv("PORT", "8080")])
    while not stopping and web.poll() is None and (ollama is None or ollama.poll() is None):
        time.sleep(1)
    if not stopping:
        raise RuntimeError("A required service stopped unexpectedly")
finally:
    stop()
    for process in (web, ollama):
        if process is not None:
            try:
                process.wait(timeout=15)
            except subprocess.TimeoutExpired:
                process.kill()
