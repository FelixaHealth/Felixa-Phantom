"""Ollama reads alongside: when the chosen engine is not Ollama, Ollama can read the same messages at the same time.

The chosen engine's reading is the result. Nothing here changes a level, a number or a flag: what Ollama marks is kept apart, and the results pages list the messages that
Ollama marked and the main reading did not, for the person to check. Ollama only: the messages (names already replaced when they were added) go to the model server the app
already uses and never to a cloud engine, and a model that Ollama itself would run in the cloud is never picked.

"Marked" means flagged by Vibe Check. A message the main reading flagged, or rated clearly Aggressive, Rude, Disrespectful or Judgmental, is not listed again."""
import contextvars
import logging
import threading
import time

import analysis
import cloud
import config
import model
import rules
import store
from vibe_check import ingest, run_vibe_check
from vibe_check.common import short_date, type_label

log = logging.getLogger('bei.alongside')
WAITING = 'Waiting for Ollama to finish reading alongside…'


def is_ollama(engine) -> bool:
    """Whether a check's engine is Ollama itself (no engine saved means the app's own model on Ollama)."""
    return not cloud.is_cloud(engine) and not rules.is_rules(engine)


def reader_model(models):
    """The downloaded Ollama model that reads alongside: the app's own, else the first other one. None when there is none that runs on the Ollama machine itself."""
    here = [m['name'] for m in models if not m.get('remote') and not m['name'].endswith(('-cloud', ':cloud')) and 'embed' not in m['name']]
    want = config.model_name()
    return next((name for name in (want, want + ':latest') if name in here), here[0] if here else None)


class _Stopped(BaseException):
    """The check no longer wants the answer. A BaseException, so that Vibe Check's own error handling cannot swallow it and carry on."""


class Reading:
    """One reading alongside one check, on a thread of its own. It never touches the database: `finish` hands its result to the worker, which saves it."""

    def __init__(self, units, sensitivity, size, name, context=''):
        self.context = context
        self.units, self.sensitivity, self.size, self.model = units, sensitivity, size, name
        self.result = {'status': 'failed', 'model': name}
        self._stop = threading.Event()
        self.thread = threading.Thread(target=contextvars.copy_context().run, args=(self._read,), daemon=True, name='ollama-alongside')
        if name:
            self.thread.start()

    def _call(self, instructions, input_text, schema=None):
        if self._stop.is_set():
            raise _Stopped
        if self.context:                                              # the environment's settings, names replaced (runsettings)
            instructions = f'{instructions}\n\n{self.context}'
        return model.local_model_call(instructions, input_text, model=self.model, schema=schema)

    def _read(self):
        try:
            found = run_vibe_check(self.units, self._call, sensitivity=self.sensitivity, synthesize=False, **self.size)
            if found['status'] == 'ok':
                self.result = {'status': 'partial' if found.get('failed_n') else 'done', 'model': self.model, 'read_n': found['analyzed_n'], 'unread_n': found.get('failed_n', 0),
                               'flagged': [{k: f.get(k) for k in ('message', 'type', 'severity', 'source', 'timestamp')} for f in found['flagged']]}
            elif found['status'] == 'insufficient':
                self.result = {'status': 'few', 'model': self.model}
        except _Stopped:
            pass
        except Exception:
            log.exception('Ollama could not read alongside')

    def finish(self, progress) -> dict:
        """Waits for the reading, up to FELIXA_ALONGSIDE_WAIT seconds after the chosen engine finished. `progress` also raises when the person cancels the check."""
        deadline = time.monotonic() + config.alongside_wait()
        while self.thread.is_alive() and time.monotonic() < deadline:
            progress(WAITING)
            self.thread.join(1.0)
        if self.thread.is_alive():
            log.warning('Ollama was still reading alongside after the wait; the check ends without it')
            self.stop()
            return {'status': 'failed', 'model': self.model}
        return self.result

    def stop(self):
        """Nothing more is sent to Ollama for this reading. A request already on its way finishes or times out by itself."""
        self._stop.set()


def start(units, sensitivity, size, context='') -> Reading:
    """Starts Ollama on `units`. When Ollama is not there, the reading is already over and says that it did not finish."""
    return Reading(units, sensitivity, size, reader_model(model.local_models()), context)


def marked_by_main(aid, vibe) -> set:
    """The messages (as Vibe Check reads them: passages) that the reading of the chosen engine marked."""
    texts = {f.get('message') for f in vibe.get('flagged') or []} if vibe and vibe.get('status') == 'ok' else set()
    for text in store.texts_rated_hostile(aid, analysis.TOXIC):
        texts.update(ingest.passages(text))
    return texts


def view(aid, vibe):
    """What the results pages show under "Also found by Ollama", or None when the check did not ask Ollama to read alongside."""
    kept = store.latest_alongside(aid)
    if not kept:
        return None
    seen, only = marked_by_main(aid, vibe), []
    for f in sorted(kept.get('flagged') or [], key=lambda f: -int(f.get('severity') or 0)):
        text = f.get('message')
        if text in seen:
            continue
        seen.add(text)                  # the same words twice are listed once
        only.append({'message': text, 'kind': type_label(f.get('type') or 'other'), 'severity': int(f.get('severity') or 0),
                     'meta': ' · '.join(x for x in (f.get('source'), short_date(f['timestamp']) if f.get('timestamp') else '') if x)})
    return {'status': kept.get('status'), 'model': kept.get('model') or '', 'read_n': kept.get('read_n', 0), 'unread_n': kept.get('unread_n', 0), 'only': only}
