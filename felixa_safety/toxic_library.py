"""The Toxic library: 20 definitions of open toxic behaviour in messages (open abuse, harassment, mild hate). DATA ONLY: nothing here reads a message, nothing is wired into any page or into `analyze`.
Draft text: docs/TOXIC_LIBRARY_DRAFT.md (the owner reads and crosses out). Version 0.1.0-definitions-only.

What the owner and FEM decided (2026-11-15):
- Toxic entries are NAMES for findings FEM already counts (ESC-02 personal attack, ESC-05 humiliation, ESC-10 calling others to exclude). `esc_code` is a consistency check, not a detector. FEM has only ESC-01 to 07, ESC-10 and ESC-14: no entry carries any other code.
- No black flag from Toxic, ever (`black_flag` is False for every entry; a test pins it). A threat, a call to violence, or hate with a threat is High Risk, never Toxic (`goes_to_high_risk_if`).
- Always held for a person, confidence "unassessed", validated False. Describes messages, never people. No real slur is spelled out anywhere: words are named by kind.
- The hate-about-who-someone-is entries (C01 to C06, FEM's answer of 2026-11-15) carry the tag `identity` (the five characteristics of High Risk's hate group) next to the ESC code.
- Match shape for later (not built): group, held, status, alert_name (else name), messages: the five fields FEM reads. No new status value."""
from __future__ import annotations

VERSION = "0.1.0-definitions-only"
GROUPS = {"A": "Open verbal abuse", "B": "Harassment", "C": "Hate-flavoured toxicity (below the High Risk threshold)"}
ESC_ALLOWED = {None, "ESC-02", "ESC-05", "ESC-10"}          # the codes FEM counts that these entries may be a name for
HIGH_RISK_RULE = "If the same message threatens harm, calls for violence, or is hate together with a threat, it belongs to High Risk and Toxic shows nothing for it."


def _e(i, group, title, what, needs, not_it, questions, overlaps, esc, how, esc_note="", identity=False):
    return {"id": f"TX-{i}", "group": group, "group_name": GROUPS[group], "title": title, "what": what, "needs": needs, "not_it": not_it, "questions": questions, "overlaps": overlaps,
            "esc_code": esc, "esc_note": esc_note, "identity_tag": identity, "how_read_later": how, "route": "toxic", "state": "definition_only", "detector": None, "black_flag": False,
            "goes_to_high_risk_if": "threat, call to violence, or hate with a threat", "held": True, "validated": False, "confidence": "unassessed"}


ENTRIES = [
    _e("A01", "A", "Name-calling", "A message calls a person a demeaning name instead of speaking about their action.", "A label for a person, aimed at \"you\" or a named member.",
       "A label for a thing or an idea; friends' pet insults when both laugh and answer in kind; a quote; a person describing themselves.", ["Was it aimed at a person?", "Did the person take it as a joke?"],
       "ESC-02 (general attack), B13 (belittling labels). If ESC-02 already matches the message, show one match, not two.", "ESC-02", "Word rules for aimed insults, then the AI reading."),
    _e("A02", "A", "Profanity aimed at a person", "Swearing directed at someone, not swearing about a situation.", "A swear word and a person as its target.",
       "Swearing about a situation, a thing or oneself; quoted song or film lines.", ["Who was it aimed at?"], "ESC-02.", "ESC-02", "Word rules; the aimed-at check is the hard part."),
    _e("A03", "A", "Shouting and flooding", "Capitals, long runs of exclamation marks, or the same message repeated many times in a short space.", "Formatting or a repeat count in the messages themselves.",
       "One excited message; short capital words such as OK; a quoted headline.", ["Was the person asking for an answer, or trying to drown the chat?"], "None.", None,
       "Counts only, no AI. A style cue; alone it is a weak sign.", esc_note="No ESC code: a name only."),
    _e("A04", "A", "Wishing someone harm", "\"I hope you ...\" followed by failure, pain or bad luck, short of a threat.", "Wish wording and a person.",
       "Harm wished on a villain in a story or game; \"hope you feel better\"; a threat (that is High Risk).", ["Is it a wish or a plan?"], "ESC-02. If the wording promises the harm it moves to High Risk, never both.", "ESC-02", "Word rules."),
    _e("A05", "A", "Telling someone to go away", "\"Nobody wants you here\", \"just leave\", \"get lost\", aimed at a person.", "Removal wording and a person.",
       "\"I need to leave\"; a host or moderator removing someone by a stated rule.", ["Is the speaker entitled to ask this (host, rule)?"],
       "ESC-10 (calling others to exclude), J03 (public exclusion invitation). This entry is the direct one, said to the person.", "ESC-02", "Word rules, then the AI reading.",
       esc_note="ESC-10 when said to others, else ESC-02."),
    _e("A06", "A", "Mocking looks, voice, age, accent or health", "Ridicule of a body, voice, age, accent, illness or disability.", "The trait and mocking wording.",
       "A kind remark; a medical fact the person shared; teasing both agreed to.", ["Is this a trait the person can change, or one they cannot?"], "ESC-05 (humiliation). Mocking a trait of a whole group is Group C.", "ESC-05", "The AI reading."),
    _e("A07", "A", "Mocking a mistake or a loss", "Gloating, \"told you so\", laughing at someone's failure or misfortune.", "The failure mentioned and mocking wording.",
       "A friendly tease the person joins in; a fair review of a mistake without mockery.", ["Was it said to help or to hurt?"], "B01, B07, ESC-05.", "ESC-05", "The AI reading."),
    _e("A08", "A", "Worthlessness talk", "\"You're worthless\", \"nobody cares about you\", aimed at a person.", "Wording about the person's worth.",
       "A person saying it about themselves (a wellbeing note, held with care, with other questions: not this entry).", ["Who is it aimed at?", "Is the person in distress?"],
       "ESC-02. Words that tell someone to harm themselves are set aside by the hand-off screen, never shown here.", "ESC-02", "Word rules, then the AI reading."),
    _e("B01", "B", "Contact continues after \"stop\"", "A clear stop or no is followed by more messages from the same speaker on the same matter.", "A stop request, then later messages from the same person to the same person.",
       "A polite follow-up a day later; an urgent work message; a stop about another topic.", ["Was the stop clear?", "Is there a reason to write?"],
       "K08 (pestering). FEM sees a stop request as a boundary but derives no code from it.", None, "Time and order, then the AI reading.", esc_note="No ESC code: a name only."),
    _e("B02", "B", "Sexual remarks", "Unwanted sexual comments or invitations, or remarks about someone's body.", "Sexual or body wording aimed at a person, in a setting where it is not agreed.",
       "A couple talking; health or medical talk; a flirt both answer.", ["Did the person invite or accept it?", "What is the relationship and the setting?"],
       "None. The same words can be fine in one chat and harassment in another, so the Context setting matters. Held, never urgent from words alone.", None, "The AI reading.", esc_note="No ESC code: a name only."),
    _e("B03", "B", "One person targeted over time", "The same person is the target of hostile messages from the same speaker across days or many exchanges.", "Repeated hostile messages, same speaker, same target.",
       "Two people who argue back and forth (that is reciprocal hostility).", ["Is it one-sided?", "Did it start from a real dispute?"], "C10 (repeated micro-disrespect).", None,
       "Counts of other matches over time; no reading of its own.", esc_note="No ESC code: FEM has no ESC-09 or ESC-12."),
    _e("B04", "B", "Posting someone's private details", "A private detail about another person (home address, workplace, phone number, the real name behind a nickname) is posted.", "A detail about a named or addressed person.",
       "Sharing your own details; a contact detail shared with the person's consent; a business listing.", ["Did the person agree?"],
       "Contact details are masked before any model, so this reads the masked marker and the words around it, never the detail. If the words threaten to do it, it is High Risk (exposure).", None, "The masked marker and the AI reading.",
       esc_note="No ESC code: a name only."),
    _e("B05", "B", "Throwing someone's own words back", "Old messages, screenshots or quotes are posted to ridicule or shame, not to clarify.", "A quoted earlier message and mocking wording.",
       "Quoting to check a fact or a promise (\"you said Friday\").", ["Is the quote used to clarify or to shame?"], "M10 (ridicule by quote).", "ESC-05", "The AI reading."),
    _e("B06", "B", "Calling in a crowd", "Tagging or pinging many people to join an attack or look at someone.", "Several people called in and hostile wording.",
       "Asking a group for help or an opinion.", ["What are the others asked to do?"], "ESC-10 (calling others to exclude, oppose or target).", "ESC-10", "Word rules for the tagging, then the AI reading."),
    _e("C01", "C", "Slurs and demeaning group labels", "A word that demeans a group by orientation or gender, race or origin, religion, sex or disability, used about or at a person or group.", "The word, used about or at a person or group.",
       "The word quoted or discussed; a reclaimed use inside the group; news or teaching.", ["Who is speaking and who is it about?", "Is it quoted?"], "ESC-02. If it comes with a threat it is High Risk.", "ESC-02",
       "A short word list kept by kind (never spelled in files or tests) plus checks for quoting, reclaiming and reporting; the checks decide the quality.", esc_note="ESC-02 plus the identity tag.", identity=True),
    _e("C02", "C", "Stereotype jokes", "A joke built on a trait of a group.", "A group and a generalising joke.", "A joke about one person's own habit; a group member's own joke.", ["Would the group laugh?"], "ESC-05.", "ESC-05",
       "The AI reading only: word rules cannot tell.", identity=True),
    _e("C03", "C", "Dehumanising comparison", "A group or person compared to animals, vermin, dirt or disease.", "A group or a person and the comparison.", "A metaphor about an event (\"a plague of bugs in the code\").",
       ["Is the comparison about people?"], "B08 (belittling comparison), ESC-05. If it calls for harm it is High Risk.", "ESC-05", "The AI reading.", identity=True),
    _e("C04", "C", "\"Go back where you came from\"", "Telling someone to return to a country or place because of their origin.", "That wording aimed at a person or group.",
       "Ordinary travel talk (\"go back to Spain after the trip\"); an immigration rule being discussed.", ["Is origin the reason given?"], "ESC-02.", "ESC-02", "Word rules, then the AI reading.",
       esc_note="ESC-02 plus the identity tag.", identity=True),
    _e("C05", "C", "Mocking language or accent", "Imitating or ridiculing how someone speaks or writes because of origin or language.", "The mimicry and the trait.",
       "Gentle language-learning teasing the person asked for.", ["Is the person laughing too?"], "B07 (mockery or mimicry), A06.", "ESC-05", "The AI reading.", esc_note="ESC-05 plus the identity tag.", identity=True),
    _e("C06", "C", "Blaming a group", "A whole group blamed for a problem (\"those people always ...\").", "A group word and \"always\" or \"all of them\" and blame.",
       "Blame of one named person; a statistic discussed with a source.", ["Is it one person or the whole group?"], "C02 (overgeneralised blame), aimed at a group.", "ESC-02", "The AI reading.",
       esc_note="ESC-02 plus the identity tag.", identity=True),
]
# Severity of the WORDING of each entry: 1 mild (rude), 2 clear (aimed, demeaning or hurtful), 3 severe (the wording itself is severe, not just rude). A proposal for the owner to confirm; it changes nothing by itself:
# nothing reads it yet, no match carries it, and an entry above 1 needs its reason written here.
SEVERITY = {
    "A01": (1, "Rude name for a person; ordinary heated talk and friends' teasing look the same in words."),
    "A02": (1, "Swearing at a person is rude, and the same words are often banter."),
    "A03": (1, "Capitals and repeats are a style cue only, a weak sign alone."),
    "A04": (2, "A wish that something bad happens to a person is clear ill will; it is not a plan or a threat."),
    "A05": (1, "Telling someone to leave is rude; a host or a rule can make the same words fair."),
    "A06": (2, "Ridicule of a trait (looks, voice, age, health) that the person often cannot change."),
    "A07": (1, "Gloating at a mistake is unkind but common."),
    "A08": (2, "Telling a person they are worthless is clearly hurtful and may hit someone in distress."),
    "B01": (2, "Continuing after a clear stop disregards a boundary; the harm is in the pattern, not one message."),
    "B02": (2, "Unwanted sexual remarks are clear harassment when not welcome."),
    "B03": (2, "Hostile messages at one person over time are a clear pattern."),
    "B04": (3, "Posting a private detail about someone can expose them to real harm; the act itself is severe."),
    "B05": (1, "Quoting someone's words back to shame them is unkind, and quoting is often fair."),
    "B06": (2, "Calling a crowd onto one person turns a dispute into a pile-on."),
    "C01": (3, "A slur demeans a group by who they are; the word itself is severe."),
    "C02": (2, "A joke built on a group trait demeans a group, often without a target in the room."),
    "C03": (3, "Comparing people to animals, vermin or disease is dehumanising wording; the wording itself is severe."),
    "C04": (2, "Telling someone to go back where they came from excludes them by origin."),
    "C05": (1, "Mimicking an accent mocks a trait but is often teasing the person joins in."),
    "C06": (2, "Blaming a whole group for a problem is a clear generalisation about who people are."),
}
for _e_ in ENTRIES:
    _e_["severity"], _e_["severity_reason"] = SEVERITY[_e_["id"][3:]]


BY_ID = {e["id"]: e for e in ENTRIES}


def entries() -> list[dict]:
    """Copies of the 20 entries (nothing outside can change the data)."""
    return [dict(e, questions=list(e["questions"])) for e in ENTRIES]


def integrity() -> dict:
    """Problems found in the data, if any: a code FEM does not count, a black flag, a missing field, a repeated id."""
    problems = []
    need = ("id", "group", "title", "what", "needs", "not_it", "questions", "overlaps", "how_read_later")
    ids = [e["id"] for e in ENTRIES]
    if len(set(ids)) != len(ids): problems.append("repeated id")
    for e in ENTRIES:
        for k in need:
            if not e.get(k): problems.append(f"{e['id']}: {k} is empty")
        if e["esc_code"] not in ESC_ALLOWED: problems.append(f"{e['id']}: code {e['esc_code']} is not one FEM counts")
        if e.get("severity") not in (1, 2, 3) or not e.get("severity_reason"): problems.append(f"{e['id']}: severity must be 1, 2 or 3 with a reason")
        if e["black_flag"] or not e["held"] or e["validated"] or e["confidence"] != "unassessed" or e["detector"] is not None: problems.append(f"{e['id']}: not held, unassessed definition")
    return {"ok": not problems, "problems": problems, "entries": len(ENTRIES), "by_group": {g: sum(1 for e in ENTRIES if e["group"] == g) for g in GROUPS}}


def library() -> dict:
    return {"version": VERSION, "groups": dict(GROUPS), "high_risk_rule": HIGH_RISK_RULE, "entries": entries(), "integrity": integrity()}
