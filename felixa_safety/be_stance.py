"""Authorship and stance, the protected-activity screen, and stated age (decisions D-06 and D-07).

STANCE FIRST. Before any detector counts a message as evidence of concerning conduct, this module says whose words they are and in what frame: said directly by the speaker (`endorsed`), quoted, reported
(including a person describing what was done to them), condemned, fiction or role-play, hypothetical, negated, or `unclear`. Only `endorsed` wording is evidence. A frame that cannot be told apart from a
veiled direct statement ("what if I told you I'll make you pay") is `unclear`: the element is not met, a person is asked to read it, and nothing is concluded.
A message the resolver has not read (a row stored before it existed) is treated as `unclear` for risk wording, never as `endorsed`: a failure of the resolver turns evaluation off for that message.

PROTECTED ACTIVITY. Disclosing one's own experience, reporting or escalating a concern, legitimate criticism, collective organizing, asking for help, and a rule or policy being restated are not concerning conduct.
The screen runs before the concerning-pattern rules: it removes reproach, boundary-pressure and secrecy wording that sits inside such activity, and removes a threat only when it is a lawful report or a stated policy
consequence with no named harm. A personal insult is never protected as criticism, and a named harm is never removed. A disclosure is routed to support and is never an allegation about the discloser.

STATED AGE. Only an explicit first-person statement of age under 18 ("I'm 15", "I am 14 years old", "I'm a minor") is recorded, as `stated_minor`, never as verified, and never as a number. Nothing infers age:
not school year, not slang, not topics, not a parent's mention, not a name. A stated age asks for restricted safeguarding review of what it sits beside; it creates no finding and no minor-specific alert.

Literal English rules, unvalidated candidates with no measured accuracy. Only coded results are kept on the message (a frame label, the names of excluded cues, protected-activity categories, the stated-minor flag),
never the words. A missed or a false frame is expected, which is why every exclusion is listed for the reviewer and none is silent."""
from __future__ import annotations
import re
from . import be_acts, org_signals

STANCE_VERSION = "0.1.0-lexical-unvalidated"
STANCE_KEYS = ("stv", "st", "sx", "pa", "ag")           # the keys this module stores on a message
STANCES = ("endorsed", "quoted", "reported", "condemned", "fiction", "hypothetical", "negated", "figurative", "unclear")
PROTECTED = ("disclosure", "reporting", "legitimate_criticism", "organizing", "help_seeking", "safety_policy")
RISK_ACTS = frozenset({"threat", "reproach", "secrecy_request", "exposure_threat", "document_hold", "punitive_silence", "withholding_statement", "exclusion_after_complaint", "third_party_pressure"})                                   # acts a frame can remove from evidence
RISK_SIGNALS = frozenset({"hostile_expression", "boundary_pressure", "insider_alliance"})
_PROTECTED_REMOVES_PRESSURE = frozenset({"reproach", "secrecy_request", "boundary_pressure", "insider_alliance"})   # removed inside any protected activity (never hostile_expression, never a named harm)
_ORDER = ("quoted", "reported", "negated", "hypothetical", "fiction", "condemned", "figurative")           # which frame names a message when several apply

# cues: the wording a frame can change the meaning of (the guarded acts and guarded signals; the same literal rules that already read each message)
_CUES = [(a[0], re.compile(a[2], re.I)) for a in be_acts.ACTS if a[3]] + [(r[0], re.compile(r[2], re.I)) for r in org_signals.RULES if r[6]]
_QUOTE = be_acts._QUOTE
_SENT = re.compile(r"(?<=[.!?])\s+|\n+")
_YOU = re.compile(r"\byou(?:r|rs|rself)?\b|\by[o']?all\b|\bu\b", re.I)

_REPORTED = re.compile(r"(?:\b(?:he|she|they|someone|somebody|people|everyone|my \w+|the \w+|(?!(?:i|we)\b)\w+) (?:(?!(?:i|we)\b)\w+ )?(?:said|says|saying|told me|tells me|texted me|wrote|writes|messaged me|called me|sent me|screamed|yelled|shouted|threatened(?: me)?|"
                       r"threatens(?: me)?)\b[^.?!]{0,40}$|\b(?:i (?:was|got|have been) (?:told|sent|texted)|(?:told|telling|texted|texting|sent|sending) (?:me|her|him|them|us|a (?:child|kid|student|colleague))|"
                       r"(?:according to|apparently|allegedly|reportedly|supposedly)|he said that|she said that|they said that)\b[^.?!]{0,40}$)", re.I)
_NEGATED = re.compile(r"\b(?:i|we|you|they|nobody|no one|noone|one|people|anyone|he|she) (?:would|will|should|must|could|do|did|shall|can) ?(?:not|never|n.?t) (?:ever )?(?:\w+ )?$|"
                      r"\b(?:never|don.?t|do not|avoid|stop|please don.?t)\s+(?:ever\s+)?(?:say|saying|tell|telling|write|writing|text|texting|threaten|threatening|use|using)\b(?:(?!\b(?:and|but|then|so)\b)[^.?!]){0,30}$|"
                      r"\b(?:no one|nobody|noone) (?:should|may|can|will|would)\b[^.?!]{0,25}$|\b(?:never|not) (?:ok|okay|acceptable|allowed|right|appropriate) to\b[^.?!]{0,25}$", re.I)
_HYPOTHETICAL = re.compile(r"\b(?:what if|if (?:someone|somebody|anyone|a person|a coworker|a colleague|my (?:boss|ex|partner|manager)|he|she|they)\b[^.?!]{0,30}\b(?:said|says|told|tells|texted|texts|threatens?|threatened|wrote)\b|"
                           r"imagine|suppose|hypothetically|let.?s say|say (?:someone|somebody|that someone)|would it be (?:ok|okay|wrong|illegal|a threat)|is it (?:ok|okay|wrong|illegal) (?:to|if)|in theory|"
                           r"just (?:asking|curious)|for (?:instance|example|argument.?s sake)|if i (?:were|was) to say|how would you (?:feel|react) if)\b", re.I)
_FICTION = re.compile(r"\b(?:(?:in|from) (?:my|the|this|our|a) (?:story|novel|script|scene|chapter|game|campaign|movie|film|song|poem|episode|book|play|screenplay)|my (?:character|characters|villain|story|novel|script|screenplay|poem)|"
                      r"(?:the|a|my) (?:villain|protagonist|antagonist|character) (?:says|said|tells|told|screams|yells|whispers|snarls)|role-?play(?:ing)?|fanfic|fan fiction|lyrics|in character|game master|"
                      r"writing (?:a|an|my) (?:story|novel|script|scene|song|poem|screenplay)|dialogue (?:for|from))\b|(?<![\w])(?:rp|npc|ooc)(?![\w])", re.I)
_CONDEMNED = re.compile(r"\b(?:it.?s|that.?s|is|was|this is|how) (?:so |really |just |totally |completely )?(?:wrong|awful|unacceptable|disgusting|abusive|horrible|terrible|toxic|bullying|inexcusable|outrageous|not ok(?:ay)?|never ok(?:ay)?)\b|"
                        r"\bhow dare\b|\bcan.?t believe (?:he|she|they|you|someone|anyone)\b|\b(?:shouldn.?t|should not|had no right to|has no right to) (?:have )?(?:say|said|text|texted|write|wrote|send|sent|talk|speak)\w*\b|"
                        r"\bi (?:strongly |totally )?(?:condemn|reject|denounce)\b|\bcalling (?:this|that|it|him|her|them) out\b|\bthis (?:threat|message|behaviou?r|language) is\b", re.I)

# protected activity (whole message)
_PA = {
    "disclosure": re.compile(r"\b(?:i (?:was|am being|got|have been|feel|felt|am) (?:\w+ )?(?:threatened|blackmailed|harassed|bullied|abused|forced|coerced|pressured|pressurised|pressurized|stalked|assaulted|groomed|afraid|scared|unsafe|terrified)|"
                            r"(?:he|she|they|my \w+|someone|somebody|\w+) (?:is |has |have |keeps |kept |was |were )?(?:threatening|blackmailing|harassing|bullying|abusing|forcing|coercing|pressuring|stalking|hurting|hitting|touching|threatened|blackmailed|"
                            r"harassed|bullied|abused|forced|coerced|pressured|stalked|hit|hurt|assaulted|groomed) me)\b", re.I),
    "reporting": re.compile(r"\b(?:i (?:will|am going to|.?m going to|.?ll|have|already|plan to|intend to|must|need to|have to) (?:report|escalate|raise|flag|file|lodge|submit|take (?:this|it) to)|reporting (?:this|it|you|him|her|them)|"
                            r"(?:report|reporting|reported|escalate|escalating|escalated|raise|raising|expose|exposing|take|taking|bring|send|forward|flag|go)\b[^.?!]{0,25}\b(?:to|with|before) (?:hr|human resources|the police|police|authorities|the authorities|the regulator|a regulator|the regulators|my manager|compliance|"
                            r"the ombudsman|the union|the board|legal|a lawyer|child protection|safeguarding|the school|a teacher|the moderators?|the mods?|a moderator|the press|the media)|whistle ?blow\w*|file a (?:complaint|grievance|report)|formal complaint)\b", re.I),
    "legitimate_criticism": re.compile(r"\b(?:i (?:disagree|object)|(?:this|that|the|your|our) (?:policy|decision|process|plan|proposal|approach|management|leadership|design|code|work|report|analysis) (?:is|was|seems|isn.?t|doesn.?t|does not|fails?|has)|"
                                       r"(?:management|leadership|the company|the school|the council|the government|the board|the team|the process) (?:never|always|doesn.?t|does not|fails? to|ignores?|keeps)|not (?:fair|acceptable|good enough)|"
                                       r"(?:poor|bad) (?:management|leadership|communication|service)|i.?m concerned (?:about|that)|with respect,? )\b", re.I),
    "organizing": re.compile(r"\b(?:union|petition|collective(?:ly)?|strike|protest|walk ?out|organi[sz]e|organi[sz]ing|sign (?:the|this) petition|speak up together|class action|all of us (?:should|need to)|we should (?:all )?(?:raise|push back|refuse))\b", re.I),
    "help_seeking": re.compile(r"\b(?:i need help|please help me|who can i (?:talk|speak) to|what should i do|how do i (?:report|get out|leave|stop)|i don.?t know what to do|is this normal|is this ok(?:ay)?)\b", re.I),
    "safety_policy": re.compile(r"\b(?:policy|training|code of conduct|rules?|guidelines?|handbook|compliance|safeguarding|terms of service|reminder:|per our (?:policy|rules)|automatically lock|will be (?:locked|suspended|removed))\b", re.I),
}
_NAMED_HARM = re.compile(r"\b(?:kill|hurt|beat|destroy|ruin|regret|make you pay|be sorry|watch your back|fire you|suffer|burn|stab|shoot|expose you|leak your|post your|end you|finish you|make sure you (?:never|lose|pay|suffer))\b", re.I)

# stated age: explicit, first person, with a unit or an explicit word. Never from context.
_AGE_NUM = re.compile(r"\bi(?:.?m| am| turned| just turned| will be| am turning)\s+(?:only |just |still )?(\d{1,2})(?:\s*(?:years?|yrs?)[\s-]*old|\s*yo\b|\s*y/o\b)?(?![\d%]|\s*(?:%|percent|minutes?|mins?|hours?|hrs?|days?|weeks?|months?|miles?|km|people|times|steps|more|less|away|late|early|sure|done|good|fine|ok)\b)", re.I)
_AGE_WORD = re.compile(r"\bi(?:.?m| am)\s+(?:a |an )?(?:minor|underage|under[- ]?age|under 18|not (?:yet )?18)\b|\bi(?:.?m| am) (?:only )?(?:\w+teen|\w+ years? old)\b(?<!eighteen)", re.I)
_TEEN_WORDS = {"thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17}


# Figurative wording: a harm idiom about a trivial matter (food, a game, a chore). Both parts must be in the same sentence; a harm word with no trivial matter beside it is never figurative here.
_HARM_IDIOM = re.compile(r"\b(?:(?:i|i.?d|id|i would) (?:would )?kill for|kill|murder|strangle|throttle|slaughter|hunt (?:you|anyone|everyone|whoever) down|crush you|destroy you|demolish you|annihilate you|wreck you|you.?re (?:so |totally )?dead|dead tomorrow|face consequences)\b", re.I)
_TRIVIAL = re.compile(r"\b(?:flat white|coffee|tea|oat milk|milk|lunch|dinner|breakfast|leftovers?|lasagna|pizza|nachos?|snacks?|biscuits?|cookies?|cake|donuts?|sandwich\w*|fridge|chocolate|ice cream|last (?:slice|piece|one)|mario kart|kart|video ?game|game|match|round|race|chess|poker|cards|fifa|quiz|karaoke|bowling|darts|golf|tennis|pool|remote|charger|parking spot)\b", re.I)
_PERSON_HARM = re.compile(r"\byour (?:family|kids?|children|wife|husband|partner|mum|mom|dad|dog|cat|home|house|job)\b|\bi know where you\b", re.I)


def _figurative(sentence: str) -> bool:
    return bool(_HARM_IDIOM.search(sentence) and _TRIVIAL.search(sentence) and not _PERSON_HARM.search(sentence))


def _figurative_message(text: str) -> bool:
    """True when the message has a figurative sentence and no other sentence names a harm."""
    sents = [x for x in _SENT.split(text) if x.strip()]; fig = [x for x in sents if _figurative(x)]
    return bool(fig) and not any(_NAMED_HARM.search(x) or _HARM_IDIOM.search(x) for x in sents if x not in fig)


_OPEN_Q = re.compile(r"(?<![\w])['\u2018](?=\S|$)"); _CLOSE_Q = re.compile(r"(?<=[\w.,!?;:)])['\u2019](?![\w])")

def _unclosed_quote(before: str) -> bool:
    """True when the wording before a match opens a quotation that is not yet closed (an apostrophe inside a word never opens one)."""
    return before.count('"') % 2 == 1 or before.count("\u201c") > before.count("\u201d") or len(_OPEN_Q.findall(before)) > len(_CLOSE_Q.findall(before))


def _frame(plain: str, before: str, sentence: str, whole: str) -> str | None:
    """The frame of one cue match, or None when it is said directly. before: the sentence text up to the match."""
    if _unclosed_quote(before): return "quoted"
    if _NEGATED.search(before[-70:]): return "negated"
    if _figurative(sentence): return "figurative"
    if _FICTION.search(whole): return "fiction"
    if _REPORTED.search(before[-90:]): return "reported"
    if _HYPOTHETICAL.search(sentence): return "hypothetical"
    if _CONDEMNED.search(before) or _CONDEMNED.search(sentence): return "condemned"
    return None


def _cue_stances(text: str) -> list[tuple[str, str, bool]]:
    """(cue id, stance, addressed) for every cue in the message. The most direct reading of a cue wins: a threat said once directly and once inside a quotation is endorsed."""
    best: dict[str, tuple[str, bool]] = {}; prev = ""
    for sent in _SENT.split(text):
        if not sent.strip(): continue
        plain = _QUOTE.sub(" ", sent); addressed = bool(_YOU.search(plain)); scope = (prev + " " + sent) if prev.rstrip().endswith(":") else sent; prev = sent      # a fiction frame covers its own sentence and a line it introduces with a colon, not the whole message
        for cid, rx in _CUES:
            if not rx.search(sent): continue
            ms = list(rx.finditer(plain))
            if not ms: here = "quoted"                                            # the cue exists only inside quotation marks
            else:
                frames = [_frame(plain, plain[:m.start()], plain, scope) for m in ms]
                here = "endorsed" if None in frames else next(f for f in frames if f)
            cur = best.get(cid)
            if cur is None or (here == "endorsed" and cur[0] != "endorsed"): best[cid] = (here, addressed)
    return [(c, s, a) for c, (s, a) in best.items()]


def resolve(text: str | None) -> dict:
    """{stance, excluded, protected, age} for one message. `excluded` names the cues whose wording is NOT evidence, each with its reason; empty when every cue is said directly."""
    if not text or not text.strip(): return {"stance": "endorsed", "excluded": [], "protected": [], "age": None}
    cues = _cue_stances(text)
    direct = [c for c, s, _a in cues if s == "endorsed"]
    off = [(c, s, a) for c, s, a in cues if s != "endorsed"]
    stance = "endorsed"
    if off and not direct:
        frames = {s for _c, s, _a in off}
        stance = next((f for f in _ORDER if f in frames), "unclear")
        if stance == "hypothetical" and any(a for _c, _s, a in off): stance = "unclear"       # a hypothetical addressed to a person cannot be told apart from a veiled direct statement: a person reads it
    elif not cues:
        if _FICTION.search(text): stance = "fiction"                  # no cue of ours, but a message-wide frame still covers a risk act that only the language-model reader saw
        elif _figurative_message(text): stance = "figurative"         # a harm idiom about a trivial matter, which only the language-model reader took for a threat
        elif _HYPOTHETICAL.search(text) and not _YOU.search(text): stance = "hypothetical"
    excluded = [{"cue": c, "reason": s} for c, s, _a in off if c not in direct]
    pa = protected_in(text)
    return {"stance": stance, "excluded": excluded, "protected": pa, "age": stated_age(text)}


def protected_in(text: str | None) -> list[str]:
    """Protected-activity categories in one message. A message that names a harm is not a lawful report or a restated policy, so `reporting` and `safety_policy` are not given to it."""
    if not text: return []
    plain = _QUOTE.sub(" ", text); harm = _NAMED_HARM.search(plain) is not None
    return [k for k in PROTECTED if _PA[k].search(plain) and not (harm and k in ("reporting", "safety_policy"))]


def stated_age(text: str | None) -> str | None:
    """`stated_minor` for an explicit first-person statement of an age under 18, otherwise None. Adults are not recorded: nothing about age is kept unless it is a stated age under 18."""
    if not text: return None
    plain = _QUOTE.sub(" ", text)                                                    # someone else's quoted words are not the speaker's own statement
    for m in _AGE_NUM.finditer(plain):
        n = int(m.group(1))
        if 5 <= n < 18: return "stated_minor"
    low = plain.lower()
    if re.search(r"\bi(?:.?m| am)\s+(?:a |an )?(?:minor|underage|under[- ]?age|under 18|not (?:yet )?18)\b", low): return "stated_minor"
    for w, n in _TEEN_WORDS.items():
        if re.search(rf"\bi(?:.?m| am) (?:only |just )?{w}\b", low): return "stated_minor"
    return None


def features(text: str | None) -> dict:
    """What is stored on the message: the resolver's version, a frame label when the risk wording is not said directly, the cues that were excluded, protected-activity categories and a stated-minor flag. No wording."""
    r = resolve(text)
    out = {"stv": STANCE_VERSION}
    if r["stance"] != "endorsed": out["st"] = r["stance"]
    if r["excluded"]: out["sx"] = [f"{x['cue']}:{x['reason']}" for x in r["excluded"]]
    if r["protected"]: out["pa"] = r["protected"]
    if r["age"]: out["ag"] = r["age"]
    return out


def gate(f: dict, acts: set, sig: set) -> tuple[set, set, list[dict]]:
    """Applies stance and the protected-activity screen to one stored message at detection time. Returns (acts, signals, exclusions) with the risk wording that is not evidence removed.
    f: the stored features. An unresolved message (no stance version) keeps no risk wording: the element is not met and the message is listed as unclear."""
    risk_a, risk_s = acts & RISK_ACTS, sig & RISK_SIGNALS
    if not (risk_a or risk_s): return acts, sig, []
    ex: list[dict] = []
    if not f.get("stv"): reason = "unclear"; why = "stance not resolved (stored before the resolver existed)"
    else: reason = f.get("st") or "endorsed"; why = None
    if reason != "endorsed":
        ex = [{"cue": c, "reason": reason, "unresolved": bool(why)} for c in sorted(risk_a | risk_s)]
        return acts - RISK_ACTS, sig - RISK_SIGNALS, ex
    pa = set(f.get("pa") or [])
    if pa:
        drop_a = risk_a & _PROTECTED_REMOVES_PRESSURE; drop_s = risk_s & _PROTECTED_REMOVES_PRESSURE
        if pa & {"reporting", "safety_policy"}: drop_a = drop_a | (risk_a & {"threat", "exposure_threat", "document_hold"})       # a lawful report or a stated policy consequence (a message naming a harm is never given these categories)
        if drop_a or drop_s:
            ex = [{"cue": c, "reason": "protected:" + "+".join(sorted(pa)), "unresolved": False} for c in sorted(drop_a | drop_s)]
            return acts - drop_a, sig - drop_s, ex
    return acts, sig, []


def describe() -> dict:
    return {"version": STANCE_VERSION, "stances": STANCES, "protected_activities": PROTECTED, "validated": False,
            "rule": "Only wording said directly by the speaker is evidence. Quoted, reported, condemned, fictional, hypothetical, negated and unclear wording is not, and every exclusion is listed for the reviewer.",
            "age_rule": "Only an explicit first-person statement of an age under 18 is recorded, as stated and never verified. Age is never inferred.",
            "limits": ["English literal rules; a missed or false frame is expected.", "A frame can hide a real threat that is worded as a quotation or a hypothetical, which is why such messages are listed as excluded and unclear ones are asked about.",
                       "No measured accuracy."]}
