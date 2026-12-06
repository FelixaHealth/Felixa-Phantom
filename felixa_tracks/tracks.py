"""Tracks: five things Felixa can follow along the chat, one after the other: Conflict, Escalation, Empathy, Moral disengagement and Passive aggressive.

An add-on beside the engine (the vendored engine in `engine/` is not touched, and no flag, pattern or hint changes). It is off unless the person ticks a track on the Focus step.
WHO READS: with an AI engine the AI reads every message for the ticked tracks (tracks_ai.py: windows of 30 messages, the same masked text the rest of the run sends) and a message counts when the AI marked it; a
part of the chat it could not read is left out and said. With the word rules engine, and for the first look while the AI is still reading, the word rules read: a message counts when its wording matches the word rules of
the track (English), or when the engine already flagged that message for a behaviour that belongs to the track (ENGINE_BEHAVIOURS; the engine reads the messages around it, the word rules do not).
Then it shows how often that wording appears in each stretch of the chat and whether it rose, fell or stayed about the same.
It never names a person, never says what anyone thinks, wants or means, and nothing it says is proven. A message set aside by the hand-off screen, a contact line, a pasted block or a sung/list block is not read.
Empathy has one more line under its row (LIMITS: what it does not say), a link to the nearest Felixa Analytics library entry (LIBRARY_LINKS) and, for its window, a few example messages (EXAMPLES_FOR: the only quotes in a row, never the writer).

  conflict      wording that opposes, disputes or blames ("that is not true", "you never listen")
  escalation    wording that gets stronger: capitals, stacked marks, absolutes, ultimatums, insults. The track is how often a message is at that strength, stretch by stretch
  empathy       wording that acknowledges a feeling or takes care of the other side ("I understand", "that sounds hard", "I'm sorry you")
  moral         wording that makes harm look smaller, shared, deserved or someone else's doing (the ways of switching off a sense of responsibility that the research on moral disengagement names)
  passive       wording that says one thing and hints at another: a sulky "fine", a dig dressed as thanks, "per my last email"

How strict the word rules are (the AI has its own definitions, in tracks_ai.DEFS): a STRONG cue is enough by itself. A WEAK cue (a common word that is often harmless, such as "whatever" or "no big deal") counts only when two or three weak cues meet in one message (a conflict cue also with strong wording; a moral cue with a second kind of weak cue).
This is chosen so that a message the rules pick has the wording in it, at the cost of missing many that say it in other words. `tests/test_tracks.py` measures both on made-up lines (precision: of the messages picked, how many have the wording;
recall: of the messages that have it, how many are picked). The numbers are in README, "Tracks"; they are not a promise, and word rules are not 99 percent anything on wording nobody tried.
"""
from __future__ import annotations
import math
import re
from typing import Any, Collection, Iterable, Mapping, Sequence

from . import config, parsing

KEYS = ("conflict", "escalation", "empathy", "moral", "passive")
BUCKETS = 12                                    # at most; fewer for a short chat
MIN_READ = 12                                   # fewer messages read than this: no direction is given
MIN_HITS = 4                                    # fewer messages with the wording than this: no direction is given
MIN_STRETCHES = 3                               # fewer stretches than this: nothing to compare, no direction is given
MIN_POINTS = 0.08                               # a change counts as a direction only when the share moved by at least this much (8 points of the messages) ...
MIN_RATIO = 1.5                                 # ... and by at least this many times (half as much again)
EVIDENCE = 8                                    # message numbers kept per track
EXAMPLES = 6                                    # messages quoted for a track in EXAMPLES_FOR: an even spread of the marked ones
EXAMPLES_FOR = ("empathy",)                     # only the Empathy window shows examples (the owner asked for them there); the other four rows quote nothing
# What a direction needs, sent with every row so the page can say it (and show how much of it a run has): the least messages read and with the wording, the least stretches, and the change that counts (points, times).
NEEDS = {"read": MIN_READ, "hits": MIN_HITS, "stretches": MIN_STRETCHES, "points": int(round(MIN_POINTS * 100)), "ratio": MIN_RATIO}
# The person may set the two minimums for a run (the owner, 2026-11-03: "minimum data means the minimum number of messages that indicates a certain pattern"). The defaults are the measured ones; a lower number gives a direction on less
# evidence (the page says so); the range keeps a typo from making a direction of one message in a thousand or from never giving one.
MIN_HITS_RANGE = (1, 200)
MIN_READ_RANGE = (3, 5000)


def minimums(hits: int | None = None, read: int | None = None) -> tuple[int, int]:
    """(messages with the wording, messages read) that a direction needs in this run: the person's numbers, kept inside their ranges, else the defaults. Messages with the wording are some of the messages read, so the second number is never
    lower than the first (asking for 20 with the wording means at least 20 read)."""
    h = MIN_HITS if hits is None else int(hits); r = MIN_READ if read is None else int(read)
    h = max(MIN_HITS_RANGE[0], min(MIN_HITS_RANGE[1], h)); r = max(MIN_READ_RANGE[0], min(MIN_READ_RANGE[1], r))
    return h, max(r, h)
ENGINE_LEVEL = 2                                # the engine's flags that show at Level 2 (Balanced) count; the meter on the results page does not move the tracks

INFO = {
    "conflict": {"name": "Conflict", "about": "Messages that oppose, dispute or blame.", "colour": 1},
    "escalation": {"name": "Escalation", "about": "Messages whose wording gets stronger.", "colour": 2},
    "empathy": {"name": "Empathy", "about": "Messages that acknowledge a feeling or care for the other side.", "colour": 3},
    "moral": {"name": "Moral disengagement", "about": "Messages that make harm look smaller, shared, deserved or someone else's doing.", "colour": 4},
    "passive": {"name": "Passive aggressive", "about": "Messages with a veiled dig, a hint or sulky agreement.", "colour": 5},
}

# One line under a row, for what the row does not say. Only Empathy has one: it counts wording that acknowledges a feeling or cares for the other side, and it does not look at whether anyone answered.
LIMITS = {"empathy": "This counts caring wording. It does not say whether anyone answered."}
LIMIT_READ = "This counts caring wording. The Empathy window also shows how the AI saw distress being answered."          # the same row when the AI read it for empathy (empathy_result): the reading pairs a moment of distress with the replies
# The Felixa Analytics library entry nearest to a row, for whoever follows it there (a match is a way to find the entry, not a finding). The entry is in the Conflict Escalation library, a proposed model that is not validated. "Went down" on
# the Empathy row is one narrow sign of the start of F01-P01 Prosocial Collapse ("Supportive replies begin to fall."); the row does not look at replies or at what follows.
LIBRARY_LINKS = {"empathy": "F01-P01"}

# The engine's behaviours (data/ptb_behaviours.json) that say the same thing as a track, with the reason. A message the engine flagged for one of them counts for the track. Empathy has none: the engine looks for hard wording, not warm.
ENGINE_BEHAVIOURS: dict[str, dict[str, str]] = {
    "conflict": {"C01": "Attacks character instead of an act", "C02": "Always and never accusations", "C03": "A conversation opens with blame or contempt", "C04": "Answers a complaint with a complaint",
                 "C05": "Moves the blame to someone else", "C06": "Provokes, then blames the reaction", "C08": "Old grievances piled into one complaint", "M02": "Misstates the other side to attack it",
                 "M03": "Answers with a counter-example instead of the point", "M05": "Moves from the issue to the person", "M06": "Both sides step up hostility in turn", "M08": "Refuses to let a point go"},
    "escalation": {"M01": "Wording that invites a reaction", "M06": "Both sides step up hostility in turn", "C09": "Each round of feedback gets a sharper reply", "E06": "Threatens to leave to force a result"},          # not M07 (capitals, marks): the engine itself asks "is this excitement or frustration?"
    "moral": {"C05": "Moves responsibility to someone else (displacement)", "C06": "Blames the reaction it provoked (attribution of blame)", "H04": "Deny, attack, reverse victim and offender",
              "H06": "Waves away what they did (distorting the harm)", "A02": "Says the other's feeling is too big (distorting the harm)", "B05": "A polite label that demeans (euphemism)",
              "B13": "A dismissive label stuck on the person (dehumanising)", "F12": "Everyone agrees with me (spreading the responsibility)"},
    "passive": {"D01": "Agrees in words with a negative tone", "D02": "Will do exactly what is asked and nothing more", "D03": "Guilt-laden offer to carry the burden alone", "D04": "Blame wrapped in a hypothetical",
                "D05": "Vague answer to a clear question", "D06": "Hint of payback in wording", "D07": "Praise that carries a warning", "D09": "Agrees, then does not follow", "D10": "Helps others but not one person",
                "D11": "Claims inability to avoid a task", "B01": "Praise wording that mocks ability", "B02": "Agreement wording that carries contempt", "B03": "Praise with a barb attached", "B04": "A question that asserts blame",
                "B06": "Hints at wrongdoing without saying it", "B11": "Concern used as a vehicle for a dig", "L02": "Email phrases that carry irritation", "M04": "Feigned concern to undermine", "N01": "Sorry you feel that way"},
}

NOT_SURE = "Word rules read English wording and miss a lot. This shows how the wording moves along the chat. It does not show what anyone meant."
NOT_SURE_AI = "The AI looked at the messages for this wording. It can be wrong, and it can miss wording. This shows how the wording moves along the chat. It does not show what anyone meant."
STILL_READING = "The AI is still reading, so this first look uses the word rules only. It will change."
LOCAL = "Small local models find fewer of these than Claude does."
NOT_FINISHED = "The AI did not finish, so this uses the word rules only."


def note(by: str, read: int = 0, of: int = 0, ran: bool = False, partial: bool = False, skipped: int = 0, local: bool = False, why: str = "", said: str = "") -> str:
    """The sentence under the block. `by` is "ai" when the AI's marks were used, else "rules". `read` of `of` messages were read by the AI; `ran` says the AI was asked at all (an AI engine with nothing read means every part
    failed); `partial` is the first look that is shown while the AI is still reading; `skipped` is how many messages were not given to the AI (a long chat); `local` says the AI is the local engine; `why` and `said` are the
    reason the calls failed, as a short phrase and as a sentence of its own (ai_run.reason_note: "the AI took too long to answer"; "Claude is not signed in on this computer ..."). Numbers and codes only, never a message."""
    if partial: return f"{NOT_SURE} {STILL_READING}"
    if by == "ai":
        extra = []
        if of > read: extra.append(f"The AI read {read:,} of {of:,} messages{f' ({why})' if why else ''}. The others are left out." + (f" {said}" if said else ""))
        if skipped: extra.append("It was given an even spread of the chat, not all of it.")
        if local: extra.append(LOCAL)
        return NOT_SURE_AI + (" " + " ".join(extra) if extra else "")
    if ran: return f"The AI could not read the messages for this{f' ({why})' if why else ''}, so it used word rules only." + (f" {said}" if said else "") + " " + NOT_SURE
    return NOT_SURE


def options() -> list[dict]:
    """What the Focus step lists under "Track"."""
    return [{"key": k, "name": INFO[k]["name"], "about": INFO[k]["about"], "colour": INFO[k]["colour"]} for k in KEYS]


def _plain(text: str) -> str:
    return " " + re.sub(r"\s+", " ", (text or "").replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"').lower()).strip() + " "


def _rx(patterns: Iterable[str]) -> "re.Pattern[str]":
    return re.compile(r"(?<![a-z0-9])(?:" + "|".join(patterns) + r")(?![a-z0-9])")


def _each(patterns: Iterable[str]) -> list["re.Pattern[str]"]:
    return [_rx([p]) for p in patterns]


# A negation just before the words turns them round ("I don't understand", "I'm not sorry"): such a message is not counted for empathy.
_NOT_BEFORE = re.compile(r"(?:\b(?:don't|dont|do not|didn't|didnt|did not|not|never|no longer|can't|cant|cannot|won't|wont)\b|n't)\W+(?:\w+\W+){0,1}$")
_YOU = re.compile(r"(?<![a-z])(?:you|your|yours|you're|youre|u|ur)(?![a-z])")

# ---- conflict ------------------------------------------------------------------------------------------------------------------------------------------------------------------------
_CONFLICT_STRONG = _rx([
    r"i disagree", r"i don'?t agree", r"i do not agree",
    r"(?:that'?s|that is|it'?s|it is|this is) (?:just |simply |completely |totally )?(?:not true|untrue|false|wrong|a lie|nonsense|rubbish|bs|bullshit|not what i said|not what happened|not how it happened|not how it went)",
    r"that'?s not what (?:i said|happened|i meant)", r"that is not what (?:i said|happened|i meant)", r"no,? that'?s (?:wrong|not)", r"you'?re wrong", r"you are wrong", r"you'?re lying", r"you are lying", r"you lied", r"you'?re a liar",
    r"stop (?:it|that|blaming|texting|calling|lying|pretending|acting|nagging|yelling|shouting|talking|twisting|interrupting|ignoring)", r"quit (?:it|interrupting|lying|blaming|nagging|yelling|acting|pretending)", r"cut it out",
    r"shut up", r"back off", r"leave me alone", r"don'?t talk to me", r"don'?t you dare", r"stay away from me",
    r"you never (?:listen|help|care|answer|call|text|think|say|do|ask|show|try|apologi[sz]e|admit|let)", r"you always (?:do|say|start|ruin|forget|blame|interrupt|twist|leave|have to|make it)",
    r"(?<!is it )(?<!was it )(?<!whose )your fault", r"you ruined", r"you started (?:it|this)",
    r"you (?:twist|ignore|dismiss|blame|interrupt|ghost|mock|embarrass|humiliate|insult|betray|abandon|belittle|gaslight) (?:me|my|everything|anything|what i|us|everyone)", r"you (?:lied to|cheated on|walked out on|talked over|cut me off)",
    r"you(?:'ve| have) been (?:ignoring|avoiding|lying|ghosting|blaming|dismissing|rude|nasty|unfair|difficult|impossible)",
    r"you (?:said|promised|told me|agreed) (?:you|that|we|to) .{0,40}(?:and|but) (?:you )?(?:then )?(?:didn'?t|did not|never|still|won'?t|haven'?t)",
    r"you (?:didn'?t|did not|don'?t|do not|won'?t|will not|never) (?:even )?(?:listen|answer|reply|call|show up|care|bother|respect|hear|admit|apologi[sz]e|tell me|let me)",
    r"you'?re (?:impossible|unreasonable|being unreasonable|so unfair|so selfish|so rude|so difficult|exhausting|a nightmare|the problem)", r"you are (?:impossible|unreasonable|being unreasonable|so unfair|so selfish|so rude)",
    r"and you know it", r"you know (?:what you did|exactly what)",
    r"i'?m (?:so |really |completely )?(?:sick|tired|fed up) (?:of|with|about)", r"i'?m (?:so |really )?done (?:with|talking|arguing|trying|explaining)", r"i'?m over it", r"i can'?t do this (?:anymore|any more)", r"i'?ve had enough", r"i have had enough", r"enough is enough",
    r"(?:this|that|it) is (?:ridiculous|unacceptable|outrageous|not okay|not ok|not fair|unfair|disrespectful)", r"(?:this|that|it)'?s (?:ridiculous|unacceptable|outrageous|not okay|not ok|not fair|unfair|disrespectful)",
    r"how dare you", r"i refuse", r"i'?m not going to (?:argue|fight|apologi[sz]e|take the blame|take the fall|sign|pay|do that|listen|keep)", r"i won'?t (?:argue|apologi[sz]e|sign|pay|take the blame|be spoken to)", r"don'?t put (?:this|that|it) on me",
    r"i told you (?:not to|to stop|already|before|this)", r"why do you always", r"why do you never", r"you don'?t get to", r"who do you think you are", r"stop blaming me", r"i don'?t care what you",
    r"i'?m not the one who", r"that'?s on you", r"that is on you", r"you'?re being unfair",
])
_CONFLICT_WEAK = _each([r"seriously", r"really\?", r"again\?", r"as usual", r"typical", r"of course you", r"so what", r"your problem", r"not my problem", r"get over it", r"deal with it", r"grow up", r"for once", r"nobody asked", r"no way", r"not happening",
                        r"are you serious", r"i can'?t believe you", r"because of you", r"you'?re the one who", r"you know it", r"unbelievable", r"you started"])

# ---- escalation (the strength of one message) -------------------------------------------------------------------------------------------------------------------------------------------
# Content that counts, one each: an ultimatum or an exit ("or else", "i'm done"), an accusing absolute ("you never", "every time you"), an insult (two add two), a demand or charge shouted in capitals, swearing at "you".
# Stacked marks and "!!!" only add when there is already some such content, and a calm sentence with capitals or marks ("WOW SO GOOD!!", "Happy birthday!!!") stays calm.
_ULTIMATUM = _rx([r"last chance", r"final warning", r"or else", r"i'?m leaving", r"i am leaving", r"i'?m done", r"i am done", r"we'?re done", r"we are done", r"we'?re finished", r"it'?s over", r"i quit", r"i never want", r"i can'?t stand", r"i hate (?:you|this|it|that|your)", r"i'?m sick of it", r"ever again", r"for the last time", r"i'?m finished", r"don'?t ever"])
_ABSOLUTE = _rx([r"you always", r"you never", r"every single time", r"every time you", r"nobody (?:ever )?(?:listens|cares|helps)", r"no one (?:ever )?(?:listens|cares|helps)", r"you ever"])
_INSULT = _rx([r"idiot", r"stupid", r"useless", r"pathetic", r"liar", r"selfish", r"disgusting", r"moron", r"loser", r"worthless", r"jerk", r"clown", r"coward", r"hypocrite", r"toxic", r"heartless", r"psycho", r"ungrateful"])
_PROFANITY = _rx([r"fuck\w*", r"shit\w*", r"bullshit", r"damn(?:ed)?", r"crap", r"bloody", r"asshole", r"bitch\w*", r"bastard", r"dick(?:head)?", r"piss(?:ed)? off", r"screw you", r"go to hell", r"hell no"])
_CAPS = re.compile(r"\b[A-Z][A-Z']{2,}\b")
_SHOUT_STOP = re.compile(r"\b(?:STOP|ENOUGH|NEVER|ALWAYS|LISTEN|WRONG|HATE|SHUT|LIAR|IDIOT|STUPID|LEAVE|SICK|DONE|LYING|FAULT|NOW|ANSWER)\b")
_MARKS = re.compile(r"[!?]{2,}")

# ---- empathy -------------------------------------------------------------------------------------------------------------------------------------------------------------------------
_FEEL = r"(?:hard|tough|difficult|stressful|frustrating|awful|painful|exhausting|scary|terrifying|upsetting|overwhelming|heartbreaking|lonely|rough|draining|a lot|too much|a lot to (?:deal with|handle|carry|take in))"
_EMPATHY = _rx([
    r"i understand(?= (?:how|why|that|you|your|what you|it must|this must|the (?:frustration|pain|stress|worry))|[.,!;]| *$)", r"i hear you", r"i can see why", r"i can see that you", r"it makes sense (?:that you|you|to (?:feel|be))", r"i get why", r"i can imagine (?:how|why|that|what)", r"i can only imagine",
    rf"(?:that|this|it) (?:sounds|seems|looks) (?:so |really |very |incredibly |pretty |quite )?{_FEEL}", rf"(?:that|this|it) must (?:be|have been|feel|feel like) (?:so |really |very |incredibly |pretty |quite )?{_FEEL}", r"that must (?:have )?hurt",
    r"i'?m (?:so |really |truly |very )?sorry (?:you(?:'re| are| have| had| were| lost| went)|to hear|for your|about your|that (?:you|this happened|happened|it happened|happened to you))", r"i am (?:so |really |truly |very )?sorry (?:you(?:'re| are| have| had| were)|to hear|for your)", r"sorry to hear",
    r"i'?m sorry (?:i|for) (?:hurting|upsetting|snapping|what i said|my part|the way i|making you|raising my voice)", r"sorry i (?:snapped|shouted|yelled|upset|hurt|ignored|was short|was rude|raised my voice|made you)", r"i was (?:wrong|unfair|out of line|too harsh) (?:to|when)", r"i should have listened",
    r"i didn'?t mean to hurt", r"i did not mean to hurt", r"that wasn'?t fair to you", r"that was not fair to you",
    r"thank(?:s| you) for (?:telling me|sharing|trusting|opening up|being honest with me|listening|being there)",
    r"how are you (?:feeling|holding up|coping)", r"are you (?:ok|okay|alright)(?= *[?.!]| *$)", r"do you want to talk", r"if you want to talk", r"be gentle with yourself", r"take care of yourself",
    r"i'?m (?:here|with you|on your side)(?: for you| if| whenever| any ?time| when)", r"i am here for you", r"i'?m here for you", r"you'?re not alone", r"you are not alone", r"thinking of you", r"sending (?:you )?(?:a )?(?:hug|love|strength|support|hugs)",
    r"hope you (?:feel|are|get) (?:better|ok|okay|some rest)", r"hope you'?re (?:ok|okay|doing ok|feeling better)", r"i care about (?:you|how you|us|your)", r"you matter", r"your feelings are valid", r"it'?s (?:ok|okay|normal|understandable|natural) to (?:feel|cry|be (?:upset|sad|angry|scared|hurt))", r"it is (?:ok|okay|normal|understandable) to feel",
    r"you did nothing wrong", r"it'?s not your fault", r"anyone would (?:feel|be)", r"i feel for you", r"i'?m proud of (?:you|how you)",
])
_NOT_EMPATHY = re.compile(r"sorry,? not sorry|sorry you feel that way|sorry if you (?:feel|felt|were|got)|sorry you'?re so|thanks for nothing|(?:understand|hear you|see why|get it|makes sense),? but (?:you|it'?s|that'?s|this|still|your|i)|whatever you say|i'?m sorry,? but")

# ---- moral disengagement (the eight ways of switching off a sense of responsibility) ---------------------------------------------------------------------------------------------------------
_MORAL_STRONG = _rx([
    # moral justification
    r"for the greater good", r"it had to be done", r"someone had to (?:do it|say it|teach)", r"i did what i had to", r"the ends justify", r"for (?:his|her|your|their) own good", r"tough love",
    # euphemistic labelling
    r"just (?:a )?(?:joke|prank|banter|teasing|messing|a bit of fun)", r"only (?:a )?(?:joke|prank|banter|teasing|a bit of fun)", r"just joking", r"teach(?:ing)? (?:him|her|them|you) a lesson", r"(?:it'?s|it was) (?:only|just) (?:a|an) (?:joke|prank|game|bit of fun|tease|bit of banter)",
    r"i'?m just being honest", r"i was just being honest", r"brutal honesty",
    # advantageous comparison
    r"at least i (?:didn'?t|did not|never|haven'?t) (?:hit|hurt|yell|shout|lie|cheat|touch|slap|push|leave|swear|insult|abuse|beat|cheated|lied)", r"others do (?:far |much )?worse", r"other people do (?:far |much )?worse", r"plenty of (?:people|others) do (?:far |much )?worse", r"i'?m not as bad as", r"not as bad as (?:him|her|them)",
    # displacement of responsibility
    r"just following (?:orders|instructions|the rules|policy|procedure)", r"following orders", r"not my (?:decision|call|choice|fault|responsibility)", r"(?:my boss|the boss|management|my manager) (?:made|ordered|forced) (?:me|it)",
    r"(?:they|he|she) (?:made|ordered|forced) me (?:to|do)", r"i had no choice", r"my hands were tied", r"i only did what i was (?:told|asked)", r"orders are orders", r"rules are rules", r"it wasn'?t me", r"it was not me",
    # diffusion of responsibility
    r"everyone does it", r"everybody does it", r"(?:everyone|everybody) else (?:does|did|is doing) it", r"we all (?:do|did) it", r"if i didn'?t (?:do it )?someone else (?:would|will)", r"someone else would have", r"it'?s not like i was the only one", r"everyone was (?:doing|laughing|in on)",
    # distorting the consequences
    r"nobody will (?:ever )?know", r"nobody (?:even )?cares", r"it doesn'?t (?:even )?matter anyway", r"stop making a (?:scene|fuss|big deal|drama)", r"why make a fuss", r"you'?re (?:overreacting|over-reacting|too sensitive|being dramatic|exaggerating|making a mountain)", r"you are (?:overreacting|over-reacting|too sensitive|being dramatic|exaggerating)",
    r"she'?s too sensitive", r"he'?s too sensitive", r"they'?re too sensitive", r"lighten up", r"it'?s not like it hurt",
    # dehumanisation
    r"subhuman", r"vermin", r"(?:they|those people|these people|he|she|you) (?:are|is|were) (?:animals|rats|cockroaches|trash|garbage|scum|parasites)", r"not even (?:real )?people", r"not (?:a )?real people", r"people like (?:him|her|them) (?:deserve|don'?t matter|are nothing)", r"(?:they|these people|those people) (?:aren'?t|are not) (?:human|people)",
    # attribution of blame
    r"you asked for it", r"you begged for it", r"you brought (?:it|this) on yourself", r"you had it coming", r"your own fault", r"(?:he|she|they) had it coming", r"(?:he|she|they) (?:deserved|deserve) what (?:he|she|they) got", r"you made me (?:do|say|act|lose|hit|yell|snap|shout)",
    r"you pushed me to", r"(?:he|she|they|you) started it", r"look what you made me do", r"what did you expect", r"that'?s what happens when you",
])
_MORAL_MIN = _each([r"no big deal", r"not a big deal", r"not that big a deal", r"it doesn'?t matter", r"calm down", r"relax", r"get over it", r"grow up", r"no one cares", r"so what", r"it could be worse", r"i'?ve seen worse", r"worse things happen", r"no harm done", r"nobody got hurt",
                    r"no one (?:got|was) (?:hurt|harmed)", r"nobody will notice", r"it'?s not that bad", r"(?:he|she|they|you) deserved it", r"(?:he|she|they|you) deserve it", r"blame (?:them|him|her|the system|management)", r"they started", r"i was (?:told|ordered|made|forced) to",
                    r"my boss told me", r"they told me to", r"that'?s just how (?:it|things) (?:is|works|are|go)"])
_MORAL_LOW = _each([r"it'?s just", r"it was just", r"it was only", r"whatever", r"just saying", r"only a", r"if you hadn'?t", r"everyone else", r"it was necessary", r"i had to", r"someone had to"])

# ---- passive aggressive ------------------------------------------------------------------------------------------------------------------------------------------------------------
# Only phrases that are rarely meant plainly are STRONG. "Thanks a lot", "just a reminder", "when you get a chance" and "as I mentioned" are mostly polite, so they are not here.
_PASSIVE_STRONG = _rx([
    # flat or sulky agreement
    r"fine,? whatever", r"fine\.? do what you want", r"do what you want", r"have it your way", r"if you say so", r"whatever you say", r"(?:fine|sure|ok|okay|alright)[,.]? if that'?s what you", r"if you insist",
    r"i guess i'?ll just", r"i'?ll just do it (?:all )?(?:myself|again)", r"i'?ll do it (?:all )?myself", r"no,? no,? (?:it'?s )?fine", r"i'?m not mad,? (?:just|but)", r"i'?m not angry,? (?:just|but)", r"i'?m not upset,? (?:just|but)",
    # a dig dressed as thanks or praise
    r"must be nice", r"wow\.? just wow", r"interesting choice", r"glad you (?:could|finally|were able to) (?:make|join|find|have|decide|show)", r"nice of you to (?:finally|show|join|reply|let me know|decide)", r"thanks for (?:finally|nothing)", r"thanks for letting me know so late",
    r"thanks so much for (?:nothing|telling me now|finally)", r"thank you so much for (?:finally|nothing)", r"great,? just great", r"how convenient", r"love that for you", r"oh,? i'?m sorry,? (?:did|was|am i)", r"thanks,? i guess", r"no really,? (?:thanks|great)",
    # the paper trail
    r"per my (?:last|previous|earlier) (?:email|message|note|mail)", r"as per my (?:last|previous|earlier)", r"as i (?:already|previously|also) (?:stated|mentioned|explained|said|noted)", r"as i (?:said|mentioned|explained|stated) (?:before|earlier|already|above|twice|again|last time)",
    r"as (?:previously|already) (?:stated|mentioned|explained)", r"like i (?:already )?(?:said|told you|explained) (?:before|earlier|already|twice|again|last time)", r"in case you (?:missed|didn'?t see|forgot|haven'?t noticed)",
    r"as you (?:probably |obviously |clearly )?(?:didn'?t|don'?t|did not) (?:notice|know|remember|read|see)",
    # hedged insults
    r"no offen[cs]e,? but", r"with all due respect", r"not to be (?:rude|funny|mean|that guy),? but", r"not naming names", r"you know who you are", r"if (?:you|someone|somebody|anyone) had (?:been )?(?:listening|paying attention|bothered|read|looked)",
    r"it'?s not like (?:anyone|anybody|you) (?:ever|cares|asked|listens)", r"i'?m sure you'?re (?:very |so )?busy", r"since you'?re (?:so|too|clearly) busy", r"when you finally get (?:a chance|around to it|the time)", r"whenever you (?:feel like|get around to|can be bothered)",
    r"i guess (?:it|that) doesn'?t matter", r"i guess i'?m the only one", r"i guess (?:i'?m|i am) just (?:the|a)", r"my bad for (?:expecting|thinking|assuming|asking|trying)", r"have fun with that", r"good luck with that", r"it'?s not like (?:it|that) matters",
    r"i didn'?t realise it was such a big deal", r"i didn'?t realize it was such a big deal", r"sorry (?:you feel|you'?re feeling) that way", r"sorry if you (?:feel|felt|were|got) ", r"sorry you'?re so",
])
_PASSIVE_WEAK = _each([r"fine", r"whatever", r"if you want", r"i guess", r"okay then", r"ok then", r"alright then", r"noted", r"as usual", r"surprise surprise", r"so busy", r"forget it", r"never ?mind", r"good for you", r"some people", r"certain people", r"just saying",
                       r"bless your heart", r"you do you", r"as you wish", r"whatever you think", r"do whatever you (?:want|like)", r"for the record", r"i'?m fine", r"nothing'?s wrong", r"it'?s fine", r"i'?ll just", r"don'?t worry about me"])
_EYEROLL = re.compile("[\U0001F644\U0001F612\U0001F643]")
_ELLIPSIS = re.compile(r"\.\.\.|…")


def _hit(rx: "re.Pattern[str]", text: str, guard: bool = False) -> bool:
    for m in rx.finditer(text):
        if guard and _NOT_BEFORE.search(text[max(0, m.start() - 30):m.start()]): continue
        return True
    return False


def _weak(weak: Sequence["re.Pattern[str]"], text: str) -> int:
    return sum(1 for r in weak if r.search(text))


def intensity(raw: str) -> int:
    """How strong the wording of one message is: 0 calm, 1 some edge, 2 and up strong (at most 4).
    Content adds one each: an ultimatum or an exit, an accusing absolute, an insult (two insults add two), swearing at "you". Two or more words in capitals add one when they shout some of that content or two demand words ("STOP IT NOW").
    Stacked marks and three or more "!" add one each, but only when there is already some such content: "Happy birthday!!!" and "WOW SO GOOD!!" stay calm."""
    text = _plain(raw or ""); content = 0
    if _hit(_ULTIMATUM, text): content += 1
    if _hit(_ABSOLUTE, text): content += 1
    insults = len({m.group(0) for m in _INSULT.finditer(text)})
    if insults: content += 1 if insults == 1 else 2
    if _hit(_PROFANITY, text) and _YOU.search(text): content += 1
    shouted = len(_SHOUT_STOP.findall(raw or ""))
    n = content
    if len(_CAPS.findall(raw or "")) >= 2 and (content or shouted >= 2): n += 1
    if shouted >= 2 and len(_CAPS.findall(raw or "")) >= 2: n += 1
    if n and _MARKS.search(raw or ""): n += 1
    if n and (raw or "").count("!") >= 3: n += 1
    return min(n, 4)


def read_message(raw: str) -> dict[str, bool]:
    """Which tracks the wording of one message belongs to (word rules only)."""
    text = _plain(raw); level = intensity(raw)
    cw = _weak(_CONFLICT_WEAK, text); pw = _weak(_PASSIVE_WEAK, text); roll = bool(_EYEROLL.search(raw or "")); dots = bool(_ELLIPSIS.search(raw or ""))
    mm = _weak(_MORAL_MIN, text); ml = _weak(_MORAL_LOW, text)
    conflict = _hit(_CONFLICT_STRONG, text) or cw >= 2 or (cw >= 1 and level >= 1)
    empathy = _hit(_EMPATHY, text, guard=True) and not _NOT_EMPATHY.search(text)
    moral = _hit(_MORAL_STRONG, text) or mm >= 2 or (mm >= 1 and ml >= 1)
    passive = _hit(_PASSIVE_STRONG, text) or pw >= 3 or (pw >= 2 and (roll or dots)) or (roll and pw >= 1)
    return {"conflict": conflict, "escalation": level >= 2, "empathy": empathy, "moral": moral, "passive": passive}


def _direction(rates: Sequence[float], with_text: Sequence[int], hits: int, read: int, min_read: int = MIN_READ, min_hits: int = MIN_HITS) -> str:
    """rose / fell / steady / too_few. The first third of the stretches against the last third; a change counts only when it is at least 8 points of the messages and half as much again."""
    if read < min_read or hits < min_hits or len(rates) < MIN_STRETCHES: return "too_few"
    k = max(1, len(rates) // 3)
    early = sum(r * w for r, w in zip(rates[:k], with_text[:k])) / max(1, sum(with_text[:k]))
    late = sum(r * w for r, w in zip(rates[-k:], with_text[-k:])) / max(1, sum(with_text[-k:]))
    gap = late - early; eps = 1e-9                                                                         # (0.12 - 0.04 is 0.07999999999999999 in floats: a change of exactly 8 points must count as "at least 8 points")
    if gap >= MIN_POINTS - eps and late >= early * MIN_RATIO - eps: return "rose"
    if -gap >= MIN_POINTS - eps and early >= late * MIN_RATIO - eps: return "fell"
    return "steady"


def _trend(series: Sequence[Mapping[str, Any]]) -> dict | None:
    """The two parts that `_direction` compares, in numbers the page can show: the first third of the stretches and the last third ({from_n, to_n, hits, read} each). None with fewer than MIN_STRETCHES stretches."""
    if len(series) < MIN_STRETCHES: return None
    k = max(1, len(series) // 3)
    part = lambda rows: {"from_n": rows[0]["from_n"], "to_n": rows[-1]["to_n"], "hits": sum(r["hits"] for r in rows), "read": sum(r["read"] for r in rows)}
    return {"k": k, "early": part(series[:k]), "late": part(series[-k:])}


def _runs(numbers: Sequence[int], read: Collection[int], cap: int = 50) -> list[tuple[int, int]]:
    """The stretches of the chat that the AI was given and could not read, as (first message number, last message number): runs of messages, in the order of `numbers`, that are not in `read`. At most `cap`."""
    out: list[tuple[int, int]] = []; start = last = None
    for n in numbers:
        if n in read:
            if start is not None: out.append((start, last)); start = last = None
        else:
            if start is None: start = n
            last = n
    if start is not None: out.append((start, last))
    return out[:cap]


def _spread(items: Sequence[Any], k: int) -> list:
    """k of the items, evenly along the list (the first and the last included when k is 2 or more)."""
    if k <= 0 or not items: return []
    if len(items) <= k: return list(items)
    if k == 1: return [items[len(items) // 2]]
    return [items[round(i * (len(items) - 1) / (k - 1))] for i in range(k)]


# "none": nothing was found in the messages read. The page says "Not detected" (never "nothing strong enough"). The sentence says what was done and that this is not a statement about the chat: the word rules find little
# (README, "Tracks"), so their row says whose reading it is.
NONE_AI = "Not detected in the messages read. That does not mean there was none."
NONE_RULES = "Not detected by the word rules, which find little. That does not mean there was none."
_SAY = {
    "conflict": {"none": NONE_AI, "rose": "Messages with opposing or blaming wording became more frequent along the chat.", "fell": "Messages with opposing or blaming wording became less frequent along the chat.",
                 "steady": "Messages with opposing or blaming wording appeared at about the same rate along the chat.", "too_few": "Too few messages with opposing or blaming wording to say which way it moved."},
    "escalation": {"none": NONE_AI, "rose": "The wording of the messages became stronger along the chat.", "fell": "The wording of the messages became calmer along the chat.",
                   "steady": "The strength of the wording stayed about the same along the chat.", "too_few": "Too few strong messages to say which way the strength moved."},
    "empathy": {"none": NONE_AI, "rose": "Messages that acknowledge a feeling or care for the other side became more frequent along the chat.", "fell": "Messages that acknowledge a feeling or care for the other side became less frequent along the chat.",
                "steady": "Messages that acknowledge a feeling or care for the other side appeared at about the same rate along the chat.", "too_few": "Too few messages that acknowledge a feeling or care for the other side to say which way it moved."},
    "moral": {"none": NONE_AI, "rose": "Messages that make harm look smaller, shared, deserved or someone else's doing became more frequent along the chat.",
              "fell": "Messages that make harm look smaller, shared, deserved or someone else's doing became less frequent along the chat.",
              "steady": "Messages that make harm look smaller, shared, deserved or someone else's doing appeared at about the same rate along the chat.",
              "too_few": "Too few messages of that kind to say which way it moved."},
    "passive": {"none": NONE_AI, "rose": "Messages with a veiled dig, a hint or sulky agreement became more frequent along the chat.", "fell": "Messages with a veiled dig, a hint or sulky agreement became less frequent along the chat.",
                "steady": "Messages with a veiled dig, a hint or sulky agreement appeared at about the same rate along the chat.", "too_few": "Too few messages with a veiled dig, a hint or sulky agreement to say which way it moved."},
}


def engine_marks(flags: Iterable[Mapping[str, Any]]) -> dict[str, set[int]]:
    """The message numbers the engine flagged for a behaviour of each track. `flags` are the flags of a result (pipeline.describe_flag): evidence[].n is the message where the cue fired."""
    out: dict[str, set[int]] = {k: set() for k in KEYS}
    for f in flags or ():
        bid = (f.get("behaviour") or {}).get("id")
        for key, ids in ENGINE_BEHAVIOURS.items():
            if bid in ids: out[key].update(int(e["n"]) for e in f.get("evidence") or () if e.get("n") is not None)
    return out


def build(prepared: Sequence[Mapping[str, Any]], wanted: Sequence[str], flags: Iterable[Mapping[str, Any]] = (), buckets: int = BUCKETS, ai: Mapping[str, Any] | None = None, min_hits: int | None = None, min_read: int | None = None) -> list[dict]:
    """One entry per wanted track, in the order of KEYS: { key, name, about, colour, source, hits, ai_hits, engine_hits, read, share, series[{bucket, from_n, to_n, read, hits}], direction, summary, peak, evidence[n], limit, library_link,
    marked[n], clear[n], (heat {yellow[n], red[n]} for Escalation only), trend, needs, examples, unread[[from_n, to_n]] }. `limit` and `library_link` are "" for every track but Empathy. `marked` is every message number with the wording, `clear` those the AI was clear about (3; likely is 2; empty with the word rules),
    `trend` the first third of the stretches against the last third that `direction` compares ({k, early, late} with from_n, to_n, hits, read; None with fewer than MIN_STRETCHES stretches), `needs` what a direction needs (NEEDS), and `examples`
    a few of the marked messages ({n, at, text}, an even spread of EXAMPLES, never the writer; only for the tracks in EXAMPLES_FOR, [] for the others), and `unread` the runs of messages the AI was given and could not read (empty with the word rules).
    `prepared` are the messages of the run (pipeline.prepare); the ones set aside, contact lines, pasted blocks and sung/list blocks are left out, so none of them is ever marked or quoted. Only the examples quote.
    Without `ai` a message counts when its wording matches the word rules or the engine flagged it (`flags`: the Level 2 view): source "rules". With `ai` ({"read": message numbers, "marks": {track: message numbers}}, from
    tracks_ai.put_together) the AI decides: only the messages it read are counted (a part it could not read is left out, not counted as calm), and a message counts when the AI marked it: source "ai". An `ai` that read nothing is no `ai`. `ai["conf"]`
    ({(track, message number): 1 to 3}, optional) says how sure the AI was about each mark; it only sets `clear`. `min_hits` and `min_read` are the person's minimums for a direction (see `minimums`); `needs` of each row says the ones used."""
    want = [k for k in KEYS if k in set(wanted)]
    if not want: return []
    need_hits, need_read = minimums(min_hits, min_read)
    msgs = [m for m in prepared if not (m.get("hand") or m.get("contact") or m.get("pasted") or m.get("block"))]
    by_ai = bool(ai and ai.get("read"))
    unread = _runs([m["i"] for m in msgs], ai["read"]) if by_ai else []
    if by_ai: msgs = [m for m in msgs if m["i"] in ai["read"]]
    n = len(msgs); size = max(1, math.ceil(n / buckets)) if n else 1; count = math.ceil(n / size) if n else 0
    flagged = engine_marks(flags) if not by_ai else {k: set() for k in KEYS}
    marks = []
    for m in msgs:
        x = {k: m["i"] in (ai["marks"].get(k) or ()) for k in KEYS} if by_ai else read_message(m["text"])
        for key in KEYS:
            if m["i"] in flagged[key]: x[key] = True
        marks.append(x)
    out = []; by_n = {m["i"]: m for m in msgs}
    for key in want:
        series, rates, widths = [], [], []
        for b in range(count):
            lo, hi = b * size, min(n, (b + 1) * size); chunk = marks[lo:hi]; hits = sum(1 for x in chunk if x[key])
            series.append({"bucket": b, "from_n": msgs[lo]["i"], "to_n": msgs[hi - 1]["i"], "read": len(chunk), "hits": hits})
            rates.append(hits / len(chunk)); widths.append(len(chunk))
        total = sum(1 for x in marks if x[key])
        direction = _direction(rates, widths, total, n, need_read, need_hits)
        peak = max(series, key=lambda s: (s["hits"] / s["read"], s["hits"]), default=None) if total else None
        marked = [m["i"] for m, x in zip(msgs, marks) if x[key]]
        sure = ai.get("conf") or {} if by_ai else {}                                                   # how sure the AI was about each mark (3 clear, 2 likely); the word rules have none
        clear = [i for i in marked if sure.get((key, i)) == 3]
        heat = None
        if key == "escalation":                                                                          # how strong each marked message is, for the Escalation page: yellow = strong wording, red = very strong (two or more kinds together)
            red = [i for i in marked if intensity(str(by_n[i].get("text") or "")) >= 3]; rs = set(red)
            heat = {"yellow": [i for i in marked if i not in rs], "red": red}
        examples = [{"n": i, "at": parsing.iso(by_n[i].get("t")), "text": str(by_n[i].get("text") or "")[:config.EVIDENCE_CHARS]} for i in _spread(marked, EXAMPLES)] if key in EXAMPLES_FOR else []
        out.append({"key": key, "name": INFO[key]["name"], "about": INFO[key]["about"], "colour": INFO[key]["colour"], "source": "ai" if by_ai else "rules", "hits": total, "ai_hits": total if by_ai else 0,
                    "engine_hits": sum(1 for m in msgs if m["i"] in flagged[key]), "read": n,
                    "share": round(total / n, 3) if n else 0.0, "series": series, "direction": direction, "summary": (NONE_AI if by_ai else NONE_RULES) if (n and not total) else _SAY[key][direction], "peak": peak["bucket"] if peak else None,
                    "evidence": marked[:EVIDENCE], "limit": LIMITS.get(key, ""), "library_link": LIBRARY_LINKS.get(key, ""),
                    "marked": marked, "clear": clear, **({"heat": heat} if heat is not None else {}), "trend": _trend(series), "needs": {**NEEDS, "read": need_read, "hits": need_hits}, "examples": examples, "unread": [list(r) for r in unread]})
    return out


def chance_direction(n: int, h: int) -> float:
    """The exact chance, in percent, that `h` messages with the wording, put at random among `n` messages read, are called "rose" or "fell" by this module's own rule (`_direction`: the first third of the stretches against the last
    third, at least 8 points and half as much again). No simulation: the number of ways, counted. The minimums are not part of it (it is what the rule alone does with so few messages), and it is not used by `build`; the page quotes
    two of its numbers (4 messages among 60: about 1 time in 3; among 120: about 1 time in 45). 0.0 when there are fewer stretches than MIN_STRETCHES, or no message with the wording."""
    n, h = int(n), int(h)
    if n < 1 or h < 0 or h > n: raise ValueError("chance_direction needs 0 <= h <= n and n >= 1")
    size = max(1, math.ceil(n / BUCKETS)); count = math.ceil(n / size)
    if h == 0 or count < MIN_STRETCHES: return 0.0
    widths = [min(n, (b + 1) * size) - b * size for b in range(count)]; k = max(1, count // 3)
    a, b = sum(widths[:k]), sum(widths[-k:]); mid = n - a - b; hits = 0
    for e in range(0, min(a, h) + 1):
        for late in range(0, min(b, h - e) + 1):
            rest = h - e - late
            if rest > mid: continue
            x, y = e / a, late / b; gap = y - x
            if (gap >= MIN_POINTS and y >= x * MIN_RATIO) or (-gap >= MIN_POINTS and x >= y * MIN_RATIO): hits += math.comb(a, e) * math.comb(b, late) * math.comb(mid, rest)
    return 100.0 * hits / math.comb(n, h)
