"""Hands a local port to a machine on the owner's Tailscale network, through Tailscale's SOCKS5 door (tailscaled runs without a network device inside the container).
The engine and Hermit Master talk to http://127.0.0.1:11434 as if Ollama ran here; every byte goes to the Mac. Usage: ts_forward.py LISTEN_PORT TARGET_HOST TARGET_PORT [SOCKS_PORT]"""
import asyncio, ipaddress, os, struct, sys, time
_last = [0.0]
def note(msg, force=False):
    if force or time.time() - _last[0] > 20: _last[0] = time.time(); print('ts_forward: ' + msg, file=sys.stderr, flush=True)

async def socks_connect(host, port, socks_port):
    r, w = await asyncio.open_connection("127.0.0.1", socks_port)
    w.write(b"\x05\x01\x00"); await w.drain()
    if await r.readexactly(2) != b"\x05\x00": raise OSError("socks: no auth method")
    try: addr = b"\x01" + ipaddress.IPv4Address(host).packed
    except ValueError: addr = b"\x03" + bytes([len(host)]) + host.encode()
    w.write(b"\x05\x01\x00" + addr + struct.pack(">H", port)); await w.drain()
    head = await r.readexactly(4)
    if head[1] != 0: raise OSError(f"socks: refused ({head[1]})")
    skip = {1: 4, 4: 16}.get(head[3])
    if skip is None: skip = (await r.readexactly(1))[0]
    await r.readexactly(skip + 2)
    return r, w

async def pipe(r, w):
    try:
        while True:
            b = await r.read(65536)
            if not b: break
            w.write(b); await w.drain()
    except Exception: pass
    finally:
        try: w.close()
        except Exception: pass

class _NcWriter:
    """The write side of a `tailscale nc` child: bytes go to its stdin."""
    def __init__(self, proc): self.p = proc
    def write(self, b): self.p.stdin.write(b)
    async def drain(self): await self.p.stdin.drain()
    def close(self):
        try: self.p.stdin.close()
        except Exception: pass
        try: self.p.kill()
        except Exception: pass

async def nc_connect(host, port, sock):
    """The other way across: the official `tailscale nc HOST PORT`, which talks to tailscaled itself (no SOCKS)."""
    p = await asyncio.create_subprocess_exec("tailscale", "--socket=" + sock, "nc", host, str(port), stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
    w = _NcWriter(p); _last_nc[0] = p
    return p.stdout, w

MODE = ["socks"]
_last_nc = [None]

async def connect(host, port, socks, sock, mode=None):
    return await (nc_connect(host, port, sock) if (mode or MODE[0]) == "nc" else socks_connect(host, port, socks))

async def probe(host, port, socks, sock, mode):
    """Asks Ollama for its model list across the link. Returns milliseconds, or None."""
    t0 = time.time()
    try:
        r, w = await asyncio.wait_for(connect(host, port, socks, sock, mode), 6)
        w.write(b"GET /api/tags HTTP/1.0\r\nHost: 127.0.0.1:11434\r\n\r\n"); await w.drain()
        line = await asyncio.wait_for(r.readline(), 6); w.close()
        return round((time.time() - t0) * 1000) if line.startswith(b"HTTP/") else None
    except Exception as e:
        _err[mode] = repr(e)[:100]
        p = _last_nc[0]
        if mode == "nc" and p is not None:                                # what `tailscale nc` itself said, if anything
            try: _err[mode] += " | tailscale nc: " + ((await asyncio.wait_for(p.stderr.read(300), 1)).decode("utf-8", "replace").strip() or "(no message)")
            except Exception: _err[mode] += " | tailscale nc: (no message)"
            try: p.kill()
            except Exception: pass
        return None
_err = {}

async def banner(host, port, socks, sock, mode):
    """The harmless test listener on the Mac says hello, then answers 'SIZE n' with n bytes. Returns a short report: which sizes came back. Used only when TS_TEST_PORT is set."""
    out = []
    try:
        r, w = await asyncio.wait_for(connect(host, port, socks, sock, mode), 8)
        line = await asyncio.wait_for(r.readline(), 8); out.append("hello" if line.startswith(b"HELLO") else "?")
        for n in (200, 1200, 3000, 20000):
            w.write(f"SIZE {n}\n".encode()); await w.drain()
            try: got = await asyncio.wait_for(r.readexactly(n), 8); out.append(f"{n}:ok")
            except Exception as e: out.append(f"{n}:FAIL({type(e).__name__})"); break
        w.close()
    except Exception as e: out.append("ERR " + repr(e)[:60])
    return " ".join(out)

async def keep_best(host, port, socks, sock):
    """At start and every minute: test both ways across, use the one that works, and say so in the log."""
    while True:
        order = [MODE[0], "nc" if MODE[0] == "socks" else "socks"]
        for m in order:
            ms = await probe(host, port, socks, sock, m)
            note(f"link test via {m}: " + (f"ok, {ms} ms" if ms is not None else f"failed ({_err.get(m, 'no answer')})"), force=True)
            if ms is not None: MODE[0] = m; break
        tp = int(os.environ.get("TS_TEST_PORT", "0") or 0)
        if tp:                                                          # the harmless test listener on the Mac: can any connection reach it at all?
            for m in ("socks", "nc"):
                note(f"test listener {host}:{tp} via {m}: {await banner(host, tp, socks, sock, m)}", force=True)
        await asyncio.sleep(60)

async def main(listen, host, port, socks, sock="/tmp/tailscaled.sock"):
    async def handle(cr, cw):
        try: ur, uw = await asyncio.wait_for(connect(host, port, socks, sock), 8)
        except Exception as e: note(f'could not reach {host}:{port} through Tailscale ({MODE[0]}): {e!r}'); cw.close(); return
        await asyncio.gather(pipe(cr, uw), pipe(ur, cw))
    srv = await asyncio.start_server(handle, "127.0.0.1", listen); note(f'listening on 127.0.0.1:{listen} for {host}:{port}', force=True)
    asyncio.ensure_future(keep_best(host, port, socks, sock))
    async with srv: await srv.serve_forever()

if __name__ == "__main__":
    a = sys.argv[1:]
    asyncio.run(main(int(a[0]), a[1], int(a[2]), int(a[3]) if len(a) > 3 else 1055))
