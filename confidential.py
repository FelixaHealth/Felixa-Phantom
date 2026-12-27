"""Confidentiality at the door: every message is stripped of names, contact details and original IDs the moment it is imported.

The approach is Felixa Hermit's (`anonymise.py`, `namepseudo.py`, `mask.py` there). It runs for every message, whatever the file or the engine, and cannot be switched off:

 - Every speaker becomes an alias (P1, P2 ... in the order they first write), never the name from the file. The same person has the same alias for the whole file; a
   later file in the same check gets new numbers, so two different people are never given one alias.
 - The names of the speakers are replaced wherever they stand inside the text, as the alias ("thanks Anna" becomes "thanks P1"; Anna's, Annas, Zoe/Zoë and @Anna too).
 - Emails, links, @handles, phone and card numbers and street addresses become [email], [link], [handle], [phone] and [address] (`mask.py`).
 - Every message gets a new ID (M1, M2 ...), and a reply is rewritten to the alias of the person it answers. A reply to someone who is not in the chat becomes "unknown" (None).
   No ID, user name or column from the file is kept: a unit holds only its text, source, time, role, alias, new ID and Parent ID (a one-way hash of the name, see
   `parentid.py`).
The map from the original names and IDs to the new ones exists only inside one call. It is never stored, returned or logged.

Limits, plainly: this is pseudonymisation, not anonymisation. A name nobody wrote a message under (someone only talked about), a nickname, a misspelling or a name in another
script can stay in the text; the masker can miss an unusual contact detail; times are kept; and a small group can be told apart by who answers whom."""
import re

import contact_mask as mask
import namepseudo
import privacy

LABEL_NUMBER = re.compile(r'^P(\d+)$')
ID_NUMBER = re.compile(r'^M(\d+)$')
DISCORD_MENTION = re.compile(r'<@[!&]?\d{5,}>')                                         # a Discord mention holds a user ID: gone before the phone masker sees digits
MENTION_LEFT = re.compile(r'<@[!&]?\d{5,}>|(?<![\w@])@(?!P\d+\b)[\w.\-]{2,32}')          # an @mention that is not an alias already


def _key(name) -> str:
    return ' '.join(str(name or '').split()).lower()


def next_numbers(senders, ids) -> tuple:
    """The first alias number and the first ID number still free, from the aliases (P7) and IDs (M12) already stored for the check."""
    labels = [int(m.group(1)) for s in senders if s and (m := LABEL_NUMBER.match(str(s)))]
    numbers = [int(m.group(1)) for i in ids if i and (m := ID_NUMBER.match(str(i)))]
    return max(labels, default=0) + 1, max(numbers, default=0) + 1


def protect(units, first_label=1, first_id=1, person=None) -> list:
    """Copies of the units with aliases, masked text and new IDs. The input is not changed. `person` (parentid.maker) gives each unit its Parent ID from the
    original name, which is read here and nowhere kept."""
    spoken = []                                                 # (key, spelling) of each speaker in the order they first write
    seen = {}
    raw = []
    for u in units:
        who = ' '.join(str(u.get('sender') or privacy.label_of(u.get('text')) or '').split())[:80]
        raw.append(who)
        if who and _key(who) not in seen:
            seen[_key(who)] = who
            spoken.append(who)
    labels = {who: f'P{first_label + i}' for i, who in enumerate(spoken)}
    alias = {_key(who): label for who, label in labels.items()}
    replacer = namepseudo.build(spoken, None, labels)
    original_ids = {}
    for i, u in enumerate(units):
        if u.get('external_id') not in (None, ''):
            original_ids.setdefault(str(u['external_id']), i)
    out = []
    for i, (u, who) in enumerate(zip(units, raw)):
        d = dict(u)
        text = replacer(str(u.get('text') or ''))
        text = mask.mask_text(DISCORD_MENTION.sub('[handle]', text))
        d['text'] = MENTION_LEFT.sub('@member', text)
        d['sender'] = alias.get(_key(who)) if who else None
        d['person'] = person(who) if person and who else ''
        target = str(u.get('reply_to') or privacy.mention_of(u.get('text')) or '').strip().lstrip('@')
        reply = alias.get(_key(target))
        if reply is None and target in original_ids:                   # the reply names a message: it becomes the person who wrote that message
            writer = raw[original_ids[target]]
            reply = alias.get(_key(writer)) if writer else None
        d['reply_to'] = reply
        d['external_id'] = f'M{first_id + i}'
        out.append(d)
    return out
