"""Parent ID: one anonymous ID per person, the same in every environment and every upload of this workspace.

The ID is a keyed one-way hash (HMAC-SHA256) of the name the messages were written under. The name itself is never stored: it is read once, at import, where
`confidential.protect` replaces it with P1, P2 ... The key is random, made on first use and kept in the workspace, so it travels with the workspace on the person's
device and a different workspace gives different IDs. The same algorithm as Felixa Hermit's `offence_record.parent_id`.

A record is kept only when a person confirms a "breaks policy" match: the Parent ID, the policy code, the kind of behaviour and the day. No name and no words.

Limits, plainly: this is pseudonymisation, not anonymisation. Whoever holds the workspace (and so the key) can test a guessed name against an ID. A person who
changes their name gets a new ID, and two people who write under one name share it."""
import base64
import hashlib
import hmac
import re
import secrets
import unicodedata

import store

KEY_SETTING = 'parent_id_key'
RETENTION_DAYS = 180
# A label an app or an export puts in place of a name. It stands for a different person in every chat, so it never gets an ID.
NOT_A_NAME = re.compile(r'^(?:p ?\d+|p [a-z]|person [a-z]+|speaker(?: ?\d+)?|zzspk\d+|you|me|unknown|unassigned|member|someone|deleted user|deleted account)$')


def _norm(s) -> str:
    return unicodedata.normalize('NFKC', str(s or '')).casefold().strip()


def _key() -> bytes:
    have = store.setting(KEY_SETTING)
    if not have:
        have = secrets.token_hex(32)
        store.set_setting(KEY_SETTING, have)
    return bytes.fromhex(have)


def _code(key, text) -> str:
    return base64.b32encode(hmac.new(key, text.encode('utf-8'), hashlib.sha256).digest()).decode('ascii').rstrip('=')[:12]


def maker():
    """name -> 'P-XXXXXXXXXXXX', or '' for something that is not a person's name. The key is read once for a whole file."""
    key = _key()

    def make(name):
        h = _norm(name).lstrip('@')
        return '' if not h or NOT_A_NAME.match(h) else 'P-' + _code(key, '\x1f' + h)

    return make


def record_ref(person, code, when, text) -> str:
    """Tells one confirmed match from another without keeping its words: the same message confirmed again (the file added again) is the same record."""
    return _code(_key(), '\x1f'.join((person, code, str(when or ''), _norm(text))))
