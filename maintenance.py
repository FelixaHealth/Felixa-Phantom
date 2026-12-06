"""Housekeeping that keeps storage small and private: deletes messages after the retention time, then gives the space back to the disk.

What is deleted is the same as the "Delete evidence and results" button: the messages and every result that quotes them. The numbers of each check
(vibe_history, measure_history, check_facts) stay, so progress reports and forecasts keep working. The numbers of a check are saved before its
messages go, so a check that ran before facts.py existed is not lost.
"""
import logging
import os
import threading

import facts
import store

log = logging.getLogger('bei')
FIRST_RUN_SECONDS = 60
EVERY_SECONDS = 6 * 3600


def expire(now=None) -> list:
    """Deletes the messages of every workplace that is past the retention time. Returns the ids cleared. Never raises."""
    cleared = []
    try:
        for aid in store.expirable(store.retention_days(), now):
            try:
                facts.record(aid)                       # keep the numbers first
                store.clear_evidence(aid)
                cleared.append(aid)
            except Exception:
                log.exception('could not expire the messages of workplace %s', aid)
        if cleared:
            store.compact()
            log.info('retention: messages of %d workplace(s) deleted', len(cleared))
    except Exception:
        log.exception('retention run failed')
    return cleared


def start(first=FIRST_RUN_SECONDS, every=None):
    """Runs `expire` in a background thread: once shortly after start, then every few hours. Returns a function that stops it. FELIXA_MAINTENANCE=0 switches it off."""
    if os.getenv('FELIXA_MAINTENANCE', '1') == '0':
        return lambda: None
    stop = threading.Event()
    gap = every or int(os.getenv('FELIXA_MAINTENANCE_SECONDS', EVERY_SECONDS) or EVERY_SECONDS)

    def loop():
        wait = first
        while not stop.wait(wait):
            expire()
            wait = gap
    threading.Thread(target=loop, name='retention', daemon=True).start()
    return stop.set
