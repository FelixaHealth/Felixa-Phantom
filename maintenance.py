"""Keeps a workspace small and private: deletes messages after the retention time, then gives the space back to the file.

The server keeps nothing between visits, so this runs when a workspace is opened (see vault.open_session), on that workspace only.
What is deleted is the same as the "Delete evidence and results" button: the messages and every result that quotes them. The numbers of each check
(vibe_history, measure_history, check_facts) stay, so progress reports and forecasts keep working. The numbers of a check are saved before its
messages go, so a check that ran before facts.py existed is not lost.
"""
import logging

import facts
import parentid
import store

log = logging.getLogger('bei')


def expire(now=None) -> list:
    """Deletes the messages of every workplace in the open workspace that is past the retention time. Returns the ids cleared. Never raises."""
    cleared = []
    try:
        store.expire_offences(parentid.RETENTION_DAYS, now)
        for aid in store.expirable(store.retention_days(), now):
            try:
                facts.record(aid)                       # keep the numbers first
                store.clear_evidence(aid)
                cleared.append(aid)
            except Exception:
                log.exception('could not expire the messages of community %s', aid)
        if cleared:
            store.compact()                             # a smaller workspace file to keep on the device
    except Exception:
        log.exception('retention run failed')
    return cleared
