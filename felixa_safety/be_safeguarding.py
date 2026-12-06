"""The safeguarding readiness record: a permanent release requirement (decision D-11, and D-06 and D-19 for minor-specific alerts).

NO LIVE SAFETY ALERT without all three of:
  1. a named, qualified safeguarding reviewer,
  2. an independent second reviewer for critical cases (a different person; the first reviewer cannot be the second),
  3. an approved emergency-response protocol (a reference, who approved it, and when).
MINOR-SPECIFIC safety alerts additionally need a recorded legal review (child-protection reporting duties, privacy and employment law for the sector and jurisdiction, D-19) and approved safeguarding procedures.

Until the record is complete, a Safety-route alert is shown to the person who owns the run as HELD: it is a candidate for reading, it is not operational, it cannot be confirmed, and it triggers nothing.
The record is a file (data/be_safeguarding.json, or FELIXA_BE_SAFEGUARDING_FILE) that only a person with access to the server can write, in the same spirit as the detector release record (be_release.py).
It holds names and references of staff and policies, never anything about the people analysed. The app cannot create it, and there is deliberately no API that does."""
from __future__ import annotations
import json, os
from pathlib import Path

SAFEGUARDING_VERSION = "1.0.0"
ROLES = ("reviewer", "second_reviewer")
MINOR_SPECIFIC = ("FBI-004", "FBI-013", "FBI-015", "FBI-016", "FBI-017", "FBI-018", "FBI-019", "FBI-020", "FBI-027", "FBI-030", "FBI-055")      # library 0.2.0-review: the Safety entries that need an age status (plus candidate FBI-066)
MINOR_SPECIFIC_CANDIDATES = ("FBI-066",)


def _file() -> Path:
    return Path(os.getenv("FELIXA_BE_SAFEGUARDING_FILE") or Path(__file__).resolve().parent / "data" / "be_safeguarding.json")


def load() -> dict:
    try: return json.loads(_file().read_text(encoding="utf-8"))
    except (OSError, ValueError): return {}


def _person(x) -> bool:
    return isinstance(x, dict) and all(isinstance(x.get(k), str) and x[k].strip() for k in ("name", "role", "qualification"))


def _approval(x) -> bool:
    return isinstance(x, dict) and all(isinstance(x.get(k), str) and x[k].strip() for k in ("reference", "approved_by", "approved_on"))


def missing(rec: dict | None = None) -> list[str]:
    """What stands between this deployment and live Safety alerts, in plain words. Empty when the record is complete."""
    rec = load() if rec is None else rec; out = []
    if not _person(rec.get("reviewer")): out.append("a named, qualified safeguarding reviewer (name, role, qualification)")
    sec = rec.get("second_reviewer")
    if not _person(sec): out.append("an independent second reviewer for critical cases (name, role, qualification)")
    elif _person(rec.get("reviewer")) and sec["name"].strip().lower() == rec["reviewer"]["name"].strip().lower(): out.append("a second reviewer who is a different person from the first reviewer")
    if not _approval(rec.get("emergency_protocol")): out.append("an approved emergency-response protocol (reference, approved by, approved on)")
    return out


def live_safety_allowed() -> bool:
    return not missing()


def minor_missing(rec: dict | None = None) -> list[str]:
    rec = load() if rec is None else rec; out = list(missing(rec))
    if not _approval(rec.get("legal_review")): out.append("a recorded legal review of child-protection reporting duties and sector law (reference, approved by, approved on)")
    if not _approval(rec.get("safeguarding_procedures")): out.append("approved safeguarding procedures for minors (reference, approved by, approved on)")
    return out


def minor_specific_allowed() -> bool:
    return not minor_missing()


def status() -> dict:
    """What an operator may see: whether the requirements are met and what is missing. No names."""
    m, mm = missing(), minor_missing()
    return {"version": SAFEGUARDING_VERSION, "live_safety_alerts": not m, "missing": m, "minor_specific_alerts": not mm, "minor_specific_missing": mm,
            "minor_specific_ids": list(MINOR_SPECIFIC) + list(MINOR_SPECIFIC_CANDIDATES),
            "rule": "No live Safety alert without a named qualified safeguarding reviewer, an independent second review for critical cases and an approved emergency-response protocol. "
                    "Minor-specific alerts also need a recorded legal review and approved safeguarding procedures. This is a permanent release requirement, not a setting."}


def hold_reason(minor: bool = False) -> str | None:
    """Why a Safety-route alert is held, or None when it may be live."""
    m = minor_missing() if minor else missing()
    return None if not m else "Held: not operational until " + "; ".join(m) + "."
