"""The release record: which detectors a person has approved for live use, and the switch that makes the engine run only those.

A detector is approved only through `approve`, which refuses unless a validation report (scripts/be_validate.py, built from REAL consented, de-identified, adjudicated cases) says the detector passed the gate.
The approval is stored with the approver's name, the time and a hash of that report, so it can be checked later. With FELIXA_BI_REQUIRE_RELEASE=1 only approved detectors run; by default (development) all implemented
detectors run, unvalidated, as they have throughout development, and the catalogue shows `validated: false` for every one without an approval. Revoking removes the record."""
from __future__ import annotations
import hashlib, json, os
from datetime import datetime
from pathlib import Path

RELEASE_VERSION = "0.1.0"


def _file() -> Path:
    return Path(os.getenv("FELIXA_BE_RELEASE_FILE") or Path(__file__).resolve().parent / "data" / "be_release.json")


def required() -> bool:
    return os.getenv("FELIXA_BI_REQUIRE_RELEASE", "0") == "1"


def load() -> dict:
    try: return json.loads(_file().read_text(encoding="utf-8"))
    except (OSError, ValueError): return {}


SAFETY_DETECTORS = frozenset({"D01"})      # detectors whose alerts are on the restricted Safety route: never live without the safeguarding readiness record (decision D-11)


def approved() -> set[str]:
    """Detectors with a complete approval record (approver, time, report hash and a passed gate). A Safety-route detector also needs the safeguarding readiness record to be complete, whatever its approval record says."""
    from . import be_safeguarding as sg
    ok = {d for d, r in load().items() if isinstance(r, dict) and r.get("approved_by") and r.get("report_sha256") and r.get("gate_passed") is True}
    return ok if sg.live_safety_allowed() else ok - SAFETY_DETECTORS


def approve(detector: str, approved_by: str, report_path: str, now: datetime | None = None) -> dict:
    """Approves one detector from a validation report file. Raises ValueError with the reasons when the report does not show the detector passing the gate."""
    raw = Path(report_path).read_bytes(); rep = json.loads(raw)
    g = (rep.get("gate") or {}).get("detectors", {}).get(detector)
    if g is None: raise ValueError(f"The report has no gate result for {detector}.")
    if not g.get("eligible"): raise ValueError(f"{detector} did not pass the gate: " + "; ".join(g.get("reasons") or ["no reasons recorded"]))
    if not (approved_by or "").strip(): raise ValueError("Say who is approving.")
    if detector in SAFETY_DETECTORS:
        from . import be_safeguarding as sg
        if not sg.live_safety_allowed(): raise ValueError(f"{detector} feeds a Safety alert. Not approved: " + "; ".join(sg.missing()) + ".")
    rec = load(); rec[detector] = {"approved_by": approved_by.strip(), "approved_at": (now or datetime.utcnow()).isoformat(), "report_sha256": hashlib.sha256(raw).hexdigest(), "gate_passed": True,
                                   "criteria": (rep.get("gate") or {}).get("criteria"), "validation_version": rep.get("version")}
    f = _file(); f.parent.mkdir(parents=True, exist_ok=True); f.write_text(json.dumps(rec, indent=1), encoding="utf-8")
    return rec[detector]


def revoke(detector: str) -> bool:
    rec = load()
    if detector not in rec: return False
    del rec[detector]; _file().write_text(json.dumps(rec, indent=1), encoding="utf-8"); return True


def describe() -> dict:
    a = approved()
    return {"version": RELEASE_VERSION, "required": required(), "approved": sorted(a), "safety_detectors": sorted(SAFETY_DETECTORS),
            "note": ("Only approved detectors run." if required() else "Release gate not enforced (development mode): every implemented detector runs, unvalidated. Set FELIXA_BI_REQUIRE_RELEASE=1 to run only approved ones.")}
