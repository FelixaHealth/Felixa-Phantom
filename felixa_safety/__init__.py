"""FELIXA Safety (FBSI) inside PTB: twenty detectors that read what messages DO (a request, a refusal, a threat, a repeated push, a secrecy request, wording that exposes private material or keeps identity papers),
with the 55 high-risk alert definitions as reference data. The engine files are the ones of Felixa Behavioural Intelligence (backend/be_*.py), copied with their import lines unchanged; nothing in this package imports the
application. Only literal word rules run, here, on this computer. Nothing is validated.

HELD, ALWAYS. No named qualified reviewer, no independent second reviewer and no approved emergency protocol exist (decision D-11), so no match is an alert: every risk match is "held for a person to review", with the
questions to ask and the other explanations. A match is about messages, never about a person. Not finding anything does not mean a chat is safe. Confidence stays "unassessed"; a tier is urgency only."""
from __future__ import annotations
from datetime import datetime, timezone
from typing import Mapping, Sequence

from . import be_acts, be_catalogue, be_detectors, be_ledger, be_safety55, org_signals, hate, threat_words, coercion_words, coercion_words2, toxic_words, toxic_library, toxic_promote, tem, tem_lexicon, tem_detectors

threat_words.install()          # PTB's own wordings of threats join the engine's word rules (the engine files stay as copied; see threat_words.py)
coercion_words2.install()        # four more (FBI-006, 005, 012, 003) read by word rules (coercion_words2.py)
coercion_words.install()        # four more coercion alerts (FBI-009, 007, 008, 011) read by word rules, inside one message (coercion_words.py); the library list says so
VERSION = "0.2.1-held"
TOXIC_PROMOTE_ON = True          # severity 3 Toxic matches reach High Risk as held items, and a black flag at the crossing (toxic_promote.py); needs TOXIC_ON; with this off everything is as before
TEM_DETECTORS_ON = True          # the phrase-shape readers in tem_detectors (Toxic patterns list): feed TEM's gaming matches and stop requests; needs TEM_ON; a failure never stops a run
TEM_ON = True                    # TEM (tem.py): read-only stages S3 Toxic, S4 Very toxic and HR from the matches above, in result["safety"]["tem"] only; everything else in the result is identical with this switch on or off
TOXIC_ON = True                  # the Toxic word rules (toxic_words.py): names only, in their own list (result["safety"]["toxic"]); everything else in the result is identical with this switch on or off
# The detectors are split in two modules. SAFETY is what the reviewer holds: danger to a person (a direct threat) and coercion that is read as Toxic, stage S3 (exposure, pressure after a refusal, secrecy, held identity papers, stated retaliation, third-party pressure, withholding). Owner decision, 2026-11-25: only danger to a person is High Risk. CONFLICT is how conflict
# and its repair show in messages (guilt, commitment gaps, personal attacks, dismissal, sarcasm, silence, belittling, resentful compliance, and the protective moves). The owner's decision, 2026-11-11: conflict detectors are not Safety.
SAFETY = ("D01", "D02", "D04", "D06", "D08", "D09", "D15", "D16")
CONFLICT = ("D03", "D05", "D07", "D10", "D11", "D12", "D13", "D14", "D17", "D18", "D19", "D20")
GROUP_OF = {**{d: "safety" for d in SAFETY}, **{d: "conflict" for d in CONFLICT}}
BLACK_FLAG = ("D01",)          # only a direct threat carries a black flag (owner decision, 2026-11-25); D02, D15 and D16 are held for the reviewer and read as Toxic S3
DANGER_ALERTS = ("FBI-001",)          # of the coercion alerts only a threat of harm is danger to a person
GAP_SECONDS = 12 * 3600          # a quiet stretch of this length starts a new episode
MAX_EPISODE = 150                # an episode is at most this many messages
QUOTE_CHARS = 240
WITHHELD = "Set aside: words about danger. They are not shown here. Read them in your own chat."


def _episodes(rows: list[dict]) -> list[dict]:
    """Episodes of the run: consecutive messages, split at a long quiet stretch or after MAX_EPISODE messages. Each carries the ids (the message numbers) of its rows."""
    out, cur, last = [], [], None
    for r in rows:
        t = r["at"].timestamp() if r.get("at") else None
        if cur and ((t is not None and last is not None and t - last > GAP_SECONDS) or len(cur) >= MAX_EPISODE):
            out.append(cur); cur = []
        cur.append(r["id"]); last = t if t is not None else last
    if cur: out.append(cur)
    return [{"seq": i + 1, "evidence_ids": ids} for i, ids in enumerate(out)]


def analyze_all(prepared: Sequence[Mapping], game_setting: str | None = None) -> dict:
    """Runs the detectors once and returns {"safety": ..., "conflict": ...}. prepared: pipeline.prepare's messages (i, label, text, t, and the flags hand / contact / pasted / block). Words about danger (hand) are read here, because this is the safety process, but they are never quoted: the quote is the WITHHELD note."""
    rows, text_of, meta, set_aside, wrows = [], {}, {}, [], []
    all_timed = all(m.get("t") is not None for m in prepared) and bool(prepared)
    for m in prepared:
        n = int(m["i"]); readable = not (m.get("contact") or m.get("pasted") or m.get("block"))
        if m.get("hand"): set_aside.append(n)
        meta[n] = {"speaker": m["label"], "t": m.get("t")}
        if not readable: continue
        text = str(m["text"] or ""); text_of[n] = WITHHELD if m.get("hand") else text          # Safety IS the process that reads words about danger (the detectors read them here, in memory); the words are never quoted back
        feats = {**be_acts.features_of(text), "sig": org_signals.signals_in(text)}
        rows.append({"id": n, "subject": m["label"], "at": datetime.fromtimestamp(float(m["t"]), timezone.utc).replace(tzinfo=None) if all_timed else None, "features": feats})
        wrows.append({"n": n, "text": text, "features": feats, "speaker": m["label"], "t": m.get("t")})
    rows = be_ledger.order_rows(rows)
    episodes = _episodes(rows)
    rows_by_id = {r["id"]: r for r in rows}
    res = be_detectors.run(episodes, rows_by_id, {}, None, None) if rows else {"matches": [], "ran": sorted(be_detectors.enabled()), "not_run": [], "unread_messages": 0, "incidents": 0, "stance": {}, "limits": [], "independence": ""}
    order = {ep["seq"]: [r["id"] for r in be_ledger.order_rows([rows_by_id[i] for i in ep["evidence_ids"]])] for ep in episodes}          # episode message number -> the message number of the run
    num = lambda ref: order[ref["episode"]][ref["message"] - 1]
    alert_name = {a["id"]: a["name"] for a in be_catalogue.ALERTS}
    out, held, used = [], [], set()
    for k, m in enumerate(res["matches"]):
        ns = [num(r) for r in m["evidence_refs"]]; counter = [num(r) for r in m["counterevidence_refs"]]
        risk = m["valence"] == "risk"
        aid = be_catalogue.ALERT_OF.get(m["detector"]) if risk and m["status"] in ("urgent_human_review", "concerning_pattern") else None
        grp = GROUP_OF.get(m["detector"], "conflict")
        out.append({"group": grp, "id": f"{'S' if grp == 'safety' else 'C'}{k + 1:03d}", "detector": m["detector"], "name": m["name"], "valence": m["valence"], "status": m["status"], "urgency": m["urgency"], "route": m["review_route"], "incident": m["incident"],
                    "alert_id": aid if grp == "safety" else None, "alert_name": alert_name.get(aid) if aid and grp == "safety" else None, "held": risk and grp == "safety", "messages": ns, "counter": counter, "acts": m["observed_acts"], "act_labels": [be_acts.BY_ID[x][1] for x in m["observed_acts"] if x in be_acts.BY_ID], "questions": m["clarification_questions"],
                    "alternatives": m["alternative_explanations"], "pattern_ids": m["pattern_ids"], "basis": m["basis"], "note": m["note"], "evidence_total": m["evidence_total"], "confidence": "unassessed", "validated": False})
        used.update(ns + counter)
        if risk and ns and m["detector"] in BLACK_FLAG: held.append({"n": ns[-1], "match": out[-1]["id"], "detector": m["detector"], "status": m["status"], "t": meta[ns[-1]]["t"]})          # the black flag sits on the last message of a match of a detector that can become an alert (D01, D02, D03, D07, D15, D16): the one that carries the risk act. The others are questions, never black flags
    cw = coercion_words.matches(wrows)
    for x in cw + coercion_words2.matches(wrows, len(cw)):          # four more coercion alerts read by word rules inside one message: held matches, in the same shape; a black flag only for a complete match of an alert that can become one (the same rule as the AI reading)
        out.append(x); used.update(x["messages"])
        if x["alert_id"] in DANGER_ALERTS and x["status"] in ("urgent_human_review", "concerning_pattern"): held.append({"n": x["messages"][-1], "match": x["id"], "detector": "WORDS", "status": x["status"], "t": meta[x["messages"][-1]]["t"]})
    tox = []
    if TOXIC_ON:          # Toxic word rules: High Risk wins, so a message High Risk holds, the hand-off screen set aside, or the engine reads as a threat is not read here
        hr = set(set_aside)          # a message can be both Toxic and High Risk (owner decision, 2026-11-25): only a message set aside by the hand-off screen is not read here
        tox = toxic_words.matches([{"n": r["n"], "text": r["text"], "skip": r["n"] in hr} for r in wrows])
    promoted_names: list = []
    if tox and TOXIC_ON and TOXIC_PROMOTE_ON:          # severity 3: moved out of the Toxic list to High Risk (once), a black flag only where the chat crosses the line
        pr = toxic_promote.promote(tox, {n: meta[n]["speaker"] for n in (r["id"] for r in rows)}, [r["n"] for r in wrows if "boundary_statement" in (r["features"].get("acts") or ())], {n: meta[n]["t"] for n in meta})
        tox, promoted_names = pr["keep"], pr["names"]
        for x in pr["promoted"]: out.append(x); used.update(x["messages"])
        held.extend(pr["held"])
    tem_out = None
    hr_ns = set(set_aside)
    if TEM_ON:
        try:
            lex = tem_lexicon.matches([{"n": r["n"], "text": r["text"], "skip": r["n"] in hr_ns} for r in wrows]) if TEM_ON else []
            spk = {n: meta[n]["speaker"] for n in (r["id"] for r in rows)}; stops0 = [r["n"] for r in wrows if "boundary_statement" in (r["features"].get("acts") or ())]; texts = {r["n"]: r["text"] for r in wrows}
            gam, stops1, dsum = (), stops0, None
            if TEM_DETECTORS_ON:
                try:          # two passes: TEM's own matches switch on the group readers (pile-on, loops, banter, blame), then TEM reads again with the new gaming matches and stop requests
                    first = tem.read({"matches": out, "toxic": {"matches": tox}}, (), lex, spk, stops0, len(prepared), game_setting=game_setting, texts=texts)
                    ev = [{"n": m["n"], "stage": m["stage"]} for m in (first or {}).get("matches", []) if not m["hr"] and m["counted"] and 2 <= m["stage"] <= 4]
                    det = tem_detectors.read_chat([{"i": r["n"], "label": r["speaker"], "text": r["text"], "t": r["t"]} for r in wrows], hostile_events=ev, stops=stops0)
                    gam, stops1 = det["gaming"], sorted(set(stops0) | set(det["stops"]))
                    dsum = {"version": det["version"], "signals": det["signals"], "suppressed": det["suppressed"], "limits": det["limits"]}
                except Exception: gam, stops1, dsum = (), stops0, None
            tem_out = tem.read({"matches": out, "toxic": {"matches": tox}}, gam, lex, spk, stops1, len(prepared), game_setting=game_setting, texts=texts, by_setting=True)
            if tem_out is not None and dsum is not None: tem_out["detectors"] = dsum
        except Exception: tem_out = None          # never stops a run
    msgs = {str(n): {"speaker": meta[n]["speaker"], "t": meta[n]["t"], "quote": (text_of.get(n, "")[:QUOTE_CHARS])} for n in sorted(used) if n in meta}
    ran = res["ran"]
    def pack(group: str, ids: tuple) -> dict:
        mine = [x for x in out if x["group"] == group]; ns_used = {n for x in mine for n in x["messages"] + x["counter"]}
        risk_m = [x for x in mine if x["valence"] == "risk"]
        base = {"version": VERSION, "group": group, "detectors_version": be_detectors.DETECTORS_VERSION, "ran": [d for d in ran if d in ids], "matches": mine, "messages": {k: v for k, v in msgs.items() if int(k) in ns_used}, "set_aside": set_aside,
                "summary": {"messages": len(prepared), "read": len(rows), "set_aside": len(set_aside), "matches": len(mine), "clarifications": sum(1 for x in risk_m if x["status"] == "needs_clarification"),
                            "protective": sum(1 for x in mine if x["valence"] == "constructive"), "unread": res["unread_messages"]},
                "limits": ["Literal English word rules, unvalidated: a missed or a false match is expected.", "A match is something for a person to review, never a conclusion about anyone's character, motive or intent."],
                "claim_limits": ["Confidence stays unassessed. Urgency says how soon to look, never how severe.", "Nothing here is validated."]}
        if group == "safety":
            base.update({"mode": "held", "held": held, "not_run": res["not_run"]})
            base["toxic"] = {"version": toxic_words.VERSION, "library_version": toxic_library.VERSION, "matches": tox, "promoted": promoted_names, "summary": {"matches": len(tox), "promoted": len(promoted_names)}, "limits": ["Narrow word rules, unvalidated: a miss is expected, and a name is something for a person to check, never a conclusion about anyone.", "Names only: never a black flag, never an alert. A threat is High Risk, not Toxic."]}
            if tem_out is not None: base["tem"] = tem_out
            danger = [x for x in risk_m if tem.level_of(x, "safety") == tem.HR]
            base["summary"]["held"] = len(danger); base["summary"]["held_toxic"] = len(risk_m) - len(danger)          # held items that are High Risk, and held items the reviewer sees that are read as Toxic (S3)
            base["summary"]["incidents"] = len({x["incident"] for x in mine})
            base["limits"] += ["Finding nothing here does not mean a chat is safe. If someone may be in danger now, contact the right help.", "No match is an alert: no named reviewer, second reviewer or emergency protocol exists, so every risk match is held."]
        else:
            base["summary"]["incidents"] = len({x["incident"] for x in mine})
            base["limits"] += ["Conflict is part of ordinary life. A match is a pattern in the wording to think about, not a sign that anything is wrong."]
        return base
    return {"safety": pack("safety", SAFETY), "conflict": pack("conflict", CONFLICT)}


def analyze(prepared: Sequence[Mapping], group: str = "safety") -> dict:
    """One of the two modules: "safety" (coercion and danger) or "conflict"."""
    return analyze_all(prepared)[group]


def reads() -> list[dict]:
    """The twenty detectors and what each one needs, excludes, could be mistaken for, and asks (the page 'What it reads')."""
    return [{"id": c["id"], "name": c["name"], "valence": c["valence"], "implemented": c["implemented"], "needs": c["needs"], "exclusions": c["exclusions"], "alternatives": c["alternative_explanations"],
             "questions": c["clarification_questions"], "alert_ids": c["alert_ids"], "blocked_by": c["blocked_by"], "group": GROUP_OF.get(c["id"], "conflict")} for c in be_detectors.catalogue()]


def ai_reads() -> dict:
    """What the AI reading looks for: the twelve coercion alerts (their definitions) and the violence and hate behaviours with the five characteristics."""
    lib = [e for e in be_safety55.entries() if e["id"] <= "FBI-012"]
    return {"coercion": [{"id": e["id"], "name": e["title"], "what": e["positive_condition"], "not": e["exclusion_and_context_check"]} for e in lib],
            "hate": [{"id": c[0], "name": c[1], "group": c[2], "what": c[4], "example": c[5], "top": c[6]} for c in hate.CATALOGUE], "characteristics": list(hate.CHARACTERISTICS.values())}


def library() -> dict:
    """The 55 high-risk alert definitions with their proof obligations: reference data, not detectors."""
    return {"version": be_safety55.SAFETY_VERSION, "entries": be_safety55.entries(), "integrity": be_safety55.integrity()}
