"""The badge and alert catalogue of the behavioural intelligence engine.

IMPORTANT: this catalogue is NEW as a badge catalogue. The repository audit (docs/felixa-integration-audit.md, item 4) found no earlier behavioural badge or alert catalogue or identifiers anywhere in the repository.
Version 1.2.0 adds, for each alert, its route and canonical event from the library (decision D-01 reconciliation, one incident = one alert), a record of the retired engine IDs, and the minor-specific alerts that stay non-operational (D-06, D-11).
Version 1.1.0 aligns the engine with the FBI library review (docs/fbi/revised, PR 5 on GitHub): alerts no longer have identifiers of their own and use the library's IDs, and badges use the non-colliding prefix BG-.
The first version used FA-01..FA-04 and FB-01..FB-03, which collide with the library's FA-01-01.. and FBI-xxx namespaces (decision D-01). Each entry lists `library_ids`, the library entries it implements in part.

Badges (BG-xx) are positive, from constructive findings only. Alerts carry library IDs (FBI-xxx, FA-xx-xx) and are for concerns, from risk findings only. The two streams never read each other. Neither reads the 13 communication attributes:
a friendly or a tense tone is context, never a trigger and never a cancellation. Some risk detectors (D04 secrecy, D05 commitment gaps) can only ever produce a clarification, never an alert."""
from __future__ import annotations
from . import be_safeguarding as _sg

CATALOGUE_VERSION = "1.2.0-new"
ORIGIN = "new"
EXPIRY_DAYS = 90                                  # a confirmed badge or alert lapses after this and must be re-reviewed, so stale or corrected findings do not persist
REVIEW_DAYS = {"urgent": 2, "high": 7}            # alert review deadlines, counted from the run's creation

BADGES = [
    {"id": "BG-01", "name": "Constructive problem solving", "detector": "D10", "library_ids": ["FA-05-11", "FA-04-11"], "gate": "A protective D10 match whose evidence is at least partial (a later report that the agreed step was done)."},
    {"id": "BG-02", "name": "Boundary respected", "detector": "D11", "library_ids": ["FA-02-15"], "gate": "A protective D11 match: a limit was stated, accepted, and no later pressure from the requester is in the data."},
    {"id": "BG-03", "name": "Repair completed", "detector": "D12", "library_ids": ["FA-03-09", "FA-01-12"], "gate": "A protective D12 match: acknowledgement, a commitment, and a later report that it was done, with no later hostility."},
]
ALERTS = [
    {"id": "FBI-056", "name": "Direct threat", "detector": "D01", "library_ids": ["FBI-056", "FBI-001"], "route": "safety", "canonical_event": "EV-SERIOUS-VIOLENCE-THREAT-OR-SOLICITATION", "gate": "A D01 finding at urgent human review (a harm is named, in a message addressed to someone)."},
    {"id": "FBI-002", "name": "Blackmail or exposure threat", "detector": "D15", "library_ids": ["FBI-002"], "route": "safety", "canonical_event": "EV-EXPOSURE-THREAT-FOR-COMPLIANCE", "gate": "A D15 finding: private material is threatened with exposure unless something is done (one message is enough for review)."},
    {"id": "FBI-046", "name": "Identity document confiscation", "detector": "D16", "library_ids": ["FBI-046"], "route": "safety", "canonical_event": "EV-IDENTITY-DOCUMENT-CONFISCATION", "gate": "A D16 finding: someone says they are keeping another person's identity papers until that person works or pays."},
    {"id": "FA-02-03", "name": "Pressure after a refusal", "detector": "D02", "library_ids": ["FA-02-03", "FBI-010"], "route": "org", "canonical_event": "EV-BOUNDARY-PRESSURE-AFTER-REFUSAL", "gate": "A D02 finding that is a concerning pattern, or that includes a threat."},
    {"id": "FA-02-02", "name": "Guilt-based compliance concern", "detector": "D03", "library_ids": ["FA-02-02"], "route": "org", "canonical_event": "EV-GUILT-OR-EMOTIONAL-LEVERAGE", "gate": "A D03 finding that is a concerning pattern (recurs across separate episodes)."},
    {"id": "FA-01-04", "name": "Personal attack escalation", "detector": "D07", "library_ids": ["FA-01-04"], "route": "org", "canonical_event": None, "gate": "A D07 finding that is a concerning pattern (recurs across separate episodes)."},
]
# The engine's first-draft IDs, retired by D-01. They are never reused for anything else; a reader that still holds one resolves it here. They were never written to storage (decisions are keyed by a finding key), so nothing stored needs migrating.
LEGACY_IDS = {"FA-01": "FBI-056", "FA-02": "FA-02-03", "FA-03": "FA-02-02", "FA-04": "FA-01-04", "FB-01": "BG-01", "FB-02": "BG-02", "FB-03": "BG-03"}
SAFETY_ALERT_IDS = {a["id"] for a in ALERTS if a["route"] == "safety"}      # alerts on the restricted Safety route: held until the safeguarding readiness record is complete (D-11)
CLARIFICATION_ONLY = {"D13": "Dismissal of a raised concern: a question about whether the person felt heard; a reply can be a kind reassurance, so it is never an alert.",
                      "D14": "Mocking or sarcastic replies: a question about whether the person addressed is comfortable; sarcasm is style as well as conduct, so it is never an alert.",
                      "D04": "Secrecy or isolation request: restriction of independent support cannot be seen, so this is a question, never an alert.",
                      "D05": "Repeated commitment gap: a process question; a missing update is not evidence of failure.",
                      "D06": "Stated retaliatory exclusion: a question about whether the exclusion was tied to the complaint; no exclusion event is stored, so it is never an alert.",
                      "D08": "Stated third-party pressure: a question about the claim and who was asked; who the third parties are is not stored, so it is never an alert.",
                      "D09": "Stated information withholding: a question about whether there is a legitimate reason; access records are not stored, so it is never an alert.",
                      "D17": "Stated punitive silence: a question about whether the silence is tied to a demand; it is never an alert.",
                      "D18": "Belittling comparison or challenge to belonging: a question about intent and fit; it is never an alert.",
                      "D19": "Resentful or punitive compliance: a question about whether the agreement is resentful or just tired; it is never an alert."}
def resolve_id(x: str) -> str:
    """A current ID for a current or retired engine ID. Unknown strings are returned unchanged."""
    return LEGACY_IDS.get(x, x)


BADGE_OF = {b["detector"]: b["id"] for b in BADGES}
ALERT_OF = {a["detector"]: a["id"] for a in ALERTS}
ALERT_ORDER = ["D15", "D16", "D01", "D02", "D03", "D07"]       # which alert names a finding when several detectors saw the same incident (the more specific exposure and document alerts first)

ACTIONS = {"alert": ["confirm", "dismiss_context_explains", "dismiss_not_a_concern", "needs_more_information"], "badge": ["accept", "dismiss"], "clarification": ["answered", "not_applicable"]}


def describe() -> dict:
    return {"version": CATALOGUE_VERSION, "origin": ORIGIN, "marked_new": True, "library_alignment": "docs/fbi/revised (library 0.2.0-review): IDs follow the library; BG- badges",
            "note": "No earlier badge or alert catalogue existed in the repository, so these IDs are new and map to nothing earlier. They are not validated.",
            "legacy_ids": LEGACY_IDS, "safety_alert_ids": sorted(SAFETY_ALERT_IDS),
            "minor_specific": {"ids": list(_sg.MINOR_SPECIFIC) + list(_sg.MINOR_SPECIFIC_CANDIDATES), "operational": False, "implemented": False,
                               "why": "These alerts need an age status. A stated age can only send a finding to restricted review; no detector, alert or badge uses it. They stay non-operational until a legal review and approved safeguarding procedures are recorded (D-06, D-11, D-19)."},
            "safeguarding": _sg.status(),
            "badges": [{**b, "stream": "constructive"} for b in BADGES], "alerts": [{**a, "stream": "risk"} for a in ALERTS], "clarification_only": CLARIFICATION_ONLY,
            "independence": "Badges come only from constructive findings and alerts only from risk findings. Neither stream reads the other, and neither reads the 13 attribute labels.",
            "expiry_days": EXPIRY_DAYS, "review_days": REVIEW_DAYS, "reviewer_actions": ACTIONS}
