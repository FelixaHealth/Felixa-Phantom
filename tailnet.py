"""Private link from this server to the owner's Mac, where Ollama runs (the same way Hermit does it).

With TS_OLLAMA_HOST set, the server joins the owner's Tailscale network and hands 127.0.0.1:11434 to Ollama on that Mac, so the web app finds the model as if it ran here.
TS_AUTHKEY joins by itself; without it the sign-in link appears once in the log. Nothing starts when TS_OLLAMA_HOST is empty."""
import os, shutil, subprocess, sys, threading, time

SOCKET = "/tmp/tailscaled.sock"
SOCKS_PORT = "1055"

def wanted(env=os.environ):
    return bool((env.get("TS_OLLAMA_HOST") or "").strip())

def state_dir(env=os.environ):
    base = (env.get("FELIXA_DATA_DIR") or "").strip() or "/tmp"
    path = os.path.join(base, "tailscale")
    try:
        os.makedirs(path, exist_ok=True)
        return path
    except OSError:
        return "/tmp/tailscale"

def commands(env=os.environ):
    """The three long-running commands: the Tailscale daemon, its sign-in, and the forwarder to the Mac. Each is (name, argv, extra environment)."""
    host = env["TS_OLLAMA_HOST"].strip()
    key = (env.get("TS_AUTHKEY") or "").strip()
    here = os.path.dirname(os.path.abspath(__file__))
    up = ["tailscale", "--socket=" + SOCKET, "up", "--hostname=" + (env.get("TS_HOSTNAME") or "felixa-phantom").strip(), "--accept-dns=false"]
    if key:
        up.append("--authkey=" + key)
    return [
        ("tailscaled", ["tailscaled", "--tun=userspace-networking", "--socks5-server=127.0.0.1:" + SOCKS_PORT, "--state=" + os.path.join(state_dir(env), "state"), "--socket=" + SOCKET],
         {"TS_DEBUG_MTU": (env.get("TS_MTU") or "1000").strip()}),   # larger packets are lost on Railway's network
        ("tailscale up", up, None),
        ("forward", [sys.executable, os.path.join(here, "ts_forward.py"), "11434", host, (env.get("TS_OLLAMA_PORT") or "11434").strip(), SOCKS_PORT], None),
    ]

def available():
    return shutil.which("tailscaled") is not None and shutil.which("tailscale") is not None

def _supervise(name, argv, extra, delay):
    env = dict(os.environ, **(extra or {}))
    while True:
        time.sleep(delay)
        try:
            subprocess.run(argv, env=env, stdout=sys.stderr if name != "tailscaled" else subprocess.DEVNULL, stderr=subprocess.STDOUT if name != "tailscaled" else subprocess.DEVNULL)
        except OSError as error:
            print(f"{name}: could not start ({error})", flush=True)
        time.sleep(3)

def start(env=os.environ):
    """Starts the link in background threads. Returns False when it is not wanted or Tailscale is not installed in the image."""
    if not wanted(env):
        return False
    if not available():
        print("TS_OLLAMA_HOST is set but Tailscale is not installed in this image; Phantom will use its other engines", flush=True)
        return False
    for (name, argv, extra), delay in zip(commands(env), (0, 5, 0)):
        threading.Thread(target=_supervise, args=(name, argv, extra, delay), daemon=True).start()
    return True
