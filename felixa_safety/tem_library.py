"""The TEM library: every behaviour the app knows, in ONE list with the TEM stage of each, built from the existing libraries (nothing is copied, so no duplicate can drift):
Toxic (toxic_library, TX-), gaming (tem_gaming, GM-), High Risk wording and plans (hate.CATALOGUE, V and H), the 8 safety detectors (D), the 55-alert library (be_safety55, FBI-).
Stage: 2 mild (FEM's S2), 3 Toxic, 4 Very toxic, 5 High Risk (shown by TEM as its own field). Pre-toxic behaviours (131) and the 12 conflict detectors belong to FEM's S0 to S2 and are not listed here.
`read`: "word rules" (a narrow word rule reads it today), "phrase rules" (a phrase-shape reader in tem_detectors reads it, held), "ai" (a local AI reads it, held), "definition" (nothing reads it yet). The sheet's word lists (tem_lexicon) are a word layer on top, by category, not entries.
`overlaps`: entries that name the same behaviour; one match, never two. Describes messages, never people. Names only, no word list, unvalidated, never an alert."""
from __future__ import annotations

from . import be_safety55, hate, tem, tem_gaming, toxic_library, toxic_words

VERSION = "0.1.0-definitions"
_WORD_RULE_FBI = {"FBI-001", "FBI-002", "FBI-010", "FBI-046", "FBI-009", "FBI-007", "FBI-008", "FBI-011", "FBI-006", "FBI-005", "FBI-012", "FBI-003"}
_WORD_RULE_DET = {"D01", "D02", "D04", "D06", "D08", "D09", "D15", "D16"}


def tem_detectors_ids() -> set:
    from . import tem_detectors
    return set(tem_detectors.READS)


def entries() -> list[dict]:
    out: list[dict] = []
    def add(i, source, title, stage, read, what="", overlaps=()):
        out.append({"id": i, "source": source, "title": title, "stage": stage, "read": read, "what": what, "overlaps": list(overlaps)})
    for e in toxic_library.ENTRIES:
        add(e["id"], "Toxic library", e["title"], tem.TOXIC_LEVEL[e["id"]], "word rules" if e["id"] in toxic_words.ENTRIES else "definition", e["what"])
    for e in tem_gaming.ENTRIES:
        add(e["id"], "Gaming", e["title"], e["stage"], "phrase rules" if e["id"] in tem_detectors_ids() else "definition", e["what"], e["links"])
    for i, title, kind, _act, what, _ex, _urg in hate.CATALOGUE:
        add(i, f"High Risk, {kind.lower()}", title, 4 if i in tem.LIBRARY_S4 else tem.HR, "ai", what)
    from . import reads
    for d in reads():
        if d.get("group") == "safety": add(d["id"], "High Risk detector", d["name"], 3 if d["id"] in tem.COERCION_S3 else tem.HR, "word rules" if d["id"] in _WORD_RULE_DET else "definition", d.get("needs", ""), d.get("alert_ids") or ())
    for e in be_safety55.entries():
        add(e["id"], f"High Risk, {e['category']}", e["title"], 3 if e["id"] in tem.COERCION_S3 else tem.HR, "word rules" if e["id"] in _WORD_RULE_FBI else "definition")
    return out


def by_stage() -> dict[int, list[dict]]:
    r: dict[int, list[dict]] = {2: [], 3: [], 4: [], tem.HR: []}
    for e in entries(): r[e["stage"]].append(e)
    return r


def markdown() -> str:
    es = entries(); st = by_stage()
    head = ["# TEM library: everything on one list (generated from the code, do not edit)", "",
            "Stage 2 = mild (FEM's S2), S3 Toxic, S4 Very toxic, HR High Risk. Pre-toxic behaviours and the conflict detectors are FEM's S0 to S2 and are not listed. Names only; no word list; unvalidated; every match is held for a person, never an alert.", "",
            f"{len(es)} entries: " + ", ".join(f"{len(st[k])} at {tem.NAMES[k]}" for k in (2, 3, 4, tem.HR)) + f"; read today: {sum(e['read'] == 'word rules' for e in es)} by word rules, {sum(e['read'] == 'ai' for e in es)} by a local AI, {sum(e['read'] == 'phrase rules' for e in es)} by phrase rules (tem_detectors), {sum(e['read'] == 'definition' for e in es)} definitions only.", ""]
    for k in (2, 3, 4, tem.HR):
        head += [f"## {tem.NAMES[k]} ({len(st[k])})", "", "| ID | Behaviour | Source | Read today | Overlaps |", "|---|---|---|---|---|"]
        head += [f"| {e['id']} | {e['title']} | {e['source']} | {e['read']} | {', '.join(e['overlaps'])} |" for e in st[k]]
        head.append("")
    return "\n".join(head)
