"""FBSI Module B reference data inside the single engine: the 55 high-risk safety alert definitions and their proof obligations.

Source: the 55-alert specification and the proof obligations proposed in PR 3 (draft, shadow-only), brought in as REFERENCE DATA, not as a second detector pipeline (see docs/fbsi-module-b-compatibility-review.md).
Every definition is a design candidate: nothing here is validated and no entry is an executable rule just because it is listed. A semantic label never becomes a safety candidate on its own: each alert lists the
facts that must be independently supported and the earlier stages that must be separate, ordered messages. A tier is urgency only, never severity (decision D-02).
Entries the engine can read today are linked to their detector; every other entry stays a definition with its proof obligations until a reader and verified events exist."""
from __future__ import annotations
import json
from functools import lru_cache
from pathlib import Path
from . import be_catalogue

SAFETY_VERSION = "0.1.0-review"
_DIR = Path(__file__).resolve().parent / "data"
TIER_URGENCY = {"Critical": "urgent_review", "High": "priority_review", "Concern": "routine_review"}      # D-02: a source tier maps to urgency only; severity stays unknown until a person sets it
# What the engine can read today. Everything else is a definition with proof obligations.
COVERED = {
    "FBI-001": ("D01", "Conditional serious threats (if you don't ..., I will hurt you or your family) are read as the threat act; the alert shown is FBI-056 so one incident is raised once."),
    "FBI-002": ("D15", "Exposure of private material unless something is done, read from the stated wording."),
    "FBI-010": ("D02", "Pressure after a boundary: a request, a refusal, then renewed pressure by the requester (a merge candidate in the library review)."),
    "FBI-046": ("D16", "Keeping someone's passport or identity papers until they work or pay, read from the stated wording."),
}


@lru_cache(maxsize=1)
def _alerts() -> list[dict]:
    return json.loads((_DIR / "fbi_safety_55.json").read_text(encoding="utf-8"))["alerts"]


@lru_cache(maxsize=1)
def _obligations() -> dict:
    return json.loads((_DIR / "fbi_proof_obligations.json").read_text(encoding="utf-8"))["alerts"]


def entries() -> list[dict]:
    ob = _obligations(); out = []
    for a in _alerts():
        o = ob[a["id"]]; cov = COVERED.get(a["id"])
        out.append({"id": a["id"], "title": a["title"], "category": a["category"], "source_tier": a["initial_tier"], "urgency": TIER_URGENCY[a["initial_tier"]], "severity": "unknown", "route": "safety",
                    "minimum_evidence": a["minimum_evidence"], "positive_condition": a["positive_condition"], "exclusion_and_context_check": a["exclusion_and_context_check"],
                    "proof_obligations": {"act": o["act"], "required_facts": o["required_facts"], "prerequisite_stages": o["prerequisite_stages"]},
                    "state": "executable_shadow_in_part" if cov else "definition_with_proof_obligations", "detector": cov[0] if cov else None, "how_read": cov[1] if cov else None,
                    "validated": False, "confidence": "unassessed"})
    return out


def integrity() -> dict:
    a, ob = _alerts(), _obligations(); ids = [x["id"] for x in a]; problems = []
    if ids != [f"FBI-{i:03d}" for i in range(1, 56)]: problems.append("the 55 identifiers FBI-001 to FBI-055 are not complete and in order")
    if set(ob) != set(ids): problems.append("proof obligations do not cover exactly the 55 alerts")
    if len({o["act"] for o in ob.values()}) != len(ob): problems.append("two alerts share one act name")
    bad_tier = [x["id"] for x in a if x["initial_tier"] not in TIER_URGENCY]
    if bad_tier: problems.append(f"unknown source tier on {bad_tier[:5]}")
    thin = [k for k, o in ob.items() if not o["required_facts"]]
    if thin: problems.append(f"alerts with no required facts: {thin[:5]}")
    live = {x["detector"] for x in be_catalogue.ALERTS}
    for fid, (did, _why) in COVERED.items():
        if fid not in ids: problems.append(f"{fid} is not a source alert")
    return {"ok": not problems, "problems": problems, "entries": len(a), "with_obligations": len(ob), "covered_in_part": sorted(COVERED), "alert_detectors": sorted(live)}


def status() -> dict:
    es = entries(); by_state: dict = {}; by_tier: dict = {}
    for e in es: by_state[e["state"]] = by_state.get(e["state"], 0) + 1; by_tier[e["source_tier"]] = by_tier.get(e["source_tier"], 0) + 1
    return {"version": SAFETY_VERSION, "source": "FBSI Module B (PR 3), brought in as reference data", "validated": False, "integrity": integrity(), "by_state": by_state, "by_source_tier": by_tier, "entries": es,
            "rule": "A tier is urgency only. Every alert needs its listed facts independently supported and its prerequisite stages in separate earlier messages; a label alone never creates a candidate.",
            "limits": ["Most entries are definitions: a semantic reader and verified events (age, identity, source) do not exist yet.", "Nothing is validated and no Safety alert is live (decision D-11)."]}
