"""Private link from this server to the owner's Mac, where Ollama runs, through a Cloudflare Tunnel that carries raw TCP (the tunnel's ingress is tcp://127.0.0.1:11434).

With FELIXA_OLLAMA_CF_HOST set, `cloudflared access tcp` opens 127.0.0.1:11434 here and sends every byte through Cloudflare to the Mac, proving itself with the Access service token
(FELIXA_OLLAMA_CF_ID and FELIXA_OLLAMA_CF_SECRET). The web app then talks to http://127.0.0.1:11434 as if Ollama ran here. Nothing starts when the host is empty."""
import os, shutil, subprocess, sys, threading, time

def wanted(env=os.environ):
    return bool((env.get("FELIXA_OLLAMA_CF_HOST") or "").strip())

def command(env=os.environ):
    return ["cloudflared", "access", "tcp", "--hostname", env["FELIXA_OLLAMA_CF_HOST"].strip(), "--url", "127.0.0.1:11434",
            "--service-token-id", (env.get("FELIXA_OLLAMA_CF_ID") or "").strip(), "--service-token-secret", (env.get("FELIXA_OLLAMA_CF_SECRET") or "").strip()]

def available():
    return shutil.which("cloudflared") is not None

def _supervise(env):
    while True:
        try:
            subprocess.run(command(env), stdout=sys.stderr, stderr=subprocess.STDOUT)
        except OSError as error:
            print(f"cloudflared: could not start ({error})", flush=True)
        time.sleep(3)

def start(env=os.environ):
    """Starts the link in a background thread. Returns False when it is not wanted, the token is incomplete, or cloudflared is not installed in the image."""
    if not wanted(env):
        return False
    if not (env.get("FELIXA_OLLAMA_CF_ID") or "").strip() or not (env.get("FELIXA_OLLAMA_CF_SECRET") or "").strip():
        print("FELIXA_OLLAMA_CF_HOST is set without FELIXA_OLLAMA_CF_ID and FELIXA_OLLAMA_CF_SECRET; Phantom will use its other engines", flush=True)
        return False
    if not available():
        print("FELIXA_OLLAMA_CF_HOST is set but cloudflared is not installed in this image; Phantom will use its other engines", flush=True)
        return False
    threading.Thread(target=_supervise, args=(env,), daemon=True).start()
    return True
