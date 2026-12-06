"""The 12 lexical indicators of the Unified Organizational Diagnostic Engine (from the Felixa Analytics Implementation Package, engine prototype v0.1).

A signal is a LITERAL SIGNAL: explicit wording that is observable in one message and has low specificity ("who owns this?" can be a helpful question).
It is the first of four levels (literal signal, evidence event, candidate pattern, reviewed finding). It is never a verdict about a person or a pattern.

What this module adds to the prototype: quoted and reported speech and negation are ignored for the rules that could otherwise misread them (a quoted insult is not an insult,
"don't tell anyone" in a rule that forbids it is not secrecy), and every rule carries its own version, its plain-language limits, the registry entries it relates to
(navigation only) and `validated: False`. The text is read once, when a message is ingested; only the signal ids are kept, never the words."""
from __future__ import annotations
import re

RULES_VERSION = "0.2.0-lexical-unvalidated"

# id, module, regex, what it shows, limit (why it can mislead), related registry entries (navigation, never a detection), needs the quote/negation guard
RULES = [
    ("goal_uncertainty", "effectiveness", r"\b(?:what (?:is|are) (?:the )?(?:goal|priority)|which priority|unclear (?:goal|priority)|different priorities)\b",
     "Coordination: the goal or priorities are questioned", "A good question about priorities can also be healthy clarification.", ["E01-P01", "E01-P02"], False),
    ("role_ambiguity", "effectiveness", r"\b(?:who (?:owns|is responsible)|unclear (?:who|owner|responsibility)|whose responsibility|the owner is unclear)\b",
     "Ownership or decision rights are questioned", "Asking who owns something is often constructive and does not mean roles have failed.", ["E02-P01", "E02-P05", "L02-P01"], False),
    ("decision_latency", "effectiveness", r"\b(?:still waiting (?:for|on) (?:a |the )?(?:decision|approval)|no decision yet|need a decision)\b",
     "A decision is described as pending", "A pending decision may depend on a regulator, vendor or approval chain outside the group.", ["E04-P01", "E02-P05", "L02-P01"], False),
    ("missing_followthrough", "trust", r"\b(?:still (?:haven.t|have not) received|not been (?:paid|done|completed)|overdue|missed (?:the )?deadline|wasn.t delivered)\b",
     "A gap between an expectation and an outcome is described", "It does not show that anyone accepted a commitment, or that the delay was avoidable.", ["T01-P02", "T01-P05"], False),
    ("transparency_clarification", "trust", r"\b(?:please clarify|could you (?:please )?clarify|what are the next steps|put (?:this|it) in writing)\b",
     "A request for specifics or transparency", "Usually a constructive request.", ["T02-P05", "E08-P07"], False),
    ("constructive_repair", "conflict", r"\b(?:i apologi[sz]e|sorry about that|thank you for clarifying|let.s clarify|i understand your concern)\b",
     "Clarification or repair is offered", "Repair language is not proof that the issue was resolved.", ["E08-P07", "T06-P05"], False),
    ("hostile_expression", "conflict", r"\b(?:you are an idiot|shut up|you.re incompetent|you are useless)\b|\byou(?:.re| are) (?:(?:such|so|really|a|an) ){0,2}(?:idiot|moron|imbecile|loser|waste of space|nobody|pathetic|worthless|useless|stupid|incompetent|disgusting|a disgrace|nothing)\b|(?:^|[.!?]\s+)(?:pathetic|worthless|useless|disgusting)\s*[.!]?(?=\s|$)",
     "Explicit personal hostility", "Quoted, reported or negated phrases are ignored; banter between friends can still match.", ["F06-P01"], True),
    ("boundary_pressure", "influence", r"\b(?:you owe me|if you (?:really )?cared|no is not an option|you have no choice)\b",
     "Possible guilt or boundary pressure", "One phrase does not show intent or repeated pressure; ordinary persuasion and praise are not pressure.", ["M04-P01"], True),
    ("insider_alliance", "influence", r"\b(?:just between you and me|don.t tell anyone|keep this between us)\b",
     "Confidentiality or exclusive-information wording", "Confidentiality is often proper (personnel, legal, surprise events). It is not secrecy or isolation by itself.", ["M06-P05"], True),
    ("direction_clarity", "leadership", r"\b(?:our priority is|the decision is|the next step is|the owner is)\b",
     "Explicit direction or ownership is stated", "Stating a direction does not show it was understood or carried out.", ["L01-P07", "L02-P06", "E02-P06"], False),
    ("dissent_invitation", "leadership", r"\b(?:what do you think|any concerns|please challenge|other perspectives)\b",
     "An invitation to speak up", "An invitation does not show that dissent was welcomed when it came.", ["L05-P07"], False),
    ("resource_constraint", "effectiveness", r"\b(?:insufficient (?:budget|resources|staff)|lack of funding|technical blocker|vendor delay|capacity constraint|waiting (?:for|on) (?:the )?(?:regulator|vendor|supplier|legal|procurement)|third[- ]party (?:delay|dependency))\b",
     "A resource or external constraint is named", "It may be a cause, an excuse or both; it needs process and outcome data.", ["E03-P01", "E03-P06"], False),
]
BY_ID = {r[0]: r for r in RULES}
_COMPILED = [(r[0], re.compile(r[2], re.I), r[6]) for r in RULES]
PROTECTIVE = {"transparency_clarification", "constructive_repair", "direction_clarity", "dissent_invitation"}
CONTEXT = {"resource_constraint"}
_QUOTED = re.compile(r"[\"“”‘’'`][^\"“”`]{3,200}?[\"“”‘’'`]")
_NEGATION = re.compile(r"\b(?:don.?t|do not|never|stop|won.?t|no one (?:should|will|may)|not (?:to )?|please don.?t|rule[s]?:?|policy:?)\s+(?:\w+\s+){0,3}$", re.I)
_REPORTED = re.compile(r"\b(?:he|she|they|someone|people|you|i) (?:said|says|wrote|called|told|texted)\b[^.?!]{0,40}$", re.I)


def _guard(text: str, pattern: re.Pattern) -> bool:
    """True when a match survives the quote, negation and reported-speech checks (so a quoted insult or a 'don't say' instruction is not counted)."""
    plain = _QUOTED.sub(" ", text)
    for m in pattern.finditer(plain):
        before = plain[max(0, m.start() - 48):m.start()]
        if _NEGATION.search(before) or _REPORTED.search(before):
            continue
        return True
    return False


def signals_in(text: str | None) -> list[str]:
    """The ids of the literal signals in one message, in rule order. The text is not kept."""
    if not text or not text.strip():
        return []
    out = []
    for rid, rx, guarded in _COMPILED:
        if (_guard(text, rx) if guarded else rx.search(text)):
            out.append(rid)
    return out


def describe(rid: str) -> dict:
    r = BY_ID[rid]
    from . import org_links
    areas = sorted({a for pid in r[5] for a in org_links.areas_of_pattern(pid)})
    return {"id": rid, "module": r[1], "shows": r[3], "limit": r[4], "related_entries": r[5], "questionnaire_areas": areas, "protective": rid in PROTECTIVE, "context": rid in CONTEXT, "validated": False, "rules_version": RULES_VERSION}
