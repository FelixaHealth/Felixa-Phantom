"""Reads Conflict, Empathy and Passive-aggressive the way Felixa Hermit does, with Phantom's own model call.

With a language model: Hermit's definitions and prompt (tracks_ai.DEFS, system_prompt), windows of 30 messages with 3 earlier messages as context, and Hermit's answer checks
(tracks_ai.validate: only message numbers that were asked, a confidence of 2 or more). With the Word rules engine, and for any message the model could not read, Hermit's word rules
(tracks.read_message). `read` returns {message id: {track: True/False}} for every message and a small report; it keeps and logs nothing."""
import logging

from . import tracks, tracks_ai

log = logging.getLogger('bei.tracks')
KEYS = ('conflict', 'empathy', 'passive')
ATTEMPTS = 2


def _prepared(units):
    return [{'i': n, 'label': u.get('actor_role') or 'P1', 'text': u['text'] or '', 'id': u['id']} for n, u in enumerate(units, 1)]


def _words(text):
    got = tracks.read_message(text)
    return {k: bool(got[k]) for k in KEYS}


def read(units, call=None, progress=None, parse=None):
    """`units` are [{'id', 'text', 'actor_role'}] in upload order. `call` is Phantom's model function (instructions, text, schema=) -> (answer text, model name); None reads with the word rules only.
    Returns ({id: {conflict, empathy, passive}}, {'by': 'ai' or 'words', 'ai': n, 'words': n, 'failed_windows': n})."""
    say = progress or (lambda _m: None)
    prepared = _prepared(units)
    result = {m['id']: None for m in prepared}
    report = {'by': 'words', 'ai': 0, 'words': 0, 'failed_windows': 0}
    if call is not None:
        report['by'] = 'ai'
        wins, _left_out = tracks_ai.limit(tracks_ai.make_windows(prepared, budget=tracks_ai.CHARS['ollama']))
        system = tracks_ai.system_prompt(KEYS)
        for w_no, win in enumerate(wins, 1):
            say(f'Reading Conflict, Empathy and Passive-aggressive ({w_no} of {len(wins)})…')
            lines = [(prepared[k]['i'], prepared[k]['label'], prepared[k]['text']) for k in win['shown']]
            nums = [prepared[k]['i'] for k in win['read']]
            got = None
            for attempt in range(ATTEMPTS):
                try:
                    text, _model = call(system, tracks_ai.user_prompt(lines, min(nums), max(nums)), schema=tracks_ai.SCHEMA)
                    raw = parse(text) if parse else None
                    if tracks_ai.items_of(raw) is None:
                        continue
                    read, marks = tracks_ai.validate(raw, nums, KEYS)
                    if read:
                        got = (read, marks)
                        break
                except Exception as e:                                  # a window that fails never stops the others
                    log.warning('tracks window %s attempt %s failed: %s', w_no, attempt + 1, e)
            if got is None:
                report['failed_windows'] += 1
                continue
            read, marks = got
            for n in read:
                result[prepared[n - 1]['id']] = {k: n in marks[k] for k in KEYS}
                report['ai'] += 1
    for m in prepared:
        if result[m['id']] is None:                                     # not read by the model (or no model): Hermit's word rules read it
            result[m['id']] = _words(m['text'])
            report['words'] += 1
    return result, report
