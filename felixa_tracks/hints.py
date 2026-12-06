"""The few helpers of Hermit's hints.py that tracks_ai.py uses."""
import re

CALL_GUARD = 180.0
WITHHELD = "[message withheld]"
SHOWN_CHARS = 600
MAX_NUMBER_CHARS = 24


def _clean_line(text):
    return re.sub(r"\s+", " ", text or "").strip()[:SHOWN_CHARS]


def shown_line(m):
    return WITHHELD if m.get("hand") else ("[pasted text]" if m.get("pasted") else _clean_line(m["text"]))


def _whole(v, lo, hi):
    """A whole number from lo to hi as the AI wrote it. Never raises."""
    if isinstance(v, bool):
        return None
    if isinstance(v, str):
        t = v.strip()
        if len(t) > MAX_NUMBER_CHARS or not t.isdigit():
            return None
        try:
            v = int(t)
        except ValueError:
            return None
    if isinstance(v, float):
        if v != v or v in (float("inf"), float("-inf")) or not v.is_integer():
            return None
        v = int(v)
    if not isinstance(v, int):
        return None
    return v if lo <= v <= hi else None
