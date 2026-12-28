"""Parent ID: one anonymous ID per person, the same in every environment and every upload of this workspace.

The ID is a keyed one-way hash (HMAC-SHA256) of the name the messages were written under. The name itself is never stored: it is read once, at import, where
`confidential.protect` replaces it with P1, P2 ... The key is random, made on first use and kept in the workspace, so it travels with the workspace on the person's
device and a different workspace gives different IDs. The same algorithm as Felixa Hermit's `offence_record.parent_id`.

A writer the file gives only as a label (Person A, Speaker 1, You) gets a one-chat ID, T-XXXXXXXXXXXX: made from the label and the chat's opening messages, so it holds
that person together inside one chat and never links two chats.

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
# A label an app or an export puts in place of a name. It stands for a different person in every chat, so it never gets a Parent ID.
NOT_A_NAME = re.compile(r'^(?:p ?\d+|p [a-z]|person [a-z]+|speaker(?: ?\d+)?|zzspk\d+|you|me|unknown|unassigned|member|someone|deleted user|deleted account)$')

# The labels that mean one person throughout a chat. The others (unknown, member, a deleted account ...) may cover several people and get no ID at all.
ONE_PERSON = re.compile(r'^(?:p ?\d+|p [a-z]|person [a-z]+|speaker ?\d+|zzspk\d+|you|me)$')
OPENING = 5          # the messages that tell one chat from another; a chat that grows keeps them, and so keeps its IDs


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


def maker(chat=None):
    """name -> 'P-XXXXXXXXXXXX'. With `chat` (its messages), a label that stands for one person there -> 'T-XXXXXXXXXXXX'. Anything else -> ''. The key is read once
    for a whole file."""
    key = _key()
    opening = '\x1e'.join('\x1f'.join((str(u.get('timestamp') or ''), _norm(u.get('sender')), _norm(u.get('text')))) for u in (chat or [])[:OPENING])

    def make(name):
        h = _norm(name).lstrip('@')
        if opening and ONE_PERSON.match(h):
            return 'T-' + _code(key, '\x1f'.join(('one-chat', opening, h)))
        return '' if not h or NOT_A_NAME.match(h) else 'P-' + _code(key, '\x1f' + h)

    return make


def record_ref(person, code, when, text) -> str:
    """Tells one confirmed match from another without keeping its words: the same message confirmed again (the file added again) is the same record."""
    return _code(_key(), '\x1f'.join((person, code, str(when or ''), _norm(text))))
