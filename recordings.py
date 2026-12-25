"""Recordings kept inside the app: the sound, its name, its folder and its transcript, all in the workspace database, so in the device vault they stay on the
person's device with everything else and nothing is written to their computer as a file.

The transcript kept here is the masked one (see confidential.protect), with the second each line starts at and the number of the speaker. It does not depend on
the messages of the check, so it can still be read after "New analytics" started the check from nothing."""
import json

import store
import vault

MAX_AUDIO_BYTES = 45_000_000          # one recording (an hour is about 14 MB, twice or three times that on some phones); a longer one keeps its text only
VAULT_SHARE = 0.6                     # of the workspace file the browser keeps: a fuller one could not be opened again


def _row(r) -> dict:
    d = {k: r[k] for k in r.keys()}
    try:
        d['lines'] = json.loads(d.get('lines') or '[]')
    except ValueError:
        d['lines'] = []
    return d


COLUMNS = 'id, analysis_id, folder_id, name, recorded, seconds, mime, digest, lines, created_at, LENGTH(audio) size'


def get(aid, rid):
    with store.db() as c:
        r = c.execute(f'SELECT {COLUMNS} FROM recordings WHERE analysis_id=? AND id=?', (aid, rid)).fetchone()
    return _row(r) if r else None


def listing(aid) -> list:
    """Newest first, without the sound."""
    with store.db() as c:
        rows = c.execute(f'SELECT {COLUMNS} FROM recordings WHERE analysis_id=? ORDER BY id DESC', (aid,)).fetchall()
    return [_row(r) for r in rows]


def find(aid, digest):
    with store.db() as c:
        r = c.execute(f'SELECT {COLUMNS} FROM recordings WHERE analysis_id=? AND digest=?', (aid, digest)).fetchone()
    return _row(r) if r else None


def audio(aid, rid):
    """(bytes, mime) of the sound, or None when the recording has none."""
    with store.db() as c:
        r = c.execute('SELECT audio, mime FROM recordings WHERE analysis_id=? AND id=?', (aid, rid)).fetchone()
    return (bytes(r['audio']), r['mime'] or 'audio/webm') if r and r['audio'] else None


def room_for(size: int) -> bool:
    """Whether the sound of one more recording of `size` bytes can be kept."""
    if size > MAX_AUDIO_BYTES:
        return False
    if not vault.enabled():
        return True
    with store.db() as c:
        kept = c.execute('SELECT COALESCE(SUM(LENGTH(audio)), 0) n FROM recordings').fetchone()['n']
    return kept + size <= vault.max_bytes() * VAULT_SHARE


def unique_name(aid, name: str, skip=None) -> str:
    """The name is also the source of the recording's messages, so no two sources of a community may share it."""
    with store.db() as c:
        taken = {r['name'] for r in c.execute('SELECT id, name FROM recordings WHERE analysis_id=?', (aid,)) if r['id'] != skip}
        mine = c.execute('SELECT name FROM recordings WHERE analysis_id=? AND id=?', (aid, skip)).fetchone() if skip else None
        taken |= {r['source_label'] for r in c.execute('SELECT DISTINCT source_label FROM communication_units WHERE analysis_id=?', (aid,))
                  if not mine or r['source_label'] != mine['name']}
    candidate, n = name, 1
    while candidate in taken:
        n += 1
        candidate = f'{name} ({n})'
    return candidate


def save(aid, name, folder_id, recorded, seconds, mime, sound, digest, lines) -> int:
    with store.db() as c:
        return c.execute('INSERT INTO recordings(analysis_id,folder_id,name,recorded,seconds,mime,audio,digest,lines) VALUES(?,?,?,?,?,?,?,?,?)',
                         (aid, folder_id, name, recorded, seconds, mime, sound, digest, json.dumps(lines))).lastrowid


def in_analysis(aid, name: str) -> int:
    """How many messages of the current check come from the recording."""
    with store.db() as c:
        return c.execute("SELECT COUNT(*) n FROM communication_units WHERE analysis_id=? AND source_label=? AND source_type='UPLOAD'", (aid, name)).fetchone()['n']


def rename(aid, rid, name: str) -> str:
    old = get(aid, rid)
    new = unique_name(aid, name, skip=rid)
    with store.db() as c:
        c.execute('UPDATE recordings SET name=? WHERE analysis_id=? AND id=?', (new, aid, rid))
        c.execute("UPDATE communication_units SET source_label=? WHERE analysis_id=? AND source_label=? AND source_type='UPLOAD'", (new, aid, old['name']))
        c.execute("UPDATE sources SET label=? WHERE analysis_id=? AND label=? AND source_type='upload_units'", (new, aid, old['name']))
        store._reskip(c, aid, old['name'], 'UPLOAD', new)
    return new


def move(aid, rid, folder_id) -> None:
    rec = get(aid, rid)
    with store.db() as c:
        c.execute('UPDATE recordings SET folder_id=? WHERE analysis_id=? AND id=?', (folder_id, aid, rid))
    store.move_source(aid, rec['name'], folder_id)


def delete(aid, rid) -> int:
    """Deletes the recording and takes its messages out of the check. Returns how many messages went."""
    rec = get(aid, rid)
    if not rec:
        return 0
    gone = store.remove_source(aid, rec['name'], 'UPLOAD')
    with store.db() as c:
        c.execute('DELETE FROM recordings WHERE analysis_id=? AND id=?', (aid, rid))
    store.empty_log()
    return gone
