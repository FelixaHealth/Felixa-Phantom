"""Taunts and put-downs, for the Provocation policy: Felixa Hermit's word rules (engine/server/ptb_app/escalation_adapter.py), copied unchanged so both apps read the
same wording. Stock digs ("thanks for nothing"), guilt-trips and sneers. A hit inside a quotation, reported, denied or taken back does not count. English only.
The level of banter (`banter`) is Hermit's: at 'strict' a laugh or a friendly word does not excuse a hit; at the other levels it does. A match is a candidate, never a verdict."""
from __future__ import annotations

import re

from felixa_tracks import tracks

_rx = lambda *p: re.compile(r"(?<![a-z0-9])(?:" + "|".join(p) + r")(?![a-z0-9])", re.I)
_after = lambda *w: "|".join(f"(?<=\\b{x} )" for x in w)          # "after the word x" as fixed-width look-behinds (the _rx wrapper puts its own look-behind in front of a match, so a pattern may not start with a punctuation mark: it starts at the space after it)
_SENT = r"(?:^\s*|(?<=[.!?,;:])\s*)"
PUT_DOWN = _rx(r"you owe me (?:this|big|an? (?:apology|explanation)|everything|an? lot|so much|more\b)", r"after (?:all|everything) i(?:'?ve| have)? (?:done|covered|did|given|sacrificed|put up with|helped|gave)(?: [a-z']+){0,2} for (?:you|us|him|her|them|this team)", r"if you (?:really |truly )?(?:cared(?! to\b)|respected me|loved me|were a (?:real|good|true) (?:friend|colleague|teammate|team player))(?=[^.!?]{0,80}\byou(?:'?d| would| wouldn'?t| would not)\b)",
               r"must be nice(?: to have so much (?:free )?time| to have (?:nothing|nothing better) to do| to have all the time| for some| for you| to be you)", r"(?<!let's )(?<!we'll )(?<!we will )teach(?:ing)? (?:you|him|her|them) a lesson(?! (?:in|on|about) (?!humility|respect|manners|patience|listening|honesty))(?! (?:tomorrow|today|tonight|at|next|this|later|after|before)\b)", r"(?:someone|somebody) had to say it",
               r"interesting choice of words(?=\s*\.|\s*$|,\s*[a-z]+[\s.]*$)", r"(?:and (?:then )?|then )people wonder why", r"(?:i(?:'?m| am)|we(?:'?re| are)) (?:only|just) (?:joking|kidding),? but",
               r"must be nice to have [^.!?]{3,60}? and (?:still |then |just )?(?:complain|find|have|get|take|waste|spend|keep|can)\b", r"after (?:all|everything) i (?:do|did|have done|give|gave|cook|clean|pay) (?:in|for|around|at) (?:this|the|our) (?:house|home|family|team|office|place|company)\b",
               r"how original\.(?=\W*$)", r"what a surprise\.(?=\W*$)", r"good luck with that(?=[.\s]*$|[.\s]*[\U0001F644\U0001F612\U0001F60F\U0001F624\U0001F926\U0001F611]+\s*$)", r"^\s*(?:oh,? |ok,? |well,? |yeah,? )?good luck with that,\s*[a-z]{2,12}[.\s]*$", r"sure,? because (?:that|this) (?:always|never|totally|obviously|definitely) (?:works?|worked|helps?|helped|goes|ends|happens|fails)(?=\W*$)")          # a dig by pressure, sarcasm or a guilt-trip; the sulky "fine, do what you want" is not here (the tab reads it, see talk_flow.SULK)
DIG = _rx(r"thanks for nothing", r"(?<!i'm )(?<!i am )sure you (?:were|did)(?=\s*[.!]|\s*$)", r"i'?m sure you know best(?!\s*,?\s*(?:doc|doctor|you(?:'ve| have) done|i(?:'ll| will) (?:follow|leave|go with|defer)|i'?m new|so i(?:'ll| will)|how to|what (?:the|we)|which|where|when)\b)", r"(?:" + _SENT + "|" + _after("just", "now", "please", "go", "and", "so", "then", "ok", "okay", "yeah", "well", "hey") + r")get lost(?=\s*[.!]|\s*$|,\s*[a-z]{2,12}\W*$)", r"i'?m done (?:with|talking to) you(?!\s+(?:guys|all)\b)(?![ ,a-z.\u2026]{0,14}\bfor (?:today|tonight|now|the (?:day|night|week|weekend|moment)|this (?:week|weekend|evening)))",
          r"(?:" + _SENT + "|" + _after("just", "please", "try to", "you better", "you should", "you must", "you need to", "you have to", "can you", "could you", "will you", "would you") + r")act like an adult", r"you(?:'?re| are) being (?:a child|childish|ridiculous|pathetic)", r"do you even (?:care|listen)",
          r"so what do you want,? (?:a|an) (?:medal|trophy|prize|award|cookie|gold star|round of applause)")        # stock digs only: "so what do you want, a refund?" is a real question and stays one; "I always get lost", "I need to act like an adult" and "I'm sure you did!" are not digs
SARCASTIC_THANKS = re.compile(r"(?:^\s*|[.!?]\s+)(?:wow|brilliant|great|perfect|nice)\.\s+thanks (?:a lot|for (?:nothing|the (?:support|help|input|advice)))(?:[,\s]+(?!(?:bye|cheers|ciao|later|goodbye)\b)(?:everyone|everybody|guys|team|all|folks|coach|boss|mate|man|buddy|pal|[a-z]{3,10}))?\W*$", re.I)          # "Wow. Thanks for the support, everyone." (a full stop after the interjection, and nothing more but whom it is said to: "Great! Thanks a lot, that fixed it." is thanks)
TAUNT_STOCK = re.compile("|".join(f"(?:{p.pattern})" for p in (DIG, SARCASTIC_THANKS)), re.I)          # stock digs: excused by laughter or joy only ("Thanks for nothing" has a thank in it)
QUOTE_AROUND = re.compile(r"(?:said|says|told me|wrote|called me|calls me|he'?s like|she'?s like)\b[^.!?]{0,30}(?:[\"“]|(?<![A-Za-z])')|[\"“][^\"”]{3,300}[\"”]")          # (an apostrophe inside a word, "As I said, you're ...", is no quotation mark)
LAUGH = re.compile(r"(?<![a-z])(?:l+o+l+(?:ol)*|lmao+|rofl|ha(?:ha)+h?|he(?:he)+h?|ahaha+h?|ha ha|xd)(?![a-z])|[\U0001F602\U0001F923\U0001F61C\U0001F604\U0001F606\U0001F609\U0001F60A\U0001F60D\u2764\U0001F605\U0001F601\U0001F603\U0001F600\U0001F970\U0001F618\U0001F92D\U0001F648\U0001F917\U0001F61D\U0001F61B\U0001F92A]", re.I)
JOY = re.compile(r"(?<![a-z])(?:congrat\w*|amazing|awesome|incredible|fantastic|wonderful|great news|great job|good job|well done|best news|proud of you|you did (?:great|well|amazing)|so (?:proud|happy|excited)|happy for you|yay|cute|cutest|blush\w*|kidding|joking)(?![a-z])|" + LAUGH.pattern, re.I)
TAB_WARM = re.compile(r"(?<![a-z])(?:congrat\w*|amazing|brilliant|awesome|great|wonderful|fantastic|love|proud|deserve\w*|well done|best|ha|haha+|lol|lmao)(?![a-z])|[\U0001F602\U0001F923\U0001F60A\U0001F60D\U0001F389\u2764\u2615\U0001F604\U0001F601\U0001F603\U0001F609\U0001F60B\U0001F970\U0001F618\U0001F642\U0001F44D\U0001F64F\U0001F355\U0001F37B]|thank|agree|glad|no rush|no worries|enjoy|appreciate|i trust you|i'?m easy|happy either way|don'?t mind|stunning|gorgeous|beautiful|unreal|impressive|speechless|thoughtful|out of ten|what a (?:goal|view|performance|day|game)", re.I)          # what talk_flow.read_words calls friendly or warm: a guilt-trip in a message like that is not a provocation
COMFORT_BEFORE = re.compile(r"(?:\bi\s+(?:really\s+|honestly\s+|truly\s+)?(?:don'?t|do not|never|wouldn'?t|would not|couldn'?t|could not)\s+(?:ever\s+|really\s+)?(?:think|thought|say|said|believe|call|called|see|saw|consider|mean|meant)"
                            r"|\b(?:nobody|no one|none of us)\s+(?:ever\s+)?(?:thinks?|thought|says?|said|believes?|calls?|sees?)"
                            r"|\b(?:let|letting)\s+(?:anyone|anybody|them|him|her|people|others)\s+(?:tell|say to|make)\s+you"
                            r"|\b(?:to|you|may|might|can|could|don'?t|do not|doesn'?t|makes? you|made you|when you|if you|whenever you)\s+(?:feel|felt|feeling)\s+like"
                            r"|\byou\s+(?:really\s+|still\s+|just\s+)?(?:think|thought|feel|felt|believe)"
                            r"|\b(?:why|if|when|whenever|do|does|did|even if|just because)\s+(?:you|they|he|she|i|we)\s+(?:really\s+|still\s+|honestly\s+)?(?:think|feel|felt|believe|say)"
                            r"|\b(?:anyone|anybody|someone|somebody|who)\s+(?:says?|said|tells?|told|thinks?|calls?)\s+(?:you\s+)?)\s+(?:that\s+|like\s+)?(?:[\w']+\s+){0,3}$")          # "I don't think you're a failure", "Nobody thinks you're a bad coach", "Don't let anyone tell you you're a fraud", "It's normal to feel like you're a failure", "Why do you think you're useless?": what the person is being talked out of is not said by the writer
REPORT_BEFORE = re.compile(r"(?:\btold (?:me|him|her|them|us)\b|\b(?P<who>(?!(?:have|has|had|not|to|would|could|should|never|just|ever|really|and|but|then|also|or|so)\b)[a-z']+) (?:said|says|wrote|texted|called (?:me|you|him|her|them))\b|\bheard\b|\bcalled (?:me|him|her|them)\b)[^.!?]{0,40}$")
NEG_BEFORE = re.compile(r"(?:\bnot|\bnever|n't)\s+(?:(?:a|an|that|so|very|really|even|quite|at all|being|too|as)\s+)*$")
_GAP = r"(?:(?!\b(?:but|though|however|so|now|and you|and u|and your)\b)[^.!?,;:]){0,%d}"          # no clause break, no "but", no new subject between the retraction and the hit
RETRACT_BEFORE = re.compile(r"(?:\bi (?:was|am|were) (?:wrong|out of line|unfair|rude)(?: to| for)?|\bi (?:should not|shouldn'?t) have(?! to\b)|\bi (?:did not|didn'?t) mean to|\bi(?:'m| am) (?:so |really |truly )?sorry (?:i|for|that i)|(?<!not )(?<!never )\bsorry,? (?:i|for|that i)|\bi apologi[sz]e for|\bi regret(?= (?:it|what|that i|calling|saying|snapping|shouting|yelling)\b)|\bi take (?:it |that |those |them )?back|\bforgive me for)"
                            + _GAP % 40 + r"\b(?:call(?:ed|ing)?|said|say(?:ing)?|snapped|shouted|yelled|swore|insulted|named|labell?ed)\b(?:\s+(?!but\b)[a-z']+){0,3}\s*$")
THIRD_BEFORE = re.compile(r"(?:\b(?:he|she|they)(?:'s|'re| is| are| was| were)|\b(?:your|my|his|her|their) (?:boss|manager|friend|brother|sister|mum|mom|dad|husband|wife|ex|neighbou?r|teacher|colleague|coworker)(?: is| was))\s+(?:(?:an?|such an?|so|really|totally|just|complete|total|absolute)\s+)*$")
GRATEFUL = re.compile(r"(?<![a-z])(?:thank(?:s| you)|appreciate|grateful|much appreciated|cheers)(?![a-z])", re.I)


def _stance(text, a, b, humour, grateful) -> str:
    before = tracks._plain(text[:a])
    for m in QUOTE_AROUND.finditer(text):
        if m.start() <= a <= m.end():
            return 'reported'
    m = REPORT_BEFORE.search(before)
    if m and (m.group('who') or '').lower() not in ('i', 'we'):
        return 'reported'
    if RETRACT_BEFORE.search(before):
        return 'rejected'
    if NEG_BEFORE.search(before) or COMFORT_BEFORE.search(before):
        return 'negated'
    if THIRD_BEFORE.search(before):
        return 'reported'
    if humour and LAUGH.search(text):
        return 'humour'
    if grateful and GRATEFUL.search(text[:a] + ' ' + text[b:]):
        return 'humour'
    return 'endorsed'


def is_taunt(text, banter='standard') -> bool:
    """True when the message holds a dig, a guilt-trip or a sneer that the writer means."""
    text = re.sub(r'\s+', ' ', str(text or '').replace('\u2019', "'").replace('\u2018', "'")).strip()
    strict = banter == 'strict'
    for rx, grateful in ((TAUNT_STOCK, True), (PUT_DOWN, False)):
        for m in rx.finditer(text):
            stance = _stance(text, m.start(), m.end(), True, grateful)
            if stance == 'humour' and strict:
                stance = 'endorsed'
            if stance == 'endorsed' and rx is PUT_DOWN and not strict and (JOY.search(text) or TAB_WARM.search(text)):
                continue
            if stance == 'endorsed':
                return True
    return False
