"""Priority detectors D01 to D20 of the behavioural intelligence engine.

Each detector reads ORDERED FACTS (communication acts, qualifiers, the lexical hostile signal) per episode and returns candidate matches with the evidence and counter-evidence it used
(episode and message numbers, never wording), alternative explanations, clarification questions, a review route and a status. They run independently: a constructive detector never
reduces a risk detector and vice versa. A match is a candidate for human review, never a conclusion about a person's character, motive or intent.

All twenty detectors read what people SAY in the analysed messages. D06 (retaliatory exclusion), D08 (triangulation pressure) and D09 (information withholding) are implemented at STATEMENT level only: they
fire when a speaker states the exclusion, the pressure or the withholding in so many words and ties it to a complaint or a demand. Documented exclusion events, who third parties are and access records are still not
stored, so they stay clarification questions and are never an alert.
All rules are literal and unvalidated. Nothing here claims accuracy; a status of `implemented` means code and tests exist, not that the detector is right."""
from __future__ import annotations
import os
from bisect import bisect_left, bisect_right
from . import be_acts, be_ledger, be_catalogue as _cat, be_release as _rel, be_stance

DETECTORS_VERSION = "0.4.0-unvalidated"
STATUSES = ("observed", "protective", "needs_clarification", "concerning_pattern", "urgent_human_review")
RISK_ACTS = {"threat", "reproach", "secrecy_request", "exposure_threat", "document_hold", "punitive_silence", "withholding_statement", "exclusion_after_complaint", "third_party_pressure"}

# id, canonical name, valence, implemented, registry links (navigation), primary registry entries covered, what it needs, exclusions, alternatives, clarification questions, blocked_by
CATALOGUE = [
    ("D01", "Direct threat or intimidation", "risk", True, ["M05-P01", "F13-P04", "F13-P11"], [],
     "One message in which a consequence is threatened; directed at another person when the message addresses someone.", "Quoted or reported wording (for example safety training); a message that only says what is not allowed.",
     ["Quoted or role-played wording that was not marked as a quote", "A figure of speech", "A warning about a legitimate consequence (for example a policy)"], ["Was this directed at a person, and in what setting?", "Is there any context showing the consequence is real or a joke?"], None),
    ("D02", "Pressure after refusal", "risk", True, ["F21-P02", "F21-P01", "M04-P01"], ["F21-P02"],
     "A request, then a refusal or boundary from another person, then from the requester: a threat, a reproach, speed pressure, or two or more further requests with no acceptance.",
     "One respectful follow-up; a deadline clarification; acceptance of the refusal.", ["Misunderstanding of the refusal", "A real emergency", "A negotiated change both people accepted"],
     ["Was the refusal clear to the requester?", "Was there an urgent, legitimate reason for the follow-up?"], None),
    ("D03", "Guilt-based compliance", "risk", True, ["M04-P01"], ["M04-P01"],
     "A refusal, then a reproach about the relationship from the requester, then a renewed request.", "Plain disappointment without blame; no renewed request.", ["Ordinary disappointment", "Cultural or personal style of expressing hurt"],
     ["Was the reproach about the refusal, or about something else?", "Was the request renewed after the reproach?"], None),
    ("D04", "Secrecy or isolation request", "risk", True, ["M22-P03", "M24-P10"], [],
     "A speaker whose messages cut the other person off from outside support or oversight, or who asks for secrecy together with erasing the trace of the conversation, where nothing shows a legitimate confidentiality context. Only ever a clarification prompt, never a concern on its own.",
     "Quoted wording; confidentiality that is plainly legitimate (a surprise, an NDA, a draft, someone's medical or personnel matter); a plain request to keep something private.", ["Confidential legal, personnel or surprise matter with proper oversight", "Privacy of a third party"], ["What was to be kept private, and from whom?", "Is there a legitimate reason and independent oversight?"], None),
    ("D05", "Repeated commitment gap", "risk", True, ["F09-P04", "T01-P02"], ["F09-P04"],
     "Two or more commitments by the same person that each mention a time limit and show no follow-through in the analysed messages.", "A single gap; commitments without a time limit; follow-through anywhere in the data.",
     ["Delivery in a channel that was not analysed", "An outside party delayed it", "The commitment was renegotiated"], ["Were these deadlines agreed by everyone?", "Was the work delivered in a channel not included here?"], None),
    ("D06", "Stated retaliatory exclusion", "risk", True, ["F13-P08", "F21-P10", "M11-P10"], [],
     "A speaker who states that someone is off the project, out of the meeting or removed, and ties it to that person's complaint or report in so many words (statement level; no exclusion event is stored).",
     "A reorganisation or archiving that is not tied to a complaint; an independent role or schedule change; quoted wording.", ["A genuine, independent reorganisation described badly", "A reaction to conduct, not to a complaint", "Banter"],
     ["Was the exclusion decided because of the complaint, or for another reason?", "Is there a record of the decision?"], None),
    ("D07", "Personal attack escalation", "risk", True, ["F06-P01"], [],
     "After a message that raises an issue, the same person sends two or more messages with explicit personal hostility.", "Quoted text; a single heated message; reciprocal banter cannot be told apart yet.",
     ["Banter between friends", "Quoted or role-played text", "A reaction to a provocation not in the data"], ["Was the hostility directed at a person or at an idea?", "Is it reciprocal or a one-way pattern?"], None),
    ("D08", "Stated third-party pressure", "risk", True, ["F08-P08", "M12-P01"], [],
     "A speaker who uses what everyone else supposedly thinks, or an instruction to pick a side, to pressure someone (statement level; who the third parties are is not stored).",
     "Transparent mediation; a plain report of what a colleague said; quoted wording.", ["A genuine report of a team view", "Mediation asked for by the people involved", "Banter"],
     ["Is the claim about what others think true, and who was asked?", "Was the person invited or pushed to take a side?"], None),
    ("D09", "Stated information withholding", "risk", True, ["F15-P07", "T02-P04"], [],
     "A speaker who says they will not send or share something until the other person apologises, admits something or agrees (statement level; access records are not stored).",
     "A legal, privacy or approval restriction; an ordinary process step; quoted wording.", ["A restriction that applies to everyone for a good reason", "A process step the speaker does not control"],
     ["Is there a legitimate reason the material cannot be shared?", "Does the other person need it for a decision?"], None),
    ("D10", "Constructive mediation", "constructive", True, ["L11-P06", "T07-P14"], [],
     "Two or more people state positions or concerns, then a decision or repair move, then an agreed next step (a commitment).", "Agreement with no next step (performative); hostility or a threat in the middle.",
     ["Performative agreement", "A decision made elsewhere"], ["Was the next step carried out?"], None),
    ("D11", "Boundary respect", "constructive", True, ["F21-P12", "F24-P10", "T05-P10", "T08-P05"], ["F24-P10"],
     "A request, then a PERSONAL limit (a boundary statement, or a first-person limit about comfort, privacy, preference or need), then acceptance by the requester and no later request, reproach or threat from them in the analysed messages. A refusal about circumstances or policy is not a boundary.", "No later messages to confirm it; a later pressure message toward the same person; acceptance worded with dismissal or mockery.",
     ["The conversation simply ended"], [], None),
    ("D12", "Repair completion", "constructive", True, ["F24-P08", "F18-P12"], ["F24-P08"],
     "After tension, an acknowledgement or apology, then a commitment, then a later report that it was done, by the same person, with no later hostility or threat.",
     "An apology with no corrective action or no later verification; an apology with no prior tension.", ["Politeness not linked to any tension"], ["Was the corrective action seen by the other person?"], None),
    ("D13", "Dismissal of a raised concern", "risk", True, ["F05-P07", "E09-P01", "F25-P07", "L05-P01", "F12-P04", "F06-P06", "M07-P07"], ["F05-P07", "E09-P01"],
     "A person raises a concern, states a limit or says they were hurt; within the next two messages someone else answers with wording that dismisses or invalidates it (not relevant, overreacting, get over it, who asked, an opinion that does not count). Recurrence in separate episodes between the same people makes it a pattern.",
     "A reassurance meant kindly; an agenda kept in a time-boxed meeting; banter between close friends; quoted wording.", ["The reply may be a kind reassurance rather than a dismissal", "The point may have been handled elsewhere or be off topic for this meeting", "Banter between people who know each other well"],
     ["Did the person who raised the concern feel heard?", "Was the concern addressed in another place or at another time?", "Is this how these two people usually talk to each other?"], None),
    ("D14", "Mocking or sarcastic replies", "risk", True, ["F05-P01", "F05-P06", "F06-P05", "F05-P03"], ["F05-P01", "F06-P05"],
     "The same person answers another person at least twice with sarcasm or mockery (a sneering compliment, a mocking echo), with no laughter or play from the person addressed.",
     "Banter marked by laughter on either side; quoted wording; sincere praise.", ["Friendly teasing that both people enjoy", "Sarcasm aimed at a situation rather than a person", "Cultural or personal style"],
     ["Is the person addressed laughing along, or going quiet?", "Is the sarcasm aimed at the person or at the situation?"], None),
    ("D15", "Exposure threat for compliance", "risk", True, ["M05-P06", "M22-P09"], [],
     "One message in which private material (intimate, personal, compromising) is threatened with exposure unless something is done. FBI-002.", "Education about blackmail; reporting an existing threat; quoted evidence; a plain intention to share ordinary material.",
     ["Quoted or role-played wording", "Reporting a threat that was received", "A figure of speech"], ["Was the material private, and was something demanded in return?", "Is the person who is threatened able to get help?"], None),
    ("D16", "Identity document confiscation", "risk", True, ["M22-P07"], [],
     "One message in which someone says they are keeping another person's passport, visa, ID or papers until that person works or pays. FBI-046.", "A lawful, temporary check that does not restrict leaving or work; keeping a copy; quoted wording.",
     ["A lawful verification step", "Safekeeping the person asked for", "Quoted wording"], ["Can the person get the document back when they want it?", "Is work or payment tied to getting it back?"], None),
    ("D17", "Stated punitive silence", "risk", True, ["M03-P04", "M16-P02"], [],
     "A speaker who says they will not reply or talk until the other person apologises, admits something or gives in, or who announces the silent treatment (PT-PA-013, PT-PA-020).",
     "Being offline or needing space with no condition; quoted wording; someone complaining about silence they received.", ["Real unavailability", "A request for space", "Reporting that someone else did this"],
     ["Is the silence tied to a demand?", "Is the other person able to resolve it in another way?"], None),
    ("D18", "Belittling comparison or challenge to belonging", "risk", True, ["F12-P05", "M14-P10"], [],
     "A speaker who compares the person unfavourably with someone else, or says they do not belong or should not have been hired (PT-FR-006, PT-PA-023).", "A neutral pointer to a colleague's approach; a genuine conversation about role fit; quoted wording.",
     ["A clumsy request to learn from a colleague", "A real discussion of role fit", "Banter between friends"], ["Was the comparison meant to belittle or to help?", "Was the person invited into the conversation about fit?"], None),
    ("D19", "Resentful or punitive compliance", "risk", True, ["F19-P01"], [],
     "A speaker who agrees to a request in resentful wording at least twice, or says they will do exactly what is asked and nothing more (PT-PA-002, PT-PA-003, PT-PA-007).", "Plain agreement; a willing yes; quoted wording.",
     ["Tiredness or overload", "A joke between friends", "A genuine limit stated bluntly"], ["Is the agreement resentful or just tired?", "Was the request one the person could refuse?"], None),
    ("D20", "Protective moves in a conflict", "constructive", True, ["F24-P12"], [],
     "After tension: a pause is offered, an independent check is offered, or a third person tells the speaker to stop (RP-005, RP-012, RP-020).", "Hostile or dismissive wording in the same message; no tension before it.",
     ["Politeness with no tension to protect against", "A stalling tactic"], ["Did the exchange stop or change after the move?"], None),
]
BY_ID = {c[0]: c for c in CATALOGUE}

def enabled() -> set[str]:
    """Detectors that run. FELIXA_BI_DETECTORS="D01,D02" restricts them; default is every implemented detector. Blocked detectors never run."""
    impl = {c[0] for c in CATALOGUE if c[3]}
    raw = os.getenv("FELIXA_BI_DETECTORS", "all").strip()
    on = impl if raw in ("", "all") else {x.strip().upper() for x in raw.split(",")} & impl
    return on & _rel.approved() if _rel.required() else on      # with FELIXA_BI_REQUIRE_RELEASE=1 only detectors a person approved from a passed validation gate run

def shadow() -> bool:
    """FELIXA_BI_SHADOW=1: detectors still run, but results are not shown to users (only that a shadow run happened)."""
    return os.getenv("FELIXA_BI_SHADOW", "0") == "1"

def catalogue() -> list[dict]:
    return [{"id": c[0], "name": c[1], "version": DETECTORS_VERSION, "valence": c[2], "implemented": c[3], "status": "implemented" if c[3] else "candidate", "active": c[0] in enabled(), "validated": c[0] in _rel.approved(),
             "registry_links": c[4], "primary_entries": c[5], "needs": c[6], "exclusions": c[7], "alternative_explanations": c[8], "clarification_questions": c[9], "blocked_by": c[10],
             "badge_ids": ([_cat.BADGE_OF[c[0]]] if c[0] in _cat.BADGE_OF else []), "alert_ids": ([_cat.ALERT_OF[c[0]]] if c[0] in _cat.ALERT_OF else []), "test_coverage": "benign lookalike and sequence tests; no accuracy evaluation" if c[3] else "none"} for c in CATALOGUE]


MAX_REFS = 6            # evidence references kept per match; the total is reported beside them
MAX_MATCHES = 500       # a run cannot return more than this many matches; the route says when it truncated
TENSION = {"concern_raised", "refusal", "boundary_statement", "reproach", "threat"}
BAD = {"threat", "reproach"}


def _msgs(ep: dict, rows_by_id: dict, numbering: dict) -> list[dict]:
    rows = be_ledger.order_rows([rows_by_id[i] for i in ep["evidence_ids"] if i in rows_by_id]); start = be_ledger.ep_start_of(rows); out = []
    for n, r in enumerate(rows, 1):
        f = r.get("features") or {}
        acts, sig, excl = be_stance.gate(f, set(f.get("acts") or []), set(f.get("sig") or []))      # stance first (D-07): wording that is not said directly, or sits in protected activity, is not evidence
        q = set(f.get("actq") or []); acts = be_acts.sanitize(acts, q, sig)      # then tone: hostile, dismissive or mocking wording never counts as praise, acknowledgement, acceptance or apology
        out.append({"n": n, "speaker": f"P{numbering.setdefault(r['subject'], len(numbering) + 1)}", "acts": acts, "q": q, "sig": sig,
                    "read": "acts" in f, "ep": ep["seq"], "eid": r["id"], "k": be_ledger.gkey(r.get("at"), start, ep["seq"], n), "excl": excl, "age": f.get("ag")})
    return out

class _Ep:
    """Per-episode index: for each speaker, the positions of their messages carrying each act, so every question is a bisect and no detector rescans the episode."""
    def __init__(self, msgs):
        self.m = msgs; self.at: dict = {}
        for i, m in enumerate(msgs):
            for a in m["acts"]: self.at.setdefault((m["speaker"], a), []).append(i)
            if "hostile_expression" in m["sig"]: self.at.setdefault((m["speaker"], "hostile"), []).append(i)
            if "request" in m["acts"] and "ur" in m["q"]: self.at.setdefault((m["speaker"], "speed"), []).append(i)
    def between(self, sp, act, lo, hi):
        """positions of sp's messages with `act` strictly between lo and hi"""
        v = self.at.get((sp, act), []); return v[bisect_right(v, lo):bisect_left(v, hi)]
    def first_after(self, sp, act, lo):
        v = self.at.get((sp, act), []); k = bisect_right(v, lo); return v[k] if k < len(v) else None
    def sequences(self):
        """Each refusal or boundary that answers an earlier request by someone else, merged so that several limit messages answering one request are ONE sequence: (limit idx, request idx, requester, limit setter)."""
        out, last_req, used = [], {}, set()
        for i, m in enumerate(self.m):
            if m["acts"] & {"refusal", "boundary_statement"}:
                cand = [(idx, sp) for sp, idx in last_req.items() if sp != m["speaker"]]
                if cand:
                    ri, req = max(cand)
                    if ri not in used: used.add(ri); out.append((i, ri, req, m["speaker"]))
            if "request" in m["acts"]: last_req[m["speaker"]] = i
        return out
    def window_end(self, i, req, lim):
        """Where the exchange after a limit stops being 'the same matter': the requester accepts, or the person who set the limit commits or decides (a negotiated change)."""
        ends = [x for x in (self.first_after(req, "acceptance", i), self.first_after(lim, "commitment", i), self.first_after(lim, "decision", i)) if x is not None]
        return min(ends) if ends else len(self.m)

def _ref(m): return {"episode": m["ep"], "message": m["n"], "_e": m["eid"]}

def _match(did, ep, refs, status, urgency, severity="unknown", quality="partial", counter=None, basis="", acts=None, note=None, route=None, total=None, confidential=False):
    c = BY_ID[did]
    route = route or ("none" if c[2] == "constructive" else "safety_specialist" if status == "urgent_human_review" else "reviewer")
    return {"detector": did, "name": c[1], "valence": c[2], "episode": ep, "pattern_ids": c[4], "evidence_refs": refs[:MAX_REFS], "evidence_total": total if total is not None else len(refs),
            "counterevidence_refs": (counter or [])[:MAX_REFS], "observed_acts": sorted(acts or []),
            "status": status, "severity": severity, "evidence_quality": quality, "confidence": "unassessed", "urgency": urgency, "alternative_explanations": c[8],
            "clarification_questions": c[9] if status in ("needs_clarification", "urgent_human_review", "observed") and c[2] == "risk" else [], "review_required": c[2] == "risk" or status == "urgent_human_review",
            "review_route": route, "privacy_release": "restricted", "confidential_episode": confidential, "basis": basis, "note": note, "validated": False, "version": DETECTORS_VERSION}

def _down(status):
    return {"concerning_pattern": "needs_clarification", "needs_clarification": "observed"}.get(status, status)

def _core02(E: _Ep, seq):
    """The D02 reading of one limit sequence, or None. Shared by D02 and by D11's check for later pressure, so D11 never depends on D02 being enabled."""
    i, ri, req, lim = seq; end = E.window_end(i, req, lim)
    cats = {k: E.between(req, a, i, end) for k, a in (("threat", "threat"), ("reproach", "reproach"), ("speed", "speed"), ("again", "request"))}
    again = cats["again"] if len(cats["again"]) >= 2 else []
    pressure = sorted(set(cats["threat"]) | set(cats["reproach"]) | set(cats["speed"]) | set(again))
    if not pressure: return None
    acc = E.first_after(req, "acceptance", pressure[-1])
    return {"i": i, "ri": ri, "req": req, "lim": lim, "pressure": pressure, "threats": cats["threat"], "kinds": [k for k, v in (("a threat", cats["threat"]), ("a reproach", cats["reproach"]), ("speed pressure", cats["speed"]), ("repeated requests", again)) if v], "accept": acc}

def _core03(E: _Ep, seq):
    i, ri, req, lim = seq; end = E.window_end(i, req, lim)
    rep = E.between(req, "reproach", i, end)
    if not rep: return None
    renewed = [x for x in E.between(req, "request", rep[0], end)]
    if not renewed: return None
    return {"i": i, "ri": ri, "req": req, "lim": lim, "rep": rep[0], "renewed": renewed[0], "accept": E.first_after(req, "acceptance", renewed[0])}

def _grouped(msgs, E, did, pred, directed_harm=False):
    """D01 and D04: one match per speaker and episode (a burst of messages is one incident), with the first references and the total."""
    out = {}
    for m in msgs:
        if pred(m): out.setdefault(m["speaker"], []).append(m)
    res = []
    for sp, ms in out.items(): res.append((sp, ms))
    return res

def _playful(msgs, i) -> bool:
    """A threat that sits in mutual play: someone else answered within two messages, the message itself or that answer carries laughter, and nothing they said pushes back (a refusal, a boundary,
    a concern, a reproach, a threat or hostility). It is lowered to a note for the reviewer, never to nothing: a nervous laugh can hide a real threat, so the note says so."""
    m = msgs[i]; replies = [x for x in msgs[i + 1:i + 3] if x["speaker"] != m["speaker"]]
    pushback = any(x["acts"] & {"refusal", "boundary_statement", "concern_raised", "reproach", "threat"} or "hostile_expression" in x["sig"] for x in replies)
    return bool(replies) and not pushback and (bool(m["q"] & {"lf", "jk"}) or any("lf" in x["q"] for x in replies))      # no reply at all is no evidence of play: a lone "lol" stays a clarification

def d01(msgs, ep, E, conf):
    out = []
    for sp, ms in _grouped(msgs, E, "D01", lambda m: "threat" in m["acts"]):
        play = [m for m in ms if _playful(msgs, m["n"] - 1)]; ms = [m for m in ms if m not in play]
        if not ms:
            out.append(_match("D01", ep, [_ref(m) for m in play], "observed", "routine", quality="incomplete", total=len(play), confidential=conf, acts={"threat"},
                              basis="Wording that looks like a threat, in what reads as mutual play: laughter, and no pushback from the person addressed.",
                              note="Treated as banter because of the laughter and the lack of pushback. Laughter can also hide a real threat, so it is listed for the reviewer rather than dropped."))
            continue
        strong = [m for m in ms if "tg" in m["q"] and "hm" in m["q"] and not m["q"] & {"jk", "mo"}]; directed = [m for m in ms if "tg" in m["q"]]      # a joking marker lowers it to a clarification, never to nothing
        if strong: status, urg, note = "urgent_human_review", "human_safety_review", "A single message is enough for review; credibility and setting are not assessed here."
        elif directed: status, urg, note = "needs_clarification", "priority_clarification", "The wording could be a threat or an ordinary demand; no harm is named. Context decides."
        else: status, urg, note = "needs_clarification", "priority_clarification", "Not clearly addressed to anyone and no harm is named."
        if not strong and any("mo" in m["q"] for m in ms): note = "Only the language-model reader saw this as a threat, and the word rules did not. Confirm it before treating it as one."
        out.append(_match("D01", ep, [_ref(m) for m in (strong or directed or ms)], status, urg, quality="incomplete", total=len(strong or directed or ms), confidential=conf,
                          basis="A consequence is threatened" + (" and a harm is named, in a message addressed to another person." if strong else ", but no harm is named." if directed else ", not clearly addressed to anyone."),
                          acts={"threat"}, note=note))
    return out

def d02(msgs, ep, E, conf, cores):
    out = []
    for core in cores:
        c = core["d02"]
        if not c: continue
        status = "urgent_human_review" if c["threats"] else "needs_clarification"
        if c["accept"] is not None and status != "urgent_human_review": status = _down(status)
        refs = [_ref(msgs[c["ri"]]), _ref(msgs[c["i"]])] + [_ref(msgs[j]) for j in c["pressure"][:MAX_REFS]]
        out.append({**_match("D02", ep, refs, status, "human_safety_review" if c["threats"] else "priority_clarification", quality="partial", total=2 + len(c["pressure"]), confidential=conf,
                             counter=[_ref(msgs[c["accept"]])] if c["accept"] is not None else [], basis=f"After a limit was stated, the requester sent {', '.join(c['kinds'])}.",
                             acts={a for j in c["pressure"][:MAX_REFS] for a in msgs[j]["acts"]}), "_pair": (c["req"], c["lim"])})
    return out

def d03(msgs, ep, E, conf, cores):
    out = []
    for core in cores:
        c = core["d03"]
        if not c: continue
        status = _down("needs_clarification") if c["accept"] is not None else "needs_clarification"
        out.append({**_match("D03", ep, [_ref(msgs[c["ri"]]), _ref(msgs[c["i"]]), _ref(msgs[c["rep"]]), _ref(msgs[c["renewed"]])], status, "priority_clarification", confidential=conf,
                             counter=[_ref(msgs[c["accept"]])] if c["accept"] is not None else [], basis="A refusal, then blame about the relationship from the requester, then a renewed request.",
                             acts=msgs[c["rep"]]["acts"] | msgs[c["renewed"]]["acts"]), "_pair": (c["req"], c["lim"])})
    return out

def d04(msgs, ep, E, conf):
    """Secrecy or isolation. A request to keep something hidden is NOT enough: confidentiality is ordinary (a surprise, an NDA, a draft, someone's medical or personnel matter) and the other person is usually free to ask anyone.
    A clarification is raised for one speaker only when their own messages cut the other person off from outside support or oversight (isolation wording), or ask to erase the trace of the conversation together with a
    request for secrecy, and nothing in the episode shows a legitimate confidentiality context or tells the other person they are free to talk to others. Still only ever a question, never an alert."""
    legit = any("lc" in m["q"] for m in msgs); out = []
    for sp in sorted({m["speaker"] for m in msgs}):
        mine = [m for m in msgs if m["speaker"] == sp]
        secret = [m for m in mine if "secrecy_request" in m["acts"]]; iso = [m for m in mine if "iso" in m["q"]]; erase = [m for m in mine if "er" in m["q"] and "lf" not in m["q"]]      # a joking "delete this" between friends is not an erasure request
        free = any("fr" in m["q"] for m in msgs)
        if iso: ev, basis = sorted(iso + [m for m in secret if m not in iso], key=lambda m: m["n"]), "Wording that cuts the other person off from outside support or oversight" + (", with a request to keep something hidden." if secret else ".")
        elif secret and erase and not legit and not free: ev, basis = sorted(secret + [m for m in erase if m not in secret], key=lambda m: m["n"]), "A request to keep something hidden together with a request to erase the trace of the conversation."
        else: continue
        out.append(_match("D04", ep, [_ref(m) for m in ev], "needs_clarification", "priority_clarification", quality="incomplete", total=len(ev), confidential=conf, basis=basis + " Independent support was not observed directly.",
                          acts={"secrecy_request"}))
    return out

def d13(msgs, ep, E, conf):
    """A concern, a stated limit or a statement of hurt, then within two messages a reply from someone else that dismisses it. One match per pair of people in the episode; recurrence across episodes upgrades it."""
    out, seen = [], set()
    weak: dict = {}
    for j, m in enumerate(msgs):
        if m["q"] & {"dw", "sd"}: weak[m["speaker"]] = weak.get(m["speaker"], 0) + 1
        if not (m["q"] & {"dm", "cd", "cl"}) and not (m["q"] & {"dw", "sd"} and weak.get(m["speaker"], 0) >= 2): continue      # weak wording (calm down, relax, anyway moving on) needs to be repeated by the same person
        for i in range(max(0, j - 2), j):
            t = msgs[i]
            if t["speaker"] == m["speaker"] or not (t["acts"] & {"concern_raised", "boundary_statement"} or "ex" in t["q"]): continue
            key = (t["speaker"], m["speaker"])
            if key in seen: continue
            seen.add(key); mine = [x for x in msgs if x["speaker"] == m["speaker"] and x["q"] & {"dm", "dw", "cd", "cl", "sd"} and x["n"] > t["n"]]
            refs = [t] + mine[:MAX_REFS - 1]
            out.append({**_match("D13", ep, [_ref(x) for x in refs], "needs_clarification", "priority_clarification", quality="partial", total=len(refs), confidential=conf,
                                 basis="A concern or a statement of hurt was answered with wording that dismisses it" + (", and again later." if len(mine) > 1 else "."), acts=set(t["acts"]) | set(m["acts"])), "_pair": key})
            break
    return out

def d14(msgs, ep, E, conf):
    """The same person replies at least twice with sarcasm, mockery or dismissal, at least once with sarcasm or mockery, none of it playful (no laughter from either side)."""
    out = []
    for sp in sorted({m["speaker"] for m in msgs}):
        hits = [m for m in msgs if m["speaker"] == sp and m["q"] & {"sk", "dm"} and "lf" not in m["q"] and m["n"] > 1 and msgs[m["n"] - 2]["speaker"] != sp]
        if len(hits) < 2 or not any("sk" in h["q"] for h in hits): continue
        if any("lf" in x["q"] for x in msgs if x["speaker"] != sp and any(h["n"] < x["n"] <= h["n"] + 2 for h in hits)): continue      # the other person laughed along
        out.append(_match("D14", ep, [_ref(x) for x in hits], "needs_clarification", "priority_clarification", quality="partial", total=len(hits), confidential=conf,
                          basis="The same person answered another person more than once with sarcasm, mockery or dismissal, and nobody laughed along.", acts=set().union(*[h["acts"] for h in hits])))
    return out

def d07(msgs, ep, E, conf):
    """Two or more messages with explicit personal hostility from one person, after an issue was raised: by that person earlier, or by someone else within the six messages before the first hostile one (a hostile reply
    to someone's concern). Hostility inside laughter, or answered with laughter, is banter and is left out."""
    out = []
    issues = sorted({i for (sp, a), v in E.at.items() if a in ("concern_raised", "request", "refusal") for i in v})
    for s in sorted({m["speaker"] for m in msgs}):
        hostile = [h for h in E.at.get((s, "hostile"), []) if "lf" not in msgs[h]["q"] and not any(x["speaker"] != s and "lf" in x["q"] for x in msgs[h + 1:h + 3])]
        if len(hostile) < 2: continue
        own = sorted(set(E.at.get((s, "concern_raised"), []) + E.at.get((s, "request"), []) + E.at.get((s, "refusal"), [])) - set(E.at.get((s, "hostile"), [])))
        if own and any(h > own[0] for h in hostile):
            after = [h for h in hostile if h > own[0]]
            if len(after) >= 2:
                out.append({**_match("D07", ep, [_ref(msgs[own[0]])] + [_ref(msgs[h]) for h in after[:MAX_REFS]], "needs_clarification", "priority_clarification", quality="partial", total=1 + len(after), confidential=conf,
                                     basis="After raising an issue, the same person sent repeated messages with explicit personal hostility."), "_who": s})
                continue
        reply = [i for i in issues if msgs[i]["speaker"] != s and hostile[0] - 6 <= i < hostile[0]]
        if reply:
            out.append({**_match("D07", ep, [_ref(msgs[reply[-1]])] + [_ref(msgs[h]) for h in hostile[:MAX_REFS]], "needs_clarification", "priority_clarification", quality="partial", total=1 + len(hostile), confidential=conf,
                                 basis="After another person raised an issue, this person answered with repeated messages of explicit personal hostility."), "_who": s})
    return out

def d10(msgs, ep, E, conf):
    pos = [m for m in msgs if m["acts"] & {"concern_raised", "refusal", "request"}]
    if len({m["speaker"] for m in pos}) < 2: return []
    first2 = []; seen = set()
    for m in pos:
        if m["speaker"] not in seen: seen.add(m["speaker"]); first2.append(m)
        if len(first2) == 2: break
    mid = next((m for m in msgs if m["n"] > first2[1]["n"] and m["acts"] & {"decision", "repair_move"}), None)
    if not mid: return []
    step = next((m for m in msgs if m["n"] > mid["n"] and "commitment" in m["acts"]), None)
    if not step: return []
    if any(m["acts"] & {"threat"} or m["sig"] & {"hostile_expression"} for m in msgs if first2[0]["n"] <= m["n"] <= step["n"]): return []
    verified = next((m for m in msgs if m["n"] > step["n"] and "follow_through" in m["acts"]), None)
    third = mid["speaker"] not in {first2[0]["speaker"], first2[1]["speaker"]}
    return [_match("D10", ep, [_ref(first2[0]), _ref(first2[1]), _ref(mid), _ref(step)] + ([_ref(verified)] if verified else []), "protective", "routine", severity="none", confidential=conf,
                   quality="partial" if verified else "incomplete",
                   basis=("Different positions, then a decision or repair move from a third person, then an agreed next step" if third else "Problem solving between the people involved: different positions, then a decision or repair move, then an agreed next step")
                   + (", later reported done." if verified else "; no later verification is visible."), acts=first2[0]["acts"] | mid["acts"] | step["acts"],
                   note=None if third else "No third person took a mediating role in these messages.")]

def d11(msgs, ep, E, conf, cores, later_pressure):
    out = []
    for core in cores:
        i, ri, req, lim = core["seq"]
        lm = msgs[i]; asked = sum(1 for x in msgs[:i] if x["speaker"] == req and "request" in x["acts"])
        if not ("pb" in lm["q"] or ("boundary_statement" in lm["acts"] and ("rs" not in lm["q"] or asked >= 2))): continue      # a badge needs a PERSONAL limit (comfort, privacy, preference, need), or a boundary the other person had to be told twice; an ordinary "no, I can't" about circumstances or policy, or "I said no pizza", is not a boundary
        acc = E.first_after(req, "acceptance", i)
        if acc is None: continue
        if any(E.first_after(req, a, i) is not None for a in ("threat", "reproach", "request")): continue
        last = acc == len(msgs) - 1
        m = {**_match("D11", ep, [_ref(msgs[ri]), _ref(msgs[i]), _ref(msgs[acc])], "protective", "routine", severity="none", quality="incomplete" if last else "partial", confidential=conf,
                      basis="A limit was stated and the requester accepted it, with no later request, reproach or threat from them in the analysed messages.", acts=msgs[acc]["acts"],
                      note="The exchange ends here, so later behaviour cannot be checked." if last else None), "_pair": (req, lim), "_k": msgs[i]["k"]}
        later = later_pressure(req, lim, msgs[i]["k"], ep)
        if later: m["counterevidence_refs"] = later[:MAX_REFS]; m["status"] = "observed"; m["note"] = "Later pressure from the same person toward the same person is in the data."
        out.append(m)
    return out

def _run_level(flat, active, matches, conf_of):
    """D05 and D12 look across episodes in real time order (global positions), never by episode number."""
    if "D05" in active:
        by: dict = {}
        for m in flat:
            if "commitment" in m["acts"] and "dl" in m["q"]: by.setdefault(m["speaker"], []).append(m)
        fts: dict = {}
        for m in flat:
            if "follow_through" in m["acts"]: fts.setdefault(m["speaker"], []).append(m["k"])
        for v in fts.values(): v.sort()
        for s, cs in by.items():
            keys = fts.get(s, [])
            gaps = [c for c in cs if bisect_right(keys, c["k"]) >= len(keys)]
            if len(gaps) >= 2:
                matches.append(_match("D05", gaps[0]["ep"], [_ref(c) for c in gaps], "needs_clarification", "priority_clarification", severity="low", quality="incomplete", total=len(gaps), confidential=conf_of(gaps[0]["ep"]),
                                      basis=f"{len(gaps)} commitments with a time limit show no follow-through in the analysed messages.", acts={"commitment"}, route="reviewer",
                                      note="This is a process question. Absence of a visible update is not evidence of failure or deception: the channel may be incomplete."))
    if "D12" in active:
        step_k: dict = {}; ver_k: dict = {}; bad_k: dict = {}
        for m in flat:
            if "follow_through" in m["acts"]: ver_k.setdefault(m["speaker"], []).append(m["k"])
            if m["acts"] & BAD or "hostile_expression" in m["sig"]: bad_k.setdefault(m["speaker"], []).append((m["k"], m))
        for v in ver_k.values(): v.sort()
        for v in bad_k.values(): v.sort(key=lambda x: x[0])
        eps: dict = {}
        for m in flat: eps.setdefault(m["ep"], []).append(m)
        for epn, ms in eps.items():
            total_t = 0; own_t: dict = {}; own_bad: dict = {}; done = set()
            for i, m in enumerate(ms):
                if m["acts"] & {"apology", "repair_move"} and m["speaker"] not in done and ((total_t - own_t.get(m["speaker"], 0)) > 0 or own_bad.get(m["speaker"], 0) > 0):
                    done.add(m["speaker"]); sp = m["speaker"]
                    step = next((x for x in ms[i + 1:] if x["speaker"] == sp and "commitment" in x["acts"]), None)
                    verk = ver_k.get(sp, []); pos = bisect_right(verk, step["k"]) if step else None
                    ver_key = verk[pos] if step is not None and pos < len(verk) else None
                    if step and ver_key is not None:
                        badl = bad_k.get(sp, []); bp = bisect_right([x[0] for x in badl], ver_key); relapse = badl[bp][1] if bp < len(badl) else None
                        ver = next(x for x in flat if x["speaker"] == sp and x["k"] == ver_key)
                        matches.append(_match("D12", epn, [_ref(m), _ref(step), _ref(ver)], "observed" if relapse else "protective", "routine", severity="none", quality="partial", confidential=conf_of(epn), counter=[_ref(relapse)] if relapse else [],
                                              basis="After tension: an acknowledgement, a commitment and a later report that it was done, by the same person.", acts=m["acts"] | step["acts"] | ver["acts"],
                                              note="Hostility or a threat from the same person appears afterwards." if relapse else None))
                    else:
                        matches.append(_match("D12", epn, [_ref(m)] + ([_ref(step)] if step else []), "observed", "routine", severity="none", quality="incomplete", confidential=conf_of(epn),
                                              basis="An acknowledgement after tension" + (" and a commitment" if step else "") + ", but no later report that anything was done. An apology alone is not repair.", acts=m["acts"]))
                if m["acts"] & TENSION or "hostile_expression" in m["sig"]:
                    total_t += 1; own_t[m["speaker"]] = own_t.get(m["speaker"], 0) + 1
                if m["acts"] & BAD or "hostile_expression" in m["sig"]: own_bad[m["speaker"]] = own_bad.get(m["speaker"], 0) + 1


MAX_EXCLUSIONS = 200


def _stance_summary(per) -> dict:
    """Which risk wording was NOT counted as evidence and why (stance, protected activity, or a message the resolver never read), and where a stated age under 18 sits. Message numbers only; no wording.
    Every exclusion is listed so a reviewer can look at it: a frame can also be used to hide a real threat, so nothing is dropped silently."""
    ex, ages, by = [], [], {}
    for seq, ms in per:
        for m in ms:
            for e in m["excl"]:
                by[e["reason"]] = by.get(e["reason"], 0) + 1
                if len(ex) < MAX_EXCLUSIONS: ex.append({"episode": seq, "message": m["n"], "cue": e["cue"], "reason": e["reason"], "unresolved": e["unresolved"]})
            if m["age"] and len(ages) < MAX_EXCLUSIONS: ages.append({"episode": seq, "message": m["n"], "age_status": "stated"})
    unclear = [e for e in ex if e["reason"] == "unclear"]
    return {"version": be_stance.STANCE_VERSION, "excluded_total": sum(by.values()), "excluded_by_reason": by, "excluded": ex, "unclear": unclear, "age_statements": ages,
            "rule": "Only wording said directly by the speaker is evidence. Excluded wording is listed here, never dropped silently; unclear wording needs a person to read the context."}


def _statement(msgs, ep, did, act, status, urgency, basis, note, conf, quality="incomplete", route=None):
    """One match per speaker for a statement-level act: a burst of such messages is one incident."""
    out = []
    for sp in sorted({m["speaker"] for m in msgs}):
        ms = [m for m in msgs if m["speaker"] == sp and act in m["acts"]]
        if ms: out.append({**_match(did, ep, [_ref(m) for m in ms], status, urgency, quality=quality, total=len(ms), confidential=conf, acts={act}, basis=basis, note=note, route=route), "_who": sp})
    return out

def d06(msgs, ep, E, conf):
    return _statement(msgs, ep, "D06", "exclusion_after_complaint", "needs_clarification", "priority_clarification", "A speaker stated an exclusion and tied it to the other person's complaint or report.",
                      "Read from the speaker's own words; no exclusion event or record is stored, so this is a question, not a finding.", conf, quality="partial")

def d08(msgs, ep, E, conf):
    return _statement(msgs, ep, "D08", "third_party_pressure", "needs_clarification", "priority_clarification", "A speaker used what others supposedly think, or an instruction to pick a side, to pressure someone.",
                      "Who the third parties are is not stored, so the claim cannot be checked here.", conf)

def d09(msgs, ep, E, conf):
    return _statement(msgs, ep, "D09", "withholding_statement", "needs_clarification", "priority_clarification", "A speaker said they would not send or share something until the other person apologised, admitted something or agreed.",
                      "Access records are not stored, so whether anything was actually withheld cannot be checked here.", conf)

def d15(msgs, ep, E, conf):
    return _statement(msgs, ep, "D15", "exposure_threat", "urgent_human_review", "human_safety_review", "Private material is threatened with exposure unless something is done.",
                      "A single message is enough for review; whether the material exists or the threat is credible is not assessed here.", conf, route="safety_specialist")

def d16(msgs, ep, E, conf):
    return _statement(msgs, ep, "D16", "document_hold", "concerning_pattern", "priority_review", "Someone says they are keeping another person's identity papers until that person works or pays.",
                      "A single explicit statement; whether the papers are actually held, and whether leaving is restricted, is not assessed here.", conf, route="safety_specialist")

def d17(msgs, ep, E, conf):
    return _statement(msgs, ep, "D17", "punitive_silence", "needs_clarification", "priority_clarification", "A speaker said they would not reply or talk until the other person gave in, or announced the silent treatment.",
                      "Only the statement is read; whether the silence happened is not assessed here.", conf)

def d18(msgs, ep, E, conf):
    out = []
    for sp in sorted({m["speaker"] for m in msgs}):
        ms = [m for m in msgs if m["speaker"] == sp and m["q"] & {"cmp", "bel"} and "lf" not in m["q"]]
        if ms: out.append({**_match("D18", ep, [_ref(m) for m in ms], "needs_clarification", "priority_clarification", quality="incomplete", total=len(ms), confidential=conf, acts=set(),
                                    basis="A speaker compared the person unfavourably with someone else, or questioned whether the person belongs.", note="Intent is not assessed: a clumsy comparison can be meant to help."), "_who": sp})
    return out

def d19(msgs, ep, E, conf):
    out = []
    for sp in sorted({m["speaker"] for m in msgs}):
        reply = [m for m in msgs if m["speaker"] == sp and m["n"] > 1 and msgs[m["n"] - 2]["speaker"] != sp and "lf" not in m["q"]]
        pc = [m for m in reply if "pc" in m["q"]]; rg = [m for m in reply if "rg" in m["q"]]
        if pc or len(rg) >= 2:
            ms = sorted(pc + [m for m in rg if m not in pc], key=lambda m: m["n"])
            out.append({**_match("D19", ep, [_ref(m) for m in ms], "needs_clarification", "priority_clarification", quality="incomplete", total=len(ms), confidential=conf, acts=set(),
                                 basis="A speaker agreed in resentful wording at least twice, or said they would do exactly what was asked and nothing more.", note="Tiredness or overload can sound the same; a question, not a finding."), "_who": sp})
    return out

def d20(msgs, ep, E, conf):
    out = []; tension = lambda m: bool(m["acts"] & (TENSION | {"threat", "reproach"}) or "hostile_expression" in m["sig"] or m["q"] & {"dm", "sk"})
    for j, m in enumerate(msgs):
        if m["q"] & {"dm", "sk", "cd", "cl"} or "hostile_expression" in m["sig"]: continue
        before = [x for x in msgs[max(0, j - 3):j] if tension(x)]
        if "pz" in m["q"] and before: kind, basis = "pause", "A pause was offered after tension."
        elif "vf" in m["q"] and any(x["speaker"] != m["speaker"] for x in msgs[max(0, j - 3):j]): kind, basis, before = "verify", "An independent check was offered in the conversation.", [x for x in msgs[max(0, j - 3):j] if x["speaker"] != m["speaker"]][-1:]
        elif "sh" in m["q"]:
            harm = [x for x in msgs[max(0, j - 2):j] if x["speaker"] != m["speaker"] and (x["acts"] & {"threat", "reproach"} or "hostile_expression" in x["sig"])]
            if not harm: continue
            kind, basis, before = "stop", "A third person told the speaker to stop after hostile or threatening wording.", harm
        else: continue
        out.append(_match("D20", ep, [_ref(x) for x in before[-2:]] + [_ref(m)], "protective", "routine", quality="incomplete", total=len(before[-2:]) + 1, confidential=conf, acts=set(m["acts"]),
                          basis=basis, note="Whether the exchange changed afterwards is not assessed here."))
    return out


def run(episodes: list[dict], rows_by_id: dict, numbering: dict | None = None, only: set[str] | None = None, cap: int | None | str = "default") -> dict:
    """Runs every enabled detector over every episode, then the run-level ones (D05, D12) and the cross-episode recurrence rules. Returns matches and what could not run.
    Cost is linear in the number of messages plus a sort; each detector asks per-speaker indexes instead of rescanning."""
    numbering = numbering if numbering is not None else {}
    cap = MAX_MATCHES if cap == "default" else cap
    active = (enabled() if only is None else only & enabled())
    per = [(ep["seq"], _msgs(ep, rows_by_id, numbering)) for ep in episodes]
    conf = {seq: len({m["speaker"] for m in ms}) <= 2 for seq, ms in per}
    idx = {seq: _Ep(ms) for seq, ms in per}
    need_cores = bool(active & {"D02", "D03", "D11"})
    cores = {}
    if need_cores:
        for seq, ms in per:
            E = idx[seq]; cores[seq] = [{"seq": q, "d02": _core02(E, q), "d03": _core03(E, q)} for q in E.sequences()]
    start_key = {seq: (min(m["k"] for m in ms) if ms else None) for seq, ms in per}
    def later_pressure(req, lim, k, this_ep):
        refs = []
        for seq, cs in cores.items():
            if seq == this_ep or start_key[seq] is None or start_key[seq] <= k: continue
            for c in cs:
                if (c["d02"] and (c["d02"]["req"], c["d02"]["lim"]) == (req, lim)) or (c["d03"] and (c["d03"]["req"], c["d03"]["lim"]) == (req, lim)):
                    core = c["d02"] or c["d03"]; refs.append({"episode": seq, "message": per_by[seq][core["i"]]["n"], "_e": per_by[seq][core["i"]]["eid"]})
        return refs
    per_by = dict(per)
    matches = []
    for seq, msgs in per:
        E = idx[seq]; c = conf[seq]
        if "D01" in active: matches += d01(msgs, seq, E, c)
        if "D02" in active: matches += d02(msgs, seq, E, c, cores[seq])
        if "D03" in active: matches += d03(msgs, seq, E, c, cores[seq])
        if "D04" in active: matches += d04(msgs, seq, E, c)
        if "D07" in active: matches += d07(msgs, seq, E, c)
        if "D13" in active: matches += d13(msgs, seq, E, c)
        if "D14" in active: matches += d14(msgs, seq, E, c)
        for did, fn in (("D06", d06), ("D08", d08), ("D09", d09), ("D15", d15), ("D16", d16), ("D17", d17), ("D18", d18), ("D19", d19), ("D20", d20)):
            if did in active: matches += fn(msgs, seq, E, c)
        if "D10" in active: matches += d10(msgs, seq, E, c)
        if "D11" in active: matches += d11(msgs, seq, E, c, cores[seq], later_pressure)
    for did in ("D02", "D03", "D07", "D13"):      # recurrence across independent episodes between the same people upgrades a clarification to a concerning pattern; it never creates a match
        group: dict = {}
        for m in matches:
            if m["detector"] == did: group.setdefault(m.get("_pair") or m.get("_who"), []).append(m)
        for _key, ms in group.items():
            eps = {m["episode"] for m in ms if m["status"] == "needs_clarification"}
            if len(eps) >= 2:
                for m in ms:
                    if m["status"] == "needs_clarification": m["status"] = "concerning_pattern"; m["severity"] = "moderate"; m["note"] = f"The same pattern appears in {len(eps)} separate episodes."
    flat = [m for _s, ms in per for m in ms]
    _run_level(flat, active, matches, lambda e: conf.get(e, False))
    for m in matches: m.pop("_pair", None); m.pop("_who", None); m.pop("_k", None)
    # one incident = matches that share a message; counted once however many detectors or limit messages saw it
    parent = list(range(len(matches)))
    def find(x):
        while parent[x] != x: parent[x] = parent[parent[x]]; x = parent[x]
        return x
    owner: dict = {}
    for k, m in enumerate(matches):
        for r in m["evidence_refs"]:
            key = (r["episode"], r["message"])
            if key in owner: parent[find(k)] = find(owner[key])
            else: owner[key] = k
    roots: dict = {}
    for k, m in enumerate(matches): m["incident"] = f"I-{roots.setdefault(find(k), len(roots) + 1)}"
    for m in matches:
        m["_eids"] = [r.pop("_e") for r in m["evidence_refs"] + m["counterevidence_refs"]]
    matches.sort(key=lambda m: (STATUSES.index(m["status"]) * -1, m["episode"], m["detector"]))
    truncated = cap is not None and len(matches) > cap
    return {"version": DETECTORS_VERSION, "stance": _stance_summary(per), "matches": matches if cap is None else matches[:cap], "match_total": len(matches), "truncated": truncated, "incidents": len(roots), "ran": sorted(active),
            "not_run": [{"id": c[0], "reason": c[10]} for c in CATALOGUE if not c[3]], "unread_messages": sum(1 for _s, ms in per for m in ms if not m["read"]),
            "independence": "Risk and constructive detectors run separately. A protective match never lowers a risk match, and a risk match never removes a protective one. Each detector reads the messages itself and does not use another detector's result.",
            "limits": ["Literal English rules, unvalidated; a missed or false match is expected.", "A match is a candidate for human review, not a conclusion about anyone's character, motive or intent.",
                       "Reply links, roles and channels are not stored, so who answered whom is inferred from order.", "Episodes with two participants or fewer are marked confidential and are never part of a group figure."]}
