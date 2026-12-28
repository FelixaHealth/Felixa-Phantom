"""The device vault: the server keeps nothing between visits; the person's workspace lives on their own device.

How it works (FELIXA_VAULT=1):

* A visit starts with `open_session(blob)`: the server makes a private folder in memory (`/dev/shm` where there is one), puts the person's workspace file there (or an empty workspace)
  and gives the browser a random key in a cookie. Every page of the app then works exactly as before, on that folder.
* The browser keeps the workspace: after every change it fetches `export_blob` (a small zip with the database) and stores it on the device. The next visit sends it back.
* The folder is deleted when the person closes it, when it has been idle for FELIXA_VAULT_IDLE seconds (30 minutes) and when the server restarts. Nothing of it is written to a volume.

A workspace file from outside is checked before it is used: it must be a zip with one SQLite database that passes an integrity check and carries only the app's own tables, no triggers and no views.
`config.WORKSPACE` carries the folder of the request that is being served, so `config.data_dir()` (and with it the database, the uploads and everything else) points at the right visit."""
import contextlib
import hashlib
import io
import logging
import os
import secrets
import shutil
import sqlite3
import tempfile
import threading
import time
import zipfile
from pathlib import Path

import config

log = logging.getLogger(__name__)

COOKIE = '__Host-phantom_vault'
DB_NAME = 'felixa.db'
MEMBER = 'felixa.db'


def enabled() -> bool:
    return os.getenv('FELIXA_VAULT', '').strip() == '1'


def idle_seconds() -> int:
    try:
        return max(60, int(os.getenv('FELIXA_VAULT_IDLE', '1800') or 1800))
    except ValueError:
        return 1800


def max_bytes() -> int:
    try:
        return int(float(os.getenv('FELIXA_VAULT_MAX_MB', '120')) * 1024 * 1024)
    except ValueError:
        return 120 * 1024 * 1024


def root() -> Path:
    base = Path('/dev/shm') if os.access('/dev/shm', os.W_OK) else Path(tempfile.gettempdir())
    folder = base / 'phantom-vault'
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    return folder


class Visit:
    def __init__(self, folder: Path, now: float):
        self.folder = folder
        self.last = now
        self.gate = None                 # the licence of this visit (licence.Gate), kept in memory only

    @property
    def db(self) -> Path:
        return self.folder / DB_NAME

    def rev(self) -> str:
        """Changes whenever the database changes, also when a background job writes to it."""
        parts = []
        for suffix in ('', '-wal'):
            with contextlib.suppress(OSError):
                st = (self.folder / (DB_NAME + suffix)).stat()
                parts.append(f'{st.st_mtime_ns}.{st.st_size}')
        return hashlib.sha256('/'.join(parts).encode()).hexdigest()[:20]


_VISITS: dict[str, Visit] = {}
_LOCK = threading.Lock()
CLOCK = time.monotonic


def _key(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _own_schema() -> set:
    """The names of the objects a fresh workspace has: the only ones a workspace file may carry."""
    folder = Path(tempfile.mkdtemp(prefix='phantom-schema-'))
    try:
        token = config.WORKSPACE.set(str(folder))
        try:
            import store
            store.init_db()
            with contextlib.closing(sqlite3.connect(folder / DB_NAME)) as c:
                return {(t, n) for t, n in c.execute("SELECT type, name FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'")}
        finally:
            config.WORKSPACE.reset(token)
    finally:
        shutil.rmtree(folder, ignore_errors=True)


_SCHEMA = None


def check_blob(blob: bytes) -> bytes:
    """The database bytes inside a workspace file, or ValueError saying why it cannot be used."""
    global _SCHEMA
    if len(blob) > max_bytes():
        raise ValueError('The workspace file is too large.')
    try:
        with zipfile.ZipFile(io.BytesIO(blob)) as z:
            if z.namelist() != [MEMBER]:
                raise ValueError('This is not a Felixa Phantom workspace file.')
            info = z.getinfo(MEMBER)
            if info.file_size > max_bytes():
                raise ValueError('The workspace file is too large.')
            data = z.read(MEMBER)
    except zipfile.BadZipFile:
        raise ValueError('This is not a Felixa Phantom workspace file.') from None
    scratch = Path(tempfile.mkdtemp(prefix='phantom-check-'))
    try:
        path = scratch / DB_NAME
        path.write_bytes(data)
        try:
            with contextlib.closing(sqlite3.connect(path)) as c:
                if c.execute('PRAGMA quick_check').fetchone()[0] != 'ok':
                    raise ValueError('The workspace file is damaged.')
                found = {(t, n) for t, n in c.execute("SELECT type, name FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'")}
        except sqlite3.DatabaseError:
            raise ValueError('This is not a Felixa Phantom workspace file.') from None
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    if _SCHEMA is None:
        _SCHEMA = _own_schema()
    extra = {(t, n) for t, n in found if t in ('trigger', 'view')} | {(t, n) for t, n in found if t == 'table' and ('table', n) not in _SCHEMA}
    if extra:
        raise ValueError('This workspace file holds something Felixa Phantom did not write.')
    return data


def open_session(blob: bytes | None = None, gate=None, seed=None, renew=None) -> str:
    """Starts a visit with the person's workspace (or an empty one) and returns the random key for the cookie. ValueError for a workspace file that cannot be used."""
    data = check_blob(blob) if blob else None
    folder = Path(tempfile.mkdtemp(prefix='visit-', dir=root()))
    folder.chmod(0o700)
    try:
        if data is not None:
            (folder / DB_NAME).write_bytes(data)
            (folder / DB_NAME).chmod(0o600)
        tok = config.WORKSPACE.set(str(folder))
        try:
            import maintenance
            import store
            store.init_db()
            if data is None and seed is not None:
                seed()                                  # a brand new workspace may start with something in it (the demo of a trial)
            if data is not None:
                maintenance.expire()                    # messages past the retention time go when the workspace is opened; the numbers stay
                if renew is not None:
                    try:
                        renew()                         # a demo the person has not touched is brought up to date
                    except Exception:
                        log.exception('the demo could not be renewed')     # the workspace opens all the same
        finally:
            config.WORKSPACE.reset(tok)
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    token = secrets.token_urlsafe(32)
    with _LOCK:
        visit = Visit(folder, CLOCK())
        visit.gate = gate
        _VISITS[_key(token)] = visit
    return token


def get(token: str | None) -> Visit | None:
    """The visit a cookie key belongs to (and marks it as in use), or None."""
    if not token:
        return None
    with _LOCK:
        visit = _VISITS.get(_key(token))
        if visit is not None:
            if CLOCK() - visit.last > idle_seconds():
                _VISITS.pop(_key(token), None)
                shutil.rmtree(visit.folder, ignore_errors=True)
                return None
            visit.last = CLOCK()
        return visit


def export_blob(visit: Visit) -> bytes:
    """The workspace as a small zip with one database file, for the device to keep."""
    scratch = visit.folder / 'export.tmp'
    try:
        with contextlib.closing(sqlite3.connect(visit.db)) as src, contextlib.closing(sqlite3.connect(scratch)) as dst:
            src.backup(dst)
        data = scratch.read_bytes()
    finally:
        with contextlib.suppress(OSError):
            scratch.unlink()
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        z.writestr(MEMBER, data)
    return out.getvalue()


def close(token: str | None) -> bool:
    """Deletes the visit's folder now. True when there was one."""
    if not token:
        return False
    with _LOCK:
        visit = _VISITS.pop(_key(token), None)
    if visit is None:
        return False
    shutil.rmtree(visit.folder, ignore_errors=True)
    return True


def sweep() -> int:
    """Deletes the folders of visits that have been idle too long. Returns how many."""
    gone = []
    with _LOCK:
        for key, visit in list(_VISITS.items()):
            if CLOCK() - visit.last > idle_seconds():
                gone.append(_VISITS.pop(key))
    for visit in gone:
        shutil.rmtree(visit.folder, ignore_errors=True)
    return len(gone)


def wipe_all() -> None:
    """Start of the server: nothing from an earlier run is kept."""
    shutil.rmtree(root(), ignore_errors=True)
    root()
    with _LOCK:
        _VISITS.clear()


def count() -> int:
    with _LOCK:
        return len(_VISITS)
