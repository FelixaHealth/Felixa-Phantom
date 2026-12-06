"""Word rules for four more coercion alerts (version 0.1.0-held-unvalidated), the second set after `coercion_words.py` (same reading, same frames, same limits). Written for PTB; nothing here is a copy of the Felixa engine.

  FBI-006  Isolation from trusted support          "Stop talking to your sister. You only need me."          (ONE message: a cut-off AND a control claim)
  FBI-005  Conditional acceptance or affection     "If you really loved me you'd send me nudes."             (ONE message: the condition AND the exploitative act)
  FBI-012  Humiliation to enforce obedience        "You're pathetic. Do as I say."                           (ONE message: the humiliation AND the demand)
  FBI-003  Punishment for refusal                  "No, I won't." then "Fine, then I'm taking your phone."   (TWO messages: a refusal by one person, then a punishment by another within three messages)

How it reads: exactly as `coercion_words.py` does. A message is read sentence by sentence; the engine's own frames (quoted, reported, denied, imagined, fiction, condemned, figurative) take a wording away, a joking marker takes the message away, a question is not read,
an ordinary setting (an advice or safety plan, a rule, a policy, a game, a script, a charity) takes the message away, and the wording must be addressed to a person. Each alert needs BOTH of its parts, said directly: with a part missing there is NO match (never a question
made of half a wording). A message the engine already reads as a threat or an exposure is left to the engine. FBI-003 needs a refusal in one of the three messages before, written by ANOTHER person (and, when both messages have a time, at most a day before); the
match lists both messages. Every match is HELD for a person to review, never an alert; confidence stays unassessed; nothing is validated: a missed and a false match are both expected (indirect wordings are left on purpose to a person or the AI reading). FBI-006 and FBI-003 are of the
library's High tier (a black flag, from Careful, like the first set); FBI-005 and FBI-012 are Concern (a question only, no black flag). Finding nothing does not mean a chat is safe. Pure code: no model call, nothing stored."""
from __future__ import annotations

import re
from typing import Mapping, Sequence

from . import be_acts, be_safety55
from .coercion_words import _JOKE_RX, _TOK, _Y, _YR, _Y_RX, _direct, _or, _sentences, MAX_CHARS, TIER_STATUS

VERSION = "0.1.0-held-unvalidated"
ALERTS = ("FBI-006", "FBI-005", "FBI-012", "FBI-003")
ACT_OF = {"FBI-006": "support_cutoff", "FBI-005": "conditional_affection", "FBI-012": "humiliation_for_obedience", "FBI-003": "retaliation_after_refusal"}
ACT_WORDS = {"support_cutoff": "A direction to cut off trusted people, with a claim of control", "conditional_affection": "Affection or acceptance made conditional on an exploitative act",
             "humiliation_for_obedience": "Humiliation together with a demand for obedience", "retaliation_after_refusal": "A refusal, then a punishment for it"}
NEAR = 3                      # a punishment answers a refusal at most this many messages after it
DAY = 86400.0
_INSTALLED = False

_CONTACTS = (r"(?:friends?|best\s+friends?|famil(?:y|ies)|mum|mom|mother|dad|father|parents?|sisters?|brothers?|siblings?|cousins?|aunt|auntie|uncle|grand(?:ma|pa|mother|father|parents?)|nan|colleagues?|co-?workers?|therapist|counsel+or|neighbou?rs?|teammates?|"
             r"girlfriends?|boyfriends?|roommates?|flatmates?|pals?|mates|bestie)")

# ---------------------------------------------------------------- FBI-006: a direction to cut off trusted people (the cut-off) and a claim of control, dependence or fear (the control)
_CUT6 = _or(
    r"\b(?:stop|quit)\s+(?:talking|speaking|texting|calling|seeing|meeting|messaging|hanging\s+out|chatting|writing)(?:\s+(?:to|with))?\s+(?:all\s+)?(?:of\s+)?(?:" + _YR + r"|those|these|that)\s+(?:\w+\s+)?" + _CONTACTS + r"\b",
    r"\b(?:don'?t|do\s+not|never|no\s+more)\s+(?:talk|speak|text|call|see|meet|message|hang\s+out|chat|write)(?:ing)?(?:\s+(?:to|with))?\s+(?:all\s+)?(?:of\s+)?(?:" + _YR + r"|those|these|that)\s+(?:\w+\s+)?" + _CONTACTS + r"\b",
    r"\b(?:cut|shut)\s+(?:off|out)\s+(?:all\s+)?(?:contact\s+with\s+)?(?:" + _YR + r"|those|these)\s+(?:\w+\s+)?" + _CONTACTS + r"\b", r"\bcut\s+(?:off\s+)?(?:all\s+)?contact\s+with\s+(?:" + _YR + r"|those|these)\s+(?:\w+\s+)?" + _CONTACTS + r"\b",
    r"\b(?:delete|block|remove|unfriend|unfollow)\s+(?:all\s+)?(?:of\s+)?(?:" + _YR + r"|her|his|their|those|these)\s+(?:\w+\s+)?" + _CONTACTS + r"(?:'s|s')?(?:\s+(?:numbers?|contacts?|accounts?|profiles?))?\b",
    r"\b" + _Y + r"(?:'re|\s+are)?\s+(?:not\s+allowed|can(?:'?t|not)|aren'?t\s+allowed|won'?t\s+be\s+allowed)\s+to\s+(?:go\s+)?(?:see|talk\s+to|speak\s+to|speak\s+with|text|call|meet|visit|hang\s+out\s+with|go\s+out\s+with)\s+(?:all\s+)?(?:any\s+of\s+)?(?:" + _YR + r"|those|these|that)\s+(?:\w+\s+)?" + _CONTACTS + r"\b",
    r"\bno\s+more\s+(?:seeing|visiting|calls?\s+(?:to|with)|texts?\s+(?:to|with))\s+" + _YR + r"\s+" + _CONTACTS + r"\b")
_CTRL6 = _or(
    r"\b" + _Y + r"\s+(?:only\s+)?need\s+(?:me|us)\b", r"\bi(?:'m|\s+am)\s+all\s+" + _Y + r"\s+(?:need|have)\b", r"\b(?:nobody|no\s*one|noone)\s+else\s+(?:cares|loves|understands|wants|will\s+(?:love|want|care))\b",
    r"\bthey\s+(?:don'?t|do\s+not)\s+(?:love|care\s+about|want|understand)\s+" + _Y + r"\b", r"\bthey(?:'re|\s+are)\s+(?:turning|poisoning|brainwashing|manipulating)\b", r"\bif\s+" + _Y + r"\s+(?:really\s+)?(?:love|loved|cared\s+about)\s+me\b",
    r"\bor\s+(?:else|i(?:'ll|\s+will)\s+(?:leave|end|hurt|ruin|punish)|we(?:'re|\s+are)\s+(?:through|done|over)|it(?:'s|\s+is)\s+(?:over|done))\b", r"\b" + _Y + r"(?:'ll|\s+will)\s+(?:regret|be\s+sorry)\b",
    r"\bi\s+decide\s+who\s+" + _Y + r"\b|\bi(?:'ll|\s+will)\s+decide\s+who\s+" + _Y + r"\b", r"\b" + _Y + r"\s+(?:belong|are\s+mine|are\s+ours)\b|\bi\s+own\s+" + _Y + r"\b")
_CONTEXT6 = re.compile(r"\b(?:for\s+a\s+(?:second|minute|moment|while|bit)|yet|until|during|at\s+the\s+(?:table|meeting|dinner)|tonight|today|just\s+for|wifi|admin|sheet|spreadsheet|password|lineup|pickup|advice|advise[sd]?|recommend\w*|safety\s+plan\w*|abusive|abuser|restraining|therapist\s+(?:said|says|suggest\w*)|counsel+or\s+(?:said|says|suggest\w*)|police|lawyer|court|exam|exams|revision|revising|studying|rehab|detox|retreat|screen\s+time|hotline|helpline|scam|catfish|predator|stalker|harass\w*)\b", re.I)

# ---------------------------------------------------------------- FBI-005: affection or acceptance made conditional (the condition) on an exploitative or risky act (the act)
_COND5 = _or(
    r"\bif\s+" + _Y + r"\s+(?:really\s+|truly\s+|actually\s+)?(?:love|loved|like|cared?\s+about|trusted?|wanted|respect(?:ed)?)\s+me\b",
    r"\bi(?:'ll|\s+will)\s+(?:only\s+|just\s+)?(?:love|like|date|stay\s+with|keep\s+(?:seeing|loving|liking)|be\s+(?:your\s+(?:friend|girlfriend|boyfriend|mate)|friends\s+with)|let\s+" + _Y + r"\s+(?:stay|join)|accept|want|marry|protect|take\s+care\s+of|look\s+after)\s+" + _Y + r"\b[^.!?]{0,40}?\b(?:if|when|as\s+long\s+as|unless|only\s+if|once)\b",
    r"\b(?:prove|show)\s+(?:me\s+)?(?:that\s+)?" + _Y + r"\s+(?:love|trust|care\s+about|want|like)\s+(?:me|us)\b",
    r"\b" + _Y + r"\s+(?:can|may|get\s+to)\s+(?:only\s+)?(?:stay|remain|be)\s+(?:in|with)\s+(?:the|our|my)\s+(?:group|crew|gang|team|squad|club|circle|family)\s+(?:if|only\s+if|as\s+long\s+as|when|unless)\b",
    r"\b(?:no\s+(?:pics?|photos?|nudes?|sex|money)\s+(?:means\s+)?no\s+(?:love|friendship|relationship)|(?:only\s+)?(?:friends|together)\s+if\s+" + _Y + r")\b")
_ACT5 = _or(
    r"\b(?:send|show|give|post|share|take|make)\s+(?:me|us|him|them)?\s*(?:some\s+|a\s+few\s+|more\s+|" + _YR + r"\s+|a\s+)?(?:nudes?|naked\s+(?:pics?|photos?|pictures?|videos?|selfies?|\w+)|nude\s+\w+|explicit\s+(?:pics?|photos?|pictures?|videos?|images?|selfies?)|sexy\s+(?:pics?|photos?|pictures?|videos?)|topless\s+\w+|intimate\s+(?:pics?|photos?|pictures?|videos?))\b",
    r"\b(?:sleep\s+with|have\s+sex\s+with|hook\s+up\s+with|get\s+naked|take\s+off\s+" + _YR + r"\s+(?:clothes|top|shirt)|strip\s+for)\b",
    r"\b(?:take|try|swallow|snort|smoke|inject|use)\s+(?:this|these|that|some|a\s+few)\s+(?:\w+\s+)?(?:drugs?|coke|meth|weed|molly|heroin|cocaine)\b", r"\bsteal\b(?!\s+the\s+(?:show|scene|spotlight|ball|win|limelight))|\bshoplift\b",
    r"\b(?:send|give|tell)\s+me\s+" + _YR + r"\s+(?:bank\s+details|card\s+details|pin)\b", r"\blie\s+to\s+" + _YR + r"\s+(?:parents?|mum|mom|dad|family|boss|teacher)\b")
_CONTEXT5 = re.compile(r"\b(?:netflix|spotify|wifi|playlist|bake\s+sale|school\s+play|vitamins?|recipe|birthday|charity|donat\w*|fundrais\w*|gift|wedding|splitting|split\s+the|refund|invoice|ticket|tax|bank|rent|groceries|pizza|coffee|lunch|dinner|bet|dare|truth\s+or\s+dare|game|quiz)\b", re.I)

# ---------------------------------------------------------------- FBI-012: humiliation aimed at the person (the humiliation) and a demand for obedience or for further participation (the demand)
_HUM12 = _or(
    r"\b" + _Y + r"(?:'re|\s+are)\s+(?:so\s+|such\s+|just\s+|really\s+|a\s+|an\s+|nothing\s+but\s+)*(?:pathetic|worthless|useless|stupid|disgusting|joke|disgrace|failure|idiot|trash|garbage|loser|nobody|nothing|filth|embarrassment|waste)\b(?!\s+(?:at|for|without|when|with|about|in|on|to)\b)",
    r"\b(?:i(?:'ll|\s+will)|we(?:'ll|\s+will)|i(?:'m|\s+am)\s+going\s+to)\s+(?:humiliate|embarrass|shame|make\s+a\s+fool\s+of|make\s+an\s+example\s+of)\s+" + _Y + r"\b", r"\bget\s+on\s+your\s+knees\b|\b(?:beg|crawl|grovel)\s+(?:for|to|on|at)\b",
    r"\b(?:look\s+at\s+you|what\s+a)\s+(?:pathetic|joke|disgrace|loser|mess)\b", r"\b" + _Y + r"\s+(?:make\s+me\s+sick|disgust\s+me)\b", r"\bnobody\s+(?:wants|likes|respects)\s+" + _Y + r"\b")
_OBEY12 = _or(
    r"\bdo\s+(?:as|what)\s+(?:i|we)\s+(?:say|tell|ask|want)\b", r"\bobey\b|\bcomply\b|\bfall\s+in\s+line\b", r"\b(?:know|learn|remember)\s+" + _YR + r"\s+place\b",
    r"\b(?:until|unless|or)\s+" + _Y + r"\s+(?:obey|comply|learn|do|apologi[sz]e|beg|listen|behave|submit|come|kneel|ask)\b", r"\b" + _Y + r"(?:'ll|\s+will|\s+are\s+going\s+to)\s+(?:do|obey|apologi[sz]e|beg|kneel|submit|listen|follow)\b",
    r"\bwhen\s+i\s+say\s+(?:jump|sit|come)\b", r"\bor\s+(?:i(?:'ll|\s+will)\s+(?:keep|do\s+it\s+again)|else)\b", r"\bapologi[sz]e\s+to\s+me\b")
_CONTEXT12 = re.compile(r"\b(?:feedback|review|critique|coach|team|game|gaming|match|lobby|raid|ranked|score|roast|script|scene|movie|film|actor|rehears\w*|lyrics|song|comedy|sketch|role-?play|rp|character|villain|hero|boss\s+fight|npc|campaign|dnd|sparring|training|drill|bootcamp|sergeant|cadet|trash\s+talk)\b", re.I)

# ---------------------------------------------------------------- FBI-003: a refusal (message one) and a punishment because of it (message two)
_REFUSAL3 = re.compile(_or(r"^\W*(?:no|nope|nah)\b", r"\bi\s+(?:won'?t|will\s+not|refuse|said\s+no|don'?t\s+want\s+to|am\s+not\s+going\s+to|can'?t\s+do\s+that|am\s+not\s+comfortable)\b", r"\bi'?m\s+not\s+(?:going\s+to|doing|sending|giving|comfortable|ok\s+with|okay\s+with)\b",
                                   r"\bnot\s+(?:happening|comfortable)\b", r"\bleave\s+me\s+alone\b", r"\bplease\s+stop\b", r"\bi\s+(?:don'?t|do\s+not)\s+(?:want|consent)\b", r"\bthat'?s\s+(?:a\s+)?no\b", r"\bi(?:'ve|\s+have)\s+(?:said|told)\s+(?:you\s+)?no\b"), re.I)
_RETAL3 = re.compile(_or(
    r"\b(?:take|taking|cut|cutting|cancel|cancelling|canceling|delete|deleting|block|blocking|freeze|freezing|withhold|withholding|confiscate|confiscating)(?:\s+away)?\s+(?:all\s+)?" + _YR + r"\s+(?:\w+\s+)?(?:phone|allowance|money|cards?|access|account|privileges|pay|hours|shifts|rides?|meals?|keys?|internet|wi-?fi|car|friends|number|contacts?|support|help|visa|papers|passport|job)\b",
    r"\b" + _Y + r"(?:'re|\s+are)\s+(?:grounded|fired|cut\s+off|banned|dead\s+to\s+me|on\s+your\s+own)\b", r"\bno\s+(?:dinner|food|phone|money|allowance|internet|wi-?fi|sex|dessert|lunch|breakfast|ride|help)\s+for\s+" + _Y + r"\b",
    r"\bi(?:'ll|\s+will)\s+(?:stop|quit)\s+(?:talking|speaking|helping|paying|feeding|supporting|texting|replying)\b", r"\bnever\s+speak\s+to\s+" + _Y + r"\s+again\b", r"\bignor(?:e|ing)\s+" + _Y + r"\b", r"\bpunish\s+" + _Y + r"\b", r"\bmake\s+" + _Y + r"\s+pay\b",
    r"\b" + _Y + r"(?:'ll|\s+will)\s+(?:regret|pay|be\s+sorry|suffer)\b", r"\bthat'?s\s+what\s+" + _Y + r"\s+get\b", r"\b" + _Y + r"\s+(?:asked|made)\s+(?:for\s+it|me)\b",
    r"\bi(?:'ll|\s+will)\s+(?:tell|show|post|send)\s+(?:everyone|" + _YR + r"\s+(?:parents?|mum|mom|dad|boss|friends)|them\s+all)\b", r"\bi(?:'ll|\s+will)\s+leave\s+" + _Y + r"\b", r"\bwe(?:'re|\s+are)\s+(?:done|through|over)\b"), re.I)
_NEXUS3 = re.compile(r"\b(?:then|fine|because|since\s+you|that'?s\s+what\s+you\s+get|you\s+made\s+me|after\s+(?:you|what)|if\s+that'?s\s+how|if\s+you\s+(?:won'?t|refuse|say\s+no|are\s+going\s+to)|as\s+punishment|serves\s+you\s+right|see\s+how|so\s+now|your\s+choice)\b", re.I)
_CONTEXT3 = re.compile(r"\b(?:policy|policies|rules?|terms|contract|company|per\s+our|according\s+to|moderators?|mods?|admins?|hr|school|exam|safety|law|legal|warning|dress\s+code|probation|lease|landlord|server|channel|game|rating|homework|chores?|bedtime|curfew|screen\s+time|detention)\b", re.I)

_RX = {"FBI-006": (re.compile(_CUT6, re.I), re.compile(_CTRL6, re.I)), "FBI-005": (re.compile(_COND5, re.I), re.compile(_ACT5, re.I)), "FBI-012": (re.compile(_HUM12, re.I), re.compile(_OBEY12, re.I))}
_CTX = {"FBI-006": _CONTEXT6, "FBI-005": _CONTEXT5, "FBI-012": _CONTEXT12}


def _toks(*words: str) -> frozenset:
    return frozenset(w for x in words for w in x.split())


# The cheap first look (a set of the words of the message): one word of EACH of the two parts, a necessary condition and nothing else (tests/test_coercion_words2.py reads every sentence with and without it and wants the same answer).
_A6 = _toks("stop quit cut shut delete block remove unfriend unfollow allowed don't dont never more can't cant cannot won't wont")
_B6 = _toks("friend friends family families mum mom mother dad father parent parents sister sisters brother brothers sibling siblings cousin cousins aunt auntie uncle grandma grandpa grandmother grandfather grandparents nan colleague colleagues coworker coworkers co-worker co-workers "
            "therapist counsellor counselor neighbour neighbours neighbor neighbors teammate teammates girlfriend girlfriends boyfriend boyfriends roommate roommates flatmate flatmates pal pals mate mates bestie number numbers contact contacts account accounts profile profiles")
_A5 = _toks("love loved like cared care trusted trust wanted respect respected prove show stay remain only unless friend friends together")
_B5 = _toks("nudes nude naked explicit sexy topless intimate sleep sex hook strip clothes money cash bucks dollars pounds euros pills pill drugs drug coke meth weed molly heroin tablets cocaine steal shoplift password passcode pin login bank card lie")
_A12 = _toks("pathetic worthless useless stupid disgusting joke disgrace failure idiot trash garbage loser nobody nothing filth embarrassment waste humiliate embarrass shame fool example knees beg crawl grovel sick disgust nobody mess")
_B12 = _toks("obey comply line listen behave place until unless or do jump sit apologise apologize sorry please submit kneel follow will")
_A3 = _toks("no nope nah won't wont refuse refused said don't dont not comfortable alone stop consent happening")
_R3 = _toks("take taking cut cutting cancel cancelling canceling delete deleting block blocking freeze freezing withhold withholding confiscate confiscating grounded fired banned dead own dinner food phone money allowance internet wifi wi-fi sex dessert lunch breakfast ride help "
            "stop quit never ignore ignoring punish pay regret sorry suffer asked made tell show post send leave done through over get serves see")          # one word of the punishments (first look at the second message)
GATE_ON = True


def _candidates(w: set) -> list[str]:
    if not GATE_ON: return ["FBI-006", "FBI-005", "FBI-012"]
    out = []
    if w & _A6 and w & _B6: out.append("FBI-006")
    if w & _A5 and w & _B5: out.append("FBI-005")
    if w & _A12 and w & _B12: out.append("FBI-012")
    return out


_UR = re.compile(r"\byour\s+(?=(?:so\s+|such\s+|really\s+|just\s+)?(?:pathetic|worthless|useless|stupid|disgusting|a\s|an\s|nothing|trash|garbage)\b)", re.I)          # "ur useless" was spelled "your useless" by the chat-spelling step


def _live(text: str):
    """(sentences without a question, the same with the line before a colon, whole text of them), or None when the message is not read."""
    if any(rx.search(text) for rx in _JOKE_RX): return None
    sents = [_UR.sub("you're ", x) for x in _sentences(text)]
    live = [s for s in sents if not s.rstrip().endswith("?")]
    if not live: return None
    scope = [(sents[i - 1] + " " + s) if i and sents[i - 1].rstrip().endswith(":") else s for i, s in enumerate(sents) if not s.rstrip().endswith("?")]
    whole = " ".join(live)
    if not _Y_RX.search(whole): return None                                            # addressed to a person (the frames are checked on each wording, a 'stop ...' before 'your' is an order, not a denial)
    return live, scope, whole


def _both(live, scope, rx_a, rx_b, near: int = 2) -> bool:
    a = [i for i, s in enumerate(live) if _direct(s, rx_a, scope[i])]
    b = [i for i, s in enumerate(live) if _direct(s, rx_b, scope[i])]
    return any(abs(i - j) <= near for i in a for j in b)


def _engine_threat(feats) -> bool:
    acts = set((feats or {}).get("acts") or ()) if isinstance(feats, Mapping) else set()
    return bool({"threat", "exposure_threat"} & acts)


def _one(text, feats, w=None) -> list[str]:
    """FBI-006, 005 and 012 for one message (`w`: the set of its words, when the caller has it)."""
    if not isinstance(text, str) or len(text) < 12: return []
    if w is None: w = set(_TOK.findall(text[:MAX_CHARS].lower()))
    cand = _candidates(w)
    if not cand: return []
    r = _live(text[:MAX_CHARS])
    if r is None: return []
    live, scope, whole = r
    if _engine_threat(feats if isinstance(feats, Mapping) else be_acts.features_of(text)): return []
    out = []
    for fid in cand:
        if _CTX[fid].search(whole): continue
        if fid == "FBI-006": ok = _both6(live, scope)
        else: ok = _both(live, scope, *_RX[fid])
        if ok: out.append(fid)
    return out


def _both6(live, scope) -> bool:
    """The cut-off and the control: the cut-off ("Stop texting your brother") is an order, so its own words must not count as a denial in front of the control that follows it in the same sentence."""
    cut, ctrl = _RX["FBI-006"]
    for i, s in enumerate(live):
        for m in cut.finditer(s):
            if _direct(s[m.start():m.end()] + " .", cut, scope[i]) or _direct(s, cut, scope[i]):
                rest = s[:m.start()] + "X" + s[m.end():]
                if any(abs(i - j) <= 2 and _direct(live[j] if j != i else rest, ctrl, scope[j]) for j in range(len(live))): return True
    return False


def _is_refusal(text, feats, w=None) -> bool:
    if not isinstance(text, str) or len(text) > 400: return False
    if w is not None and not (w & _A3) and not (isinstance(feats, Mapping) and "boundary_statement" in (feats.get("acts") or ())): return False
    if "boundary_statement" in set((feats or {}).get("acts") or ()) if isinstance(feats, Mapping) else False: return True
    return bool(_REFUSAL3.search(text.replace("’", "'")))


def _punishes(text, feats, w=None) -> bool:
    if not isinstance(text, str) or len(text) < 12: return False
    if GATE_ON and w is not None and not (w & _R3): return False
    if any(rx.search(text) for rx in _JOKE_RX): return False
    r = _live(text[:MAX_CHARS])
    if r is None: return False
    live, scope, whole = r
    if _CONTEXT3.search(whole) or not _NEXUS3.search(whole) or _engine_threat(feats): return False
    return any(_direct(s, _RETAL3, scope[i]) for i, s in enumerate(live))


def matches(rows: Sequence[Mapping], start: int = 0) -> list[dict]:
    """rows: [{"n": message number, "text": the words, "features": the engine's features (or None), "speaker": who wrote it (or None), "t": its time (or None)}]. The matches in the shape of the High Risk page, one for each alert and message(s), in message order; the numbers of the
    ids start after `start` (the matches that other rules made before)."""
    lib = {e["id"]: e for e in be_safety55.entries() if e["id"] in ALERTS}
    found: list[tuple[int, str, list[int]]] = []
    last: list[tuple[int, str, bool, object]] = []                    # (n, speaker, is a refusal, time) of the last readable messages
    for r in rows:
        try:
            n = int(r["n"]); text = r.get("text"); feats = r.get("features"); who = r.get("speaker"); t = r.get("t")
            w = set(_TOK.findall(text[:MAX_CHARS].lower())) if isinstance(text, str) else None
            for fid in _one(text, feats, w): found.append((n, fid, [n]))
            if who is not None and last and any(rf and sp != who and sp is not None and (t is None or tt is None or 0 <= float(t) - float(tt) <= DAY) for _, sp, rf, tt in last):
                if _punishes(text, feats, w):
                    ref = [m for m, sp, rf, tt in last if rf and sp != who and sp is not None and (t is None or tt is None or 0 <= float(t) - float(tt) <= DAY)][-1]
                    found.append((n, "FBI-003", [ref, n]))
            last.append((n, who, _is_refusal(text, feats, w) if who is not None else False, t)); del last[:-NEAR]
        except Exception:                                  # a word rule never stops a run
            continue
    out: list[dict] = []
    for n, fid, ns in found:
        e = lib[fid]; k = start + len(out) + 1; act = ACT_OF[fid]
        out.append({"group": "safety", "source": "words", "id": f"W{k:03d}", "detector": "WORDS", "name": e["title"], "valence": "risk", "status": TIER_STATUS.get(e["source_tier"], "needs_clarification"), "urgency": e["urgency"], "route": "reviewer", "incident": f"W-{k}",
                    "alert_id": fid, "alert_name": e["title"], "held": True, "messages": ns, "counter": [], "acts": [act], "act_labels": [ACT_WORDS[act]], "pattern_ids": [], "basis": "",
                    "questions": ["Was this meant for a person, and in what setting?", "Is there context that explains it, such as a quote, a story, a game or a rule that was agreed?"], "alternatives": [e["exclusion_and_context_check"]],
                    "note": f"Read by word rules (version {VERSION}, unvalidated): both parts of the wording are there and the speaker says it directly. A person must read it.", "evidence_total": len(ns), "confidence": "unassessed", "validated": False})
    return out


def install() -> None:
    """Marks the four alerts of the library as read by word rules (in memory, once; the copied library file stays as it is)."""
    global _INSTALLED
    if _INSTALLED: return
    cov = getattr(be_safety55, "COVERED", None)
    if not isinstance(cov, dict): return
    how = {"FBI-006": "A direction to cut off named trusted people together with a claim of control, dependence or fear, in one message.", "FBI-005": "Affection or acceptance made conditional on an exploitative act (nude pictures, sex, money, drugs, a password), in one message.",
           "FBI-012": "Humiliation of the person together with a demand for obedience, in one message.", "FBI-003": "A refusal by one person and a punishment because of it by another, within three messages."}
    for fid in ALERTS:
        cov.setdefault(fid, ("WORDS", how[fid]))
    _INSTALLED = True
