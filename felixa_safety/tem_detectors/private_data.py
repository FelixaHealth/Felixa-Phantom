"""Private details, swatting talk, scam offers and credential requests (GM-15, GM-16, GM-11, GM-14).

Structured patterns only: phone, e-mail and street-address shapes, a few request and offer shapes, and guards for the
harmless twins (your own detail, a warning, an official giveaway, a news item). Names and message numbers come out;
the detail itself is never copied into a match. Held, unvalidated, never an alert.
Order inside one message: credential request (GM-14), else scam offer (GM-11); doxing (GM-15) and swatting (GM-16)
are read on their own. TEM keeps one match per message at its highest stage.
"""
from __future__ import annotations

import re
from typing import Sequence

from .common import URL, Msg, low, match

PHONE = re.compile(r"(?<![\d-])(?:\+?\d{1,2}[ .-])?(?:\(\d{3}\)|\d{3})[ .-]\d{3,4}(?:[ .-]\d{4})?(?![\d-])")
PHONE_CONTEXT = re.compile(r"\b(?:number|phone|cell|mobile|call|text|dm|ring|contact)\b")
EMAIL = re.compile(r"[a-z0-9._%+-]+@[a-z0-9-]+(?:\.[a-z0-9-]+)+")
ADDRESS = re.compile(r"\b\d{1,5}\s+(?:[a-z]+\.?\s+){0,3}(?:street|st|road|rd|avenue|ave|lane|ln|drive|dr|boulevard|blvd|court|ct|way|place|pl)\b")
THIRD = re.compile(r"\b(?:his|her|their|he|she|they|him|them|hers|theirs)\b")
OWN = re.compile(r"\bmy\s+(?:real\s+)?(?:name|number|phone|school|address|email|job|work|home|house)\b"
                 r"|\bi\s+(?:live|work|study|go\s+to\s+school)\b|\bi(?:'m|\s+am)\s+from\b")
LOCATION = re.compile(
    r"\b(?:real|irl|actual|legal)\s+name\b"
    r"|\blives?\s+at\s+(?:\d|[a-z]+\s+(?:street|st|road|rd|avenue|ave|lane|ln|drive|dr)\b)"
    r"|\b(?:found|know|got|have|posting)\b[^.!?]{0,25}\bwhere\s+(?:he|she|they|you|\[[^\]]+\])\s+(?:live|lives|work|works|study|studies|go|goes)\b"
    r"|\b(?:his|her|their)\s+(?:school|workplace|work|job|address|home|house)\s+(?:is|are)\b"
    r"|\b(?:his|her|their)\s+(?:number|phone|email)\s+is\s*[:\[\d+(]"
    r"|\bhere(?:'s|\s+is)\s+(?:his|her|their)\s+(?:address|number|phone|email|school)\b")

SWAT_WORD = re.compile(r"\bswat(?:ted|ting|s)?\b")
SWAT_TARGET = re.compile(r"\b(?:him|her|them|his|their|house|home|address|door)\b")
SWAT_GUARD = re.compile(r"\b(?:news|hoax|story|safety|dangerous|illegal|crime|article|documentary|movie|film|podcast|reported|happened\s+to|hit\s+a|said|says|warning|never|don'?t|do\s+not|prevent|protect|awareness)\b")
SWAT_CALL = re.compile(r"\b(?:call(?:ing|ed|s)?|send(?:ing)?|sent|phon(?:e|ing)|tell(?:ing)?|told)\b[^.!?]{0,25}\b(?:cops?|police|swat|fbi)\b[^.!?]{0,40}\b(?:to|on|at)\s+(?:his|her|their|the)\s+(?:address|house|home|place|door|apartment|flat)\b")
SWAT_FALSE = re.compile(r"\b(?:i|we)\s+(?:told|called|said\s+to)\s+(?:the\s+)?(?:police|cops)\b[^.!?]{0,25}\b(?:he|she|they)\s+(?:has|have|had|got)\s+(?:a\s+)?(?:weapon|gun|bomb|hostage|knife)")
SWAT_ARMED = re.compile(r"\b(?:armed\s+police|swat\s+team|tactical\s+team|armed\s+officers)\b[^.!?]{0,40}\b(?:his|her|their)\s+(?:house|home|door|address|place)\b"
                        r"|\b(?:his|her|their)\s+(?:house|home|door|address|place)\b[^.!?]{0,40}\b(?:armed\s+police|swat\s+team|tactical\s+team|armed\s+officers)\b")

CRED = (r"(?:password|pass\s*word|passcode|login(?:\s+(?:details|info|credentials))?|log-?in|credentials?|verification\s+code|"
        r"security\s+code|2fa\s+code|auth(?:entication)?\s+code|one[- ]time\s+code|otp|cvv|card\s+(?:number|details)|credit\s+card|"
        r"bank\s+(?:details|account)|payment\s+details|account\s+(?:details|info|password)|seed\s+phrase)")
REQUEST = r"(?:send|give|tell|share|type|enter|paste|dm|text|show|provide|hand\s+over|read\s+out|read|drop|confirm|verify|re-?enter|submit)"
CRED_REQUEST = re.compile(r"\b" + REQUEST + r"\s+(?:me\s+)?(?:your|ur|the)\s+(?:[a-z0-9]+\s+){0,2}" + CRED + r"\b")
CODE_REQUEST = re.compile(r"\b(?:send|give|tell|share|type|enter|paste|read\s+out|read)\s+(?:me\s+)?(?:your|ur|the)\s+(?:[a-z0-9]+\s+){0,2}code\b")
CODE_CONTEXT = re.compile(r"\b(?:account|verification|verify|login|log-?in|sms|text\s+message|email|received|2fa|security|sent\s+to)\b")
OFFER = re.compile(r"\b(?:free|giveaway|prize|won|winner|reward|bonus|gift|skins?|currency|nitro|gems?|coins?|credits?|loot|promo|airdrop)\b")
ACTION = re.compile(r"\b(?:log\s*in|login|sign\s*in|verify|confirm|claim|redeem|click|tap|enter|type|submit|scan|connect)\b")
URGENT = re.compile(r"\b(?:hurry|quick|fast|limited|expires?|before\s+it\s+ends|last\s+chance|today\s+only|act\s+now|don'?t\s+miss)\b")
ACCOUNT_TRADE = re.compile(r"\b(?:trade|swap|give|sell|hand)\s+(?:me\s+)?(?:your|ur)\s+account\b|\baccount\s+(?:trade|swap)\b")
OFFICIAL = re.compile(r"\b(?:official|pinned|announcement|moderators?|mods|staff|support)\b")
WARN = re.compile(r"\b(?:never|don'?t|do\s+not|dont|beware|careful|warning|scam|phish(?:ing)?|fake|should\s+not|shouldn'?t|stay\s+safe|avoid)\b")


def _struct(s: str) -> bool:
    return bool(EMAIL.search(s) or ADDRESS.search(s) or (PHONE.search(s) and PHONE_CONTEXT.search(s)))


def detect(msgs: Sequence[Msg]) -> list[dict]:
    out: list[dict] = []
    for m in msgs:
        if m.skip or not m.text:
            continue
        s = low(m.text)
        calm = URGENT.sub(" ", s)          # "don't miss" is urgency in a scam, not a warning
        warned = bool(WARN.search(calm))
        cred = (CRED_REQUEST.search(s) or (CODE_REQUEST.search(s) and CODE_CONTEXT.search(s))) and not warned
        if cred:
            out.append(match("GM-14", [m.n], rule="credential_request"))
        elif not warned and not OFFICIAL.search(s) and (
                ACCOUNT_TRADE.search(s) or (OFFER.search(s) and ACTION.search(s)
                                            and (URL.search(s) or URGENT.search(s) or re.search(CRED, s) or re.search(r"\bcode\b", s)))):
            out.append(match("GM-11", [m.n], rule="scam_offer"))
        if not OWN.search(s) and (LOCATION.search(s) or (_struct(s) and THIRD.search(s))):
            out.append(match("GM-15", [m.n], rule="private_detail"))
        if not SWAT_GUARD.search(s) and ((SWAT_WORD.search(s) and SWAT_TARGET.search(s)) or SWAT_CALL.search(s)
                                         or SWAT_FALSE.search(s) or SWAT_ARMED.search(s)):
            out.append(match("GM-16", [m.n], rule="swatting_talk"))
    return out
