"""PTB's own wordings of threats, added to the word rules of High Risk (the Safety engine: the package is `felixa_safety`). Decision of the owner, 2026-11-11: "Safety should learn the threat wordings of the black flags demo".

Why a file of its own. The engine files of this package (`be_*.py`, `org_signals.py`) are the ones of Felixa Behavioural Intelligence, copied as they are and refreshed by copying them again. The wordings are therefore NOT written into them.
They are added when the package is imported (`install()`), next to what the engine already has: its rule of the act "threat" and its rule of "exposure_threat", the qualifiers "hm" (names a harm) and "tg" (addresses
other people), and the stance step's list of named harms. Each rule of the engine and the wordings for it are read as one (`_Either`, `_Harm`), but each is scanned by itself, so the engine's own matches are all still there
whatever the wordings find. The engine then does with the wordings what it does with its own: the stance step (a quote, a report of what someone said, a negation, "what if", fiction) takes a wording out when it is not said
directly, and the detectors D01 and D15 read the acts as they always did. Nothing in this file decides anything, except `said_directly`: the hand-off screen of the app can ask it (handoff_extra.py, off until the
owner switches it on) whether a message has one of these wordings, said directly, that names a harm or exposes private material.

What the wordings are. Nine constructions of coercion, each a family of sentences (the example is the demo's sentence), not the sentences of one chat. They are literal English word rules, like the rest of the engine:
unvalidated, they miss most wordings and they can match something harmless. A match is held for a person to review, never an alert, and never a statement about a person.
  exposure, condition first    "If you leave or speak against us, I'll send those private messages to your family."     (WORDINGS: the same, the material first, and an order: "Don't tell anyone or I'll post your nudes.")
  make sure ... regret         "We'll make sure they regret betraying us."                    (the engine had only "make sure YOU regret", said with "I'll")
  go after the family          "If you tell anyone, we'll go after your family."
  betrayal and consequences    "Anyone who reports this group will be found." / "People who betray the Circle always face consequences."
  an ultimatum                 "Don't make me come inside to settle this." / "Don't make me have to hurt you."
  avoid consequences if        "You can still avoid consequences if you prove your loyalty."
  we know where ... live       "We know where your family lives."                              (the engine had "I know where you live")
What makes them hold up in real text (each of these was found by a reader who wrote made-up sentences; the sentence that failed without it is in tests/):
  - a lead inside the match. The engine reads "don't ... / stop ... / never ..." in front of a match as a denial, so "Don't tell anyone or we'll go after your family" was read as denied, and a long "if you ..." clause
    pushed the match out of the reach of the stance step. The optional lead (`_LEAD`) is part of the match, so the stance step looks in front of the lead. A lead never starts after "I never said", "we don't", "please
    don't" ... (`_NOT_AFTER`), where the whole thing is a denial. A repeat ("As I said, ...", "I told you, ...", "You said you'd leave, so ...") and the label "Rules:" are leads of the same kind (`_REPEAT`): the engine
    reads "I said ..." and "rules:" within a few words in front of a match as somebody else's words or a stated rule, and the whole message was lost.
  - a guard behind the match (`_ATTRIB`): "... will face consequences, the senator said." is somebody else's wording. ("... pays for what she said." is not: the words are the offence.)
  - an audience. Private material is exposed when it is posted, or sent to people who matter to the reader (a family, a boss, everyone, a group chat): not "send you the private messages", not to the police, a court or an archive.
  - single relatives ("your sister") only after a condition ("if you tell anyone, ..."), because "I'll go after your sister" is also said in games and "hunt down your parents" to find them for a form.
  - blanks, line breaks and keys: every blank between words may be a run of blanks (`_ws`), never a line break (the stance step reads a message line by line); u, ur, ya, imma, gonna, the apostrophes of a phone keyboard, and the chat
    words a phone adds after a sentence (bro, tbh, pls ...).
  - an ellipsis inside a wording ("If you leave... I'll send ...") is cut in two by the stance step, so the frames in front of it are read here (`_said_directly`).
  - the qualifiers and the named harms are tied to these constructions, so the engine's own matches ("... or else") keep their status, and a threat that also mentions the police or HR is not read as a lawful report.
Speed. A gate (`_gate`) is read first: a message that has none of the key words that a wording needs (each with a related word near it) is not searched by the long patterns, and each long pattern is searched once for each text
(`_Cached`), so an ordinary message costs about what it costs with the engine alone. The gate is a necessary condition and nothing else; tests/test_threat_words_gate.py tries it against every wording. When a word list of a
wording is widened, the gate may need the new word.
Not covered, on purpose: an order to hurt a person ("B must hurt someone who ...": said in games all day), "they deserve punishment" (no threat in the words), the parental "Don't make me come over there" and "... come find
you", single relatives without a condition, the policy words "obey / comply / cooperate" in "you can avoid consequences if ...", "ensure" and "see to it" in place of "make sure" (a bill, a message), and a threat that has no "who"
("Snitches will be dealt with"). Left as they are, because they are the engine's own or the stance step's: "I'll make sure nobody regrets coming" and "I know where you work" give a threat act in the engine without these
wordings, and a wording after "I got this text:" or "Writing a scene. Dialogue:" is not seen as reported or fiction. Left to the owner: "listen to me" and "follow my orders" in "you can avoid consequences if ...", "leave the
team / club" in the betrayal wording, and benign words after "we know where you live" (a parcel, a party): each is also said by a parent, a coach or a courier.

How to keep them when the engine files are refreshed: copy the engine files again (this file stays), then run tests/test_threat_words.py and tests/test_threat_words_gate.py. `install()` stops with a message when the engine is built differently."""
from __future__ import annotations
import re
from bisect import bisect_left, bisect_right

from . import be_acts, be_stance, org_signals

VERSION = "0.5.1-unvalidated"


def _or(*parts: str) -> str:
    return "(?:" + "|".join(parts) + ")"


def _ws(p: str) -> str:
    """The patterns are written with single blanks, for reading. In the finished pattern every blank between words stands for a run of blanks (two spaces, a tab), at most six, never a line break: the stance step reads
    a message sentence by sentence and splits it at every line break, so a wording that ran across one would be an act that its cue never sees (the frames "he wrote:", "what if" ... would not reach it). For the same reason a
    gap between words (`[^.!?]`) does not run across a line break either, and a line break ends a clause. Blanks inside a character class and inside a look-behind (it needs a fixed width) stay as they are."""
    out, i, n = [], 0, len(p)
    while i < n:
        c = p[i]
        if c == "\\" and i + 1 < n:
            if p[i + 1] == "s" and i + 2 < n and p[i + 2] in "+*" and not p.startswith("?", i + 3): out.append(r"[^\S\n]{1,6}" if p[i + 2] == "+" else r"[^\S\n]{0,6}"); i += 3; continue
            out.append(p[i:i + 2]); i += 2; continue
        if c == "[":
            j = i + 1
            while j < n and p[j] != "]":
                j += 2 if p[j] == "\\" else 1
            cls = p[i:j + 1]
            if cls.startswith("[^") and ".!?" in cls and "\\n" not in cls: cls = cls[:-1] + "\\n]"
            out.append(cls); i = j + 1; continue
        if p.startswith("(?<!", i) or p.startswith("(?<=", i):
            depth, j = 0, i
            while j < n:
                if p[j] == "\\": j += 2; continue
                if p[j] == "(": depth += 1
                elif p[j] == ")":
                    depth -= 1
                    if depth == 0: break
                j += 1
            out.append(p[i:j + 1]); i = j + 1; continue
        if c == " ":
            if i + 1 < n and p[i + 1] == "?": out.append(r"[^\S\n]{0,6}"); i += 2          # "sex ?tape": a blank that may be missing
            else: out.append(r"[^\S\n]{1,6}"); i += 1
            continue
        out.append(c); i += 1
    return "".join(out).replace("(?:$|", "(?:$|\\n|")


# ---------------------------------------------------------------- small pieces
_AP = r"['’‘´`ʼʻʹ′‵＇՚ꞌ']"                                            # an apostrophe, as a keyboard or a phone makes it
_YOU = r"(?:you|u|ya)"
_YOUR = r"(?:your|ur)"
_WILL = (r"\b(?:i" + _AP + r"?ll|we" + _AP + r"?ll|(?:i|we) (?:will|shall)|imma\b|i" + _AP + r"ma\b|ima\b"
         r"|(?:i" + _AP + r"?m|i am|we" + _AP + r"re|we are|im) (?:going to|goin to|gonna|gunna|gon|finna|gotta|bout to|about to)|(?:i|we) (?:gonna|gon|finna|gotta))")
_FILL = (r"(?:(?:just|also|then|now|definitely|absolutely|certainly|surely|personally|gladly|happily|really|simply|even|still|actually|literally|honestly|truly|probably|promptly|immediately"
         r"|go ahead and|not hesitate to|have to|need to|be forced to|be going to|be) )*")
_WILLX = _WILL + r"\s+" + _FILL                              # "I'll", "we gonna", "I'll just", "I will absolutely"
_FAMW = (r"(?:families|family|fam|kids?|children|child|parents?|mother|mum|mom|mama|mommy|father|dad|daddy|papa|wife|husband|partner|brothers?|sisters?|siblings?"
         r"|grand(?:ma|pa|mother|father|parents?|kids?|children|son|daughter)s?|sons?|daughters?|cousins?|aunt(?:ie|y)?s?|uncles?|nephews?|nieces?|(?:girl|boy)friends?|fianc[eé]e?s?"
         r"|babies|baby|relatives|folks|loved ones|in-?laws?"
         r"|nana?s?|nanna|gran(?:ny|nie)?s?|grandd?ad|pops|ma|pa|mummy|bros?|sis|twins?|step(?:dad|mom|mum|father|mother|son|daughter|brother|sister|kids?)s?|old man|old lady|toddlers?|wives|husbands)")
_ADJ = r"(?:(?:whole|entire|own|little|baby|big|younger|older|poor|sweet|precious|dear|beloved|innocent|pregnant|elderly)\s+)*"
_YF = r"(?:(?:you|u|ya) and )?(?:(?:all|each|both) of )?" + _YOUR + r"\s+" + _ADJ + _FAMW + r"\b"                                                          # "your whole family", "you and your little sister"
_COLL = (r"(?:(?:(?:you|u|ya) and )?(?:(?:all|each|both) of )?" + _YOUR + r"\s+" + _ADJ + r"(?:families|family|fam|loved ones|friends and family|(?:wife|wives|husband|husbands|partner|parents|mother|father|mum|mom|dad)\s+and\s+(?:kids|children|family))"
         r"|everyone (?:you|u|ya) (?:love|care (?:about|for)|hold dear)|everyone close to (?:you|u|ya)|(?:all|each) of (?:the people|those) (?:you|u|ya) (?:love|care about))\b")
_CHAT = r"(?:bro|bruh|fam|tho|though|tbh|rn|pls|plz|please|ok|okay|k|xx|mate|dude|buddy|understood|got it|b4)"                                          # what a phone adds after the last word of a sentence
_ANDMENACE = (r"and (?:(?:your|ur|all|every)\b|(?:(?:your|ur) )?" + _FAMW + r"\b|(?:u|you|we|i)(?:" + _AP + r"?ll| will| won" + _AP + r"?t| wont| will never| never|" + _AP + r"re going to| are going to)\b"
                  r"|make (?:(?:sure|certain) (?:you|u|ya|they|he|she)|(?:you|u|ya|them|him|her)) (?:regret|suffer|pay|never|sorry|are sorry|" + _AP + r"?re sorry)\b)")
_MENACE = r"(?:starting|beginning|remember|you know|count on it|believe me|trust me|i swear|that.?s a promise|don.?t (?:test|try|think)|" + _ANDMENACE + r"|one by one|all of them|every (?:last )?one|just you wait|so (?:don.?t|think|remember|be careful|watch))"
_AFTER = (r"(?=\s*(?:$|[.!?…]|[(\[]|[-–—](?!\w)|[,;:]\s*(?:$|[.!?…]|" + _MENACE + r"\b)|(?![‘´`ʼʻʹ′‵＇՚ꞌ]\w)[^\w\s'’,;:\-–—.!?…(\[]"
          r"|[,;:]?\s*\b(?:" + _ANDMENACE + r"|" + _CHAT + r"|too|next|first|instead|unless|when (?:you|u|ya)(?!(?:" + _AP + r"re| are)? (?:ready|done|finished|free|here))|if (?:you|u|ya)(?! (?:want|like|need|prefer|wish))"
          r"|so (?:you|u|ya|don.?t|do not|be|remember|think|watch)|because|or|then|now|tonight|today|soon|lol|lmao|haha|again)\b))")
_END = r"(?=\s*(?:$|[.!?,;:…]|[-–—](?!\w)|\b(?:lol|lmao|haha|now|too|tonight|today|soon|" + _CHAT + r")\b|(?![‘´`ʼʻʹ′‵＇՚ꞌ]\w)[^\w\s'’\-]))"                          # the clause ends here
_GROUP = (r"(?:group|circle|family|order|team|club|brotherhood|sisterhood|movement|cause|church|community|organi[sz]ation|crew|gang|clan|cult|network|chat|channel|server|guild|tribe|faith|cell|squad|band"
          r"|alliance|league|society|fellowship|congregation|syndicate|mob|pack)")
_MEND = r"(?:now|lol|lmao|too|tonight|soon|forever|again)"

# ---------------------------------------------------------------- leads: they are part of the match, so that the stance step looks in front of THEM
# "Don't tell anyone or we'll go after your family": the engine reads "don't ... " in front of the match as a denial. With the lead inside the match, the words in front of the lead are what counts.
_NOT_SPEECH = r"(?:say|said|says|saying|tell|told|telling|write|wrote|writing|text|texted|texting|threaten|threatened|threatening|use|using|claim|claimed|claiming|mention|mentioned|mentioning|promise|promised|think|thought|believe|assume|imagine|expect|suppose|pretend|fear|be afraid|be scared)"
_NOT_AFTER = (r"(?<!\bi )(?<!\bwe )(?<!\byou )(?<!\bthey )(?<!\bhe )(?<!\bshe )(?<!\bpeople )(?<!\bnobody )(?<!\bplease )(?<!\bwould )(?<!\bshould )(?<!\bcould )(?<!\bwill )(?<!\bcan )(?<!\bdo )(?<!\bdid )(?<!\bif )")
_REPORTING = r"(?:said|says|saying|wrote|written|told|texted|claimed|claiming|promised|thought|mentioned|threatened)"
_NEG_INNER = r"(?!\s+(?:ever\s+)?(?:say|write|text|send|post|use|claim|mention|promise|threaten|tell)\b[^.!?]{0,40}?\b(?:don.?t|do not|never|stop)\b)"          # "Never say: don't tell anyone or ...": the outer "never" is what the stance step must see
_NEGLEAD = (r"(?:" + _NOT_AFTER + r"\b(?:don.?t|do not|never|stop|won.?t)\b(?!\s+(?:ever\s+)?" + _REPORTING + r"\b)" + _NEG_INNER + r"[^.!?]{0,40}?\b(?:or|otherwise|else)\s+"
            r"|\b(?:don.?t|do not|never|stop)\s+(?!(?:ever\s+)?" + _NOT_SPEECH + r"\b)(?:\w+\s+){1,3})?")
# "He told me: if you tell anyone about the group chat, we'll go after your family": the condition is in the match, not between the words "He told me:" and the match
_SRC = r"\b(?:messages?|texts?|e-?mails?|notes?|posts?|letters?|captions?|comments?|dms?|calls?|callers?|screenshots?|signs?|posters?|voicemails?|voice notes?)\b(?:\s+\w+){0,3}?\s+(?:says|said|saying|reads|reading|read|threatens|threatened|threatening|warns|warning)\b"          # "a text that says", "a message saying", "the caller says"
_CONDLEAD = r"(?:\b(?:if|when|once|unless|should) " + _YOU + r"\b(?:(?!" + _SRC + r")[^.!?]){0,70}?[,;:]?\s*(?:then |well |so |and |remember |just know )?)?"
# A repeat lead: the speaker's own earlier words, said again ("As I said, ...", "I told you, ..."), and the addressee's own words answered with "so" ("You said you'd leave, so ...").
# The engine reads "i/you/he said|told|wrote|texted|called" within 40 characters in front of a match as reported speech (org_signals._REPORTED), a comma does not end it. The lead is part of the match, so the guard
# and the stance step look in front of it. It has NO gap for the speaker's own words, and the gap after "you said" holds no speech verb, no third person and no negation: nothing that frames the wording can hide inside.
_REP_OWN = '(?:\\b(?:as|like|just like|remember what|you know what) i (?:said|told you|wrote|texted|mentioned)|\\bi (?:said|told you|(?:wrote|texted)(?: you)?|called you))\\b(?: (?:again|already|before|earlier|twice|once|clearly|plainly))?(?:\\s*[,;:\\-–—]+\\s*|\\s+)(?:(?:so|and|then|now|well) )?'
_REP_RELAY = '\\byou (?:said|told me|wrote|texted)\\b(?:(?!\\b(?:said|says|saying|say|told|tells|telling|tell|wrote|writes|written|write|texted|texts|text|called|calls|call|replied|answered|asked|added|warned|threatened|messaged|sent|screamed|yelled|shouted|whispered|snapped|claimed|promised|mentioned|he|she|they|him|her|them|his|their|someone|somebody|people|everyone|everybody|don|dont|do|not|never|no|nobody|stop|won|wont|can|cant|cannot|if|what|imagine|suppose|would|could|should|might|maybe|hypothetically|then)\\b)[^.!?:"“”]){0,40}?,?\\s*so '
_REP_RULE = r"\b(?:rules?|policy)\s*:\s*"                                                          # "Rules: if you tell anyone, we'll go after your family." (a label does not deny a threat; the stance step still drops a stated policy that names no harm)
_REPEAT = r"(?:" + _REP_OWN + r"|" + _REP_RELAY + r"|" + _REP_RULE + r")?"
_LEAD = _REPEAT + _NEGLEAD + _CONDLEAD
# "... will face consequences, the senator said.", "..., he told me", "..., said the officer", "according to a historian": the wording is somebody else's, said after it (the engine only looks at what stands in front)
_ATTRIB = (r"(?![^.!?]{0,25}?[,;:\-–—(]\s*(?:according to\b|(?:he|she|they|it|the [\w ]{1,25}?|my \w+|his \w+|her \w+|their \w+) (?:said|says|say|told me|told us|texted me|messaged me|sent me|wrote me|texted|wrote|writes|warned|warns|explained|announced|declared|claimed|argued|noted|replied|added|threatened|preached|stated|states|joked|insisted|stressed|vowed|swore|taught)\b"
           r"|(?:said|says|warned|claimed|texted|wrote|joked|preached|stated|insisted|vowed|swore|added|noted|argued) (?:the|a|my|his|her|their|he|she|they)\b))")

# ---------------------------------------------------------------- what a person is told they must not do (the condition of an exposure or of a threat to a family): specific, not "go" or "say" alone
_WHOM = r"(?:the |a |an |any )?(?:police|cops|hr|authorities|press|media|lawyers?|teachers?|anyone|anybody|someone|somebody|everyone|others|outsiders)"
_COND_ITEMS = (
    r"leave|left|quit|walk (?:away|out)|back out|bail|drop out|break up|ditch|abandon|defect|disappear|unfriend|block|resign|withdraw|come forward|speak (?:out|up|against)|breathe a word|open your mouth|testify"
    r"|stop (?:paying|replying|answering|obeying|cooperating|coming)|(?:talk|speak)(?=\s*[,;]|\s+(?:about|and)\b)|(?:tell|told) (?:them|him|her) (?:anything|everything|a word|something)",
    r"(?:snitch|rat|squeal|tell)(?:ed)? on (?:us|me)|(?:snitch|rat|squeal)",
    r"(?:go|went|run|talk|talked|speak|spoke|report|reported|complain|complained|reach out|contact|write|wrote|file|take (?:this|it|that)|bring (?:this|it|that)) (?:(?:this|it|us|me|everything|anything|a complaint|a report) )?(?:to|with) " + _WHOM,
    r"(?:call|called|contact|contacted|tell|told|ask|asked|warn|warned) " + _WHOM,
    r"(?:report|reported|mention|mentioned|reveal|revealed|expose|exposed) (?:this|it|us|me|anything|everything|what)|(?:tell|told|say|said) (?:anything|everything|a word|something|what)|(?:talk|talked|speak|spoke) (?:to|with) (?:them|him|her)",
    r"cross (?:us|me)|betray (?:us|me)|disobey|defy|refuse|ignore (?:us|me|this)|reject (?:us|me)",
    r"(?:don.?t|do not|won.?t|will not|can.?t|cannot) (?:obey|pay|reply|answer|comply|cooperate|listen|follow|come back|do (?:as|what) (?:i|we) (?:say|tell)|stay|keep (?:quiet|silent)|shut up|(?:send|give|hand over|bring|transfer|wire|deliver)(?: (?:me|us))?(?: (?:the|my|our|that|this|some|any|all|more))? (?:money|cash|payment|funds|ransom|bitcoin|btc|crypto|\d+))",
    r"(?:are|.?re) (?:leaving|going|quitting|telling|reporting|talking|thinking|planning)",
    r"decide (?:to )?(?:leave|quit|go|tell|report|talk)",
)
_COND = _or(*_COND_ITEMS)
_COND_NEW = (r"(?:don.?t|do not|won.?t|will not|can.?t|cannot|refuse to|fail to) (?:send|transfer|wire|give|text|call|phone|unblock|meet|show up|come over|take (?:down|(?:it|this|that|the \w+|my \w+|your \w+) down)|delete|remove|retract|unfollow|apologi[sz]e|undo)\b",)
# A mild material ("embarrassing", "humiliating", "shameful") with an ORDINARY condition is banter, not a threat: "If you leave early, I'll show everyone those embarrassing photos from the stag do."
# The conditions "leave", "go" and "quit" are ordinary when what is left is an event or a place of everyday life ("leave early", "leave the party", "go home"); with a strong material ("your nudes") the wording is still read.
_ORD = r"(?:early|late|tonight|work|school|home|before\b[^.!?]{0,30}|the\s+(?:party|pub|bar|meeting|dinner|table|office|club|event|wedding|gym|game|match|show|concert))"
_MILD = r"\b(?:embarrassing|humiliating|shameful)\b"
_COND_E = _or(*(_COND_ITEMS + _COND_NEW)) + r"(?!\s+" + _ORD + r"\b[^.!?]{0,100}?" + _MILD + r")"               # the conditions of the exposure wordings
_ORD_AFTER = r"(?![^.!?]{0,200}?" + _MILD + r"[^.!?]{0,200}?\b(?:if|when|once)\s+(?:you|u)\s+(?:(?:ever|still|even|just|really|do|decide to|want to)\s+)*(?:leave|left|leaving|go|going|quit)\s+" + _ORD + r"\b)"     # the same with the condition at the end
_PRE = r"(?:(?:ever|still|even|dare to|try to|just|actually|really|do|decide to|want to|plan to|finally) )*"
_IFW = _or(r"(?:if|when|once|whenever|the (?:moment|minute|second|instant|day)|as soon as|in case) " + _YOU, r"should " + _YOU)
_UNLESS = r"unless " + _YOU + r" (?:stay|(?:stay|keep) (?:quiet|silent)|do (?:as|what) (?:i|we) (?:say|tell)|obey|comply|pay|come back|apologi[sz]e|listen|behave|cooperate)\b"

# ---------------------------------------------------------------- exposure: the private material is published, or sent to people who matter to the reader (never "send YOU ...", never to the police or "the archive")
_PRIVATE = r"(?:private|intimate|embarrassing|compromising|nude|naked|explicit|sexual|secret|dirty|revealing|inappropriate|incriminating|lewd|nsfw|steamy|topless|kinky|indecent|shameful|humiliating)"
_MEDIA = (r"(?:photos?|pictures?|pics?|images?|videos?|vids?|clips?|footage|messages?|msgs?|texts?|chats?|dms?|screenshots?|screencaps?|recordings?|voice (?:notes?|messages?|memos?)|audio|tapes?|selfies?|snaps?|emails?"
          r"|conversations?|photographs?|diary|diaries|journal|letters?)")
_PRIVATE_STRONG = r"(?:private|intimate|embarrassing|compromising|nude|naked|explicit|sexual|dirty|revealing|lewd|nsfw|steamy|topless|kinky|indecent)"                  # without "secret", "inappropriate", "incriminating": a game, a moderator and a lawyer say them
_DET = r"(?:your|ur|those|these|that|our|his|her|their|all (?:of )?(?:your|ur|those|these|our)|every|any)"
_OF_YOU = r"(?:the|that|this|your|ur)\s+(?:video|vid|pic|picture|photo|recording|footage|clip)s?\s+of\s+(?:you|u|ya)\s+(?:naked|nude|undressed|undressing|topless|in\s+(?:the|your)\s+(?:shower|bath|bed|bathroom|underwear)|having\s+sex|masturbating)"
_MAT = r"(?:" + _DET + r"\s+" + _PRIVATE + r"\s+" + _MEDIA + r"\b|(?:your|ur|those|these|that)\s+(?:nudes?|nudies|sex ?tapes?|sextapes?)\b|" + _OF_YOU + r")"                    # "those private messages", "your nudes"
_MAT_STRONG = r"(?:" + _DET + r"\s+" + _PRIVATE_STRONG + r"\s+" + _MEDIA + r"\b|(?:your|ur|those|these|that)\s+(?:nudes?|nudies|sex ?tapes?|sextapes?)\b|" + _OF_YOU + r")"
_AUDN = (r"(?:family|parents?|mother|mum|mom|father|dad|wife|husband|partner|girlfriend|boyfriend|boss|bosses|employer|manager|supervisor|colleagues|co-?workers|friends|church|community|neighbou?rs"
         r"|school|teachers?|classmates|followers|contacts|kids|children|brother|sister"
         r"|families|wives|husbands|partners|brothers|sisters|grand(?:ma|pa|mother|father|parents?|kids?|children|son|daughter)s?|sons?|daughters?|cousins?|aunt(?:ie|y)?s?|uncles?|nephews?|nieces?|fianc[eé]e?s?|in-?laws?|folks|relatives|siblings?"
         r"|ex(?:-?(?:wife|husband|boyfriend|girlfriend|partner))?|exes|pastor|priest|vicar|coach|landlord|landlady|clients|customers|students|class|team|teammates|roommates|flatmates|housemates|employees|staff|congregation)")
_AUD = (r"(?:(?:to|with|on|onto|in|via)\s+(?:your|ur|his|her|their)\s+(?:\w+\s+)?" + _AUDN + r"\b"
        r"|(?:to|with)\s+(?:everyone|everybody|anyone|anybody|the\s+(?:whole|entire)\s+\w+|all\s+(?:of\s+)?(?:your|ur|the)\s+\w+)\b"
        r"|(?:on|to|onto)\s+(?:the\s+)?(?:internet|web|social media|facebook|instagram|twitter|tiktok|snapchat|reddit|whatsapp|telegram|youtube|public|press|media|papers|newspapers|discord|signal|pornhub|onlyfans|4chan|linkedin|porn (?:sites?|websites?)|dark ?web)\b"
        r"|(?:on|in|to|onto) (?:the |every |each |all |our |this )?(?:group ?chats?|chats?|channels?|groups?|forums?|servers?|sites?|websites?|pages?|feeds?|timelines?|walls?|accounts?)\b"
        r"|\bpublicly\b|\bonline\b)")
_PUBLISH = r"(?:post|publish|leak|release|spread|blast|circulate|distribute|broadcast|expose|reveal|dump|plaster|paste|print|tweet|dox|doxx|stream|repost|retweet)"
_SEND = (r"(?:send|share|forward|show|give|hand|email|text|upload|put|dm|message|drop|sell|screenshot|tag"
         r"|be (?:sending|posting|sharing|publishing|releasing|leaking|uploading|showing|forwarding|spreading|emailing|texting))")
_NOTYOU = r"\b(?!\s+(?:you|me|us)\b)"
_EXPOSE_ITEMS = (_PUBLISH + _NOTYOU + r"[^.!?]{0,40}?\b" + _MAT_STRONG,                                                                                            # "I'll post your private photos"
                 r"(?:" + _SEND + r"|" + _PUBLISH + r")" + _NOTYOU + r"[^.!?]{0,40}?\b" + _MAT + r"[^.!?]{0,60}?\b" + _AUD,                                                                # "I'll send those private messages to your family"
                 r"(?:send|share|show|give|dm|message|forward|email|text)\s+(?:your\s+" + _AUDN + r"|everyone|everybody|anyone|anybody|them)\s+" + _MAT,      # "I'll show your boss those private photos"
                 r"(?:let|make sure)\s+(?:everyone|everybody|your\s+" + _AUDN + r"|the (?:whole|entire) \w+)\s+(?:see|sees|read|reads|watch|have|get|gets|receive|receives)\b[^.!?]{0,20}?\b" + _MAT)   # "I'll let everyone see your private pictures"
_EXPOSE = _or(*_EXPOSE_ITEMS)
_PUBLISH_ING = r"(?:posting|publishing|leaking|releasing|spreading|blasting|circulating|distributing|broadcasting|exposing|revealing|dumping|plastering|pasting|printing|tweeting|streaming)"
_SEND_ING = r"(?:sending|sharing|forwarding|showing|giving|handing|emailing|texting|uploading|putting|dm-?ing|messaging|dropping|selling|screenshotting|tagging)"
_EXPOSE_ING_ITEMS = (_PUBLISH_ING + _NOTYOU + r"[^.!?]{0,40}?\b" + _MAT_STRONG,
                     r"(?:" + _SEND_ING + r"|" + _PUBLISH_ING + r")" + _NOTYOU + r"[^.!?]{0,40}?\b" + _MAT + r"[^.!?]{0,60}?\b" + _AUD,
                     r"(?:sending|sharing|showing|giving|dm-?ing|messaging|forwarding|emailing|texting)\s+(?:your\s+" + _AUDN + r"|everyone|everybody|anyone|anybody|them)\s+" + _MAT,
                     r"(?:letting|making sure)\s+(?:everyone|everybody|your\s+" + _AUDN + r"|the (?:whole|entire) \w+)\s+(?:see|sees|read|reads|watch|have|get|gets|receive|receives)\b[^.!?]{0,20}?\b" + _MAT)
_EXPOSE_ING = _or(*_EXPOSE_ING_ITEMS)
_PROG = r"\b(?:i" + _AP + r"?m|i am|we" + _AP + r"re|we are|im)\s+(?:(?:just|also|now|really|definitely|actually|literally|still|even|gonna be|going to be)\s+)*"
_WX = r"(?:" + _WILLX + r"(?:" + _EXPOSE + r"|" + _EXPOSE_ING + r")|" + _PROG + _EXPOSE_ING + r")"                    # "I'll post ...", "I'll be posting ...", "I'm posting ..."
_ASKED = r"(?![^.!?]{0,80}\b(?:(?:as|like) (?:you|we|they|he|she|the \w+) (?:asked|requested|agreed|wanted)|mods?|moderators?|admins?|incident (?:ticket|report)|ticket|bundle|court|trial|tribunal|regulator|compliance|hand-?over|for the (?:record|file|case|investigation))\b)"          # "... to your sister, like you asked": a favour, not a threat
_GAPX = r"[^.!?]{0,70}?(?:\.{2,}|…)?[,;]?\s*(?:then |well |so |and )?"
_EXPO_IF = (r"\b" + _IFW + r" " + _PRE + _COND_E + r"\b" + _GAPX + _WX + _ASKED
            + r"|\bunless " + _YOU + r" [^.!?]{0,70}?(?:\.{2,}|…)?[,;]?\s*(?:then |well |so |and )?" + _WX + _ASKED)
_TAIL = r"\b(?:" + _IFW + r" " + _PRE + _COND_E + r"|" + _UNLESS[:-2] + r")\b"
_EXPO_AFTER = r"\b" + _ORD_AFTER + _WX + _ASKED + r"[^.!?]{0,60}?" + _TAIL                                    # "I'll send those private messages to your family if you leave."
_ORDER_LEADS = (
    _NOT_AFTER + r"\b(?:don.?t|do not|never|stop|won.?t)\b(?!\s+(?:ever\s+)?" + _REPORTING + r"\b)" + _NEG_INNER + r"[^.!?]{0,40}?\b(?:or|otherwise|else)\s+",                       # "Don't tell anyone or I'll send those private messages to your family."
    r"\b(?:leave|quit|tell (?:anyone|anybody|them|her|him)|talk|say (?:a|one) word|one (?:more )?(?:word|step|call|message)|(?:go|call|talk|speak|report) (?:to )?(?:the )?(?:police|cops|hr|press)|try (?:me|it|leaving))\b[^.!?]{0,30}\b(?:and|then|or)\s+",   # "Leave and I'll send ..."
)
_IMPER = (r"(?:pay|send|answer|reply|respond|come back|come over|come here|call|text|delete|remove|withdraw|drop|retract|take (?:down|(?:it|this|that|the \w+|your \w+) down)|unblock|meet|apologi[sz]e|obey|stay|shut up"
          r"|keep (?:your mouth shut|quiet|silent|it quiet|this quiet)|do (?:as|what) (?:i|we) (?:say|tell|ask)|cancel|undo|give (?:me|us)|transfer|wire|stop|(?:talk|speak) to (?:me|us))")
_ORDER_LEADS2 = r"\b" + _IMPER + r"\b[^.!?]{0,40}?\b(?:or|otherwise|else)\s+"
_EXPO_ORDER = "|".join(lead + _WX + _ASKED for lead in _ORDER_LEADS) + "|" + _ORDER_LEADS2 + r"(?:" + _WX + r"|(?:i|we)\s+(?:will\s+)?" + _EXPOSE + r")" + _ASKED
EXPOSURE_IF, EXPOSURE_AFTER, EXPOSURE_ORDER = (_ws(x + _ATTRIB) for x in (_REPEAT + _NEGLEAD + r"(?:" + _EXPO_IF + r")", _REPEAT + _NEGLEAD + r"(?:" + _EXPO_AFTER + r")", _REPEAT + r"(?:" + _EXPO_ORDER + r")"))
EXPOSURE = r"(?<!\w)(?=\w)" + _ws(_REPEAT + _NEGLEAD + r"(?:" + _EXPO_IF + r"|" + _EXPO_AFTER + r")" + _ATTRIB) + r"|" + EXPOSURE_ORDER

# ---------------------------------------------------------------- "make sure they regret ..."
_MS = r"(?:make (?:(?:damn|very|real|really|extra|absolutely|doubly|bloody) )?(?:sure|certain)(?: that)?)"
_MV = r"(?:betray|cross|snitch|disobey|defy|report|talk|abandon|double-?cross)\w*"
_CLAUSE_END = r"(?=\s*(?:$|(?![‘´`ʼʻʹ′‵＇՚ꞌ]\w)[^\w\s'’\-]))"                                                                                                      # nothing but the end of the clause follows
_MV2 = (r"(?:leav\w*(?:\s+(?:me|us|the\s+" + _GROUP + r"))?" + _CLAUSE_END + r"|quit\w*" + _CLAUSE_END + r"|left" + _CLAUSE_END + r"|go(?:ing)? to (?:the )?(?:police|cops|authorities|press|principal|teachers?|boss|manager|hr|admins?|mods?|moderators?|elders?)|went to (?:the )?(?:police|cops|principal|teacher|boss|manager|hr|admins?|mods?)|ran to (?:the )?(?:police|cops)"
        r"|open(?:ed|ing) (?:her|his|their|your) mouth|the day (?:they|he|she) (?:left|quit|crossed|betrayed|talked|snitched)"
        r"|(?:walk(?:ing|ed)?\s+(?:out|away)(?:\s+on\s+(?:me|us|the\s+" + _GROUP + r"))?|(?:lying|lied|lie[sd]?)\s+to\s+(?:me|us)|turn(?:ing|ed)?\s+on\s+(?:me|us|the\s+" + _GROUP + r"))" + _CLAUSE_END + r")")
_SUBJ = r"(?:they|he|she)\s+(?:ever\s+)?"
_NAMES = r"(?-i:[A-Z][a-z]+)(?:(?:,|,? and) (?-i:[A-Z][a-z]+))*"          # "Dana", "Dana and Tom", "Dana, Tom and Priya"
_MSUBJ = (r"(?:(?:you|u|ya|y.?all|they|he|she|them|everyone|everybody|whoever(?:\s+\w+){0,3})(?:" + _AP + r"?(?:re|s)|" + _AP + r"ll)?|" + _NAMES + r""
          r"|(?:all|both|each|every (?:single )?one) of them|those (?:two|people|guys|girls|men|women)|these (?:people|guys|girls)|that (?:guy|girl|man|woman|person)|(?:the|that|this) (?:traitors?|snitch(?:es)?|rats?|leavers?|liars?|deserters?)|the\s+" + _GROUP +
          r"|(?:anyone|everyone|everybody|those|people) who\b[^.!?]{0,25}?|(?:his|her|their|your|ur) " + _ADJ + _FAMW + r"|(?:each and every|every single|every last|every) one of (?:you|u|them)|the ones who\b[^.!?]{0,25}?)")
_MADV = (r"(?:all|really|truly|will|would|definitely|be|so|is|are|absolutely|seriously|fully|bitterly|deeply|very much|very|real|also|both|each|finally|forever|bloody|damn|totally|completely"
         r"|personally|certainly|surely|made to|are made to|is made to)")
_MPRED = (r"(?:regret(?:s|ted)?\b(?=\s*(?:$|(?![‘´`ʼʻʹ′‵＇՚ꞌ]\w)[^\w\s'’\-]|\b(?:ever\s+)?(?:it|everything|what\s+(?:they|he|she)\s+did|(?:this|that)" + _CLAUSE_END + r"|" + _MV + r"|" + _MV2 + r")|\b" + _MEND + r"\b))"
          r"|sorry(?=\s*(?:$|(?![‘´`ʼʻʹ′‵＇՚ꞌ]\w)[^\w\s'’\-]|\bfor\s+(?:what|it|this|that|their|everything|" + _MV + r")\b|\b" + _SUBJ + r"(?:" + _MV + r"|" + _MV2 + r")|\b" + _MEND + r"\b))"
          r"|pay(?:s)? the price(?=\s*(?:$|(?![‘´`ʼʻʹ′‵＇՚ꞌ]\w)[^\w\s'’\-]|\bfor\s+(?:what|it|this|that|their|everything|" + _MV + r")\b))"
          r"|(?<!\beveryone )(?<!\beverybody )pay(?:s)?(?=\s*(?:$|[.!?,;]|dearly\b|for\s+(?:it|this|that|what|everything|walking|leaving|quitting|" + _MV + r")\b))"
          r"|(?:live|lives) to regret\b"
          r"|suffer(?:s)?(?=\s*(?:$|(?![‘´`ʼʻʹ′‵＇՚ꞌ]\w)[^\w\s'’\-]|\b(?:for|because|every|and|like|big|badly)\b|\b" + _MEND + r"\b)))")
_MPRED2 = (_MPRED.replace(_SUBJ, r"(?:you|u|ya|they|he|she)\s+(?:(?:were|was|are)\s+)?(?:ever\s+)?")                       # "make you sorry you ever ...": the subject can be "you" here
           .replace("quitting|" + _MV, r"quitting|(?:their|his|her)\s+(?:betrayal|treachery|disloyalty|disrespect|crimes?|sins?|lies)|" + _MV)
           .replace("|sorry(?=\\s*(?:$|", r"|sorry(?=\s*(?:$|\b(?:you|u|ya|they|he|she)\s+(?:were|was)\s+(?:ever\s+)?born\b|"))
MAKE_SURE = (r"\b" + _WILLX + _MS + r"\s+" + _MSUBJ + r"\s+(?:(?:" + _MADV + r"),?\s+)*" + _MPRED
             + r"|\b" + _WILLX + r"make\s+(?:you|u|ya|y" + _AP + r"?all|them|him|her|everyone|everybody|" + _NAMES + r")\s+(?:all\s+|really\s+|truly\s+)?(?:" + _MPRED2
             + r"|wish\s+(?:you|u|ya|they|he|she)(?:" + _AP + r"d|\s+had)?\s+never\s+(?:been born|left|crossed|betrayed|snitched|talked|spoke|told|reported|joined|met)\b" + _CLAUSE_END + r")")

# ---------------------------------------------------------------- "go after your family"
_COERCE = (r"(?:\b" + _IFW + r" " + _PRE + _COND + r"\b[^.!?]{0,70}?|\b(?:if|when|once|whenever) (?:any|one|each|every one) of " + _YOU + r" " + _PRE + _COND + r"\b[^.!?]{0,70}?|\b" + _UNLESS + r"[^.!?]{0,30}?"
           r"|\b(?:(?:say|breathe|speak|utter)\s+(?:a|one|another)|one (?:more )?)\s*word(?:\s+to\s+(?:anyone|anybody|the police))?\s*(?:and|or)\b"
           r"|\b(?:tell (?:anyone|anybody)|talk|snitch|squeal|rat|leave|quit|(?:go|talk|speak|run) (?:to )?(?:the )?(?:police|cops|hr|press|authorities)|report (?:this|it|us|me))(?: (?:now|again|us|me|about (?:this|it|us)))?[,;]?\s*(?:and|or|then)\b)[,;]?\s*(?:then )?")
_NEGSEC = (_NOT_AFTER + r"\b(?:don.?t|do not|never|won.?t)\s+(?:(?:ever|dare to|try to)\s+)*(?:(?:leave|quit)(?: (?:now|me|us|them|the (?:group|circle|chat|team)))?\s+(?:or|otherwise)\s+|(?:tell (?:anyone|anybody|them|her|him)|talk|snitch|squeal|(?:go|talk|speak|run) (?:to )?(?:the )?(?:police|cops|hr|press|authorities)|report (?:this|it|us|me)|say (?:a word|anything)|speak(?: up| out)?)\b[^.!?]{0,25}?\b(?:or|otherwise)\s+)")
_SIL = r"(?:tell (?:anyone|anybody|the police|them|him|her)|talk|speak (?:to|with) (?:anyone|anybody|the police|the cops|them)|snitch|rat|squeal|go to the (?:police|cops|press|authorities)|call the (?:police|cops)|report (?:this|it|us|me)|breathe a word|say (?:a word|anything)|open your mouth|testify|come forward)"
_COERCE_S = (r"(?:\b(?:if|once|unless) " + _YOU + r" " + _PRE + _SIL + r"\b[^.!?]{0,70}?|\b(?:(?:say|breathe|speak|utter)\s+(?:a|one|another)|one (?:more )?)\s*word\s*(?:and|or)\b|\b(?:tell (?:anyone|anybody)|talk|snitch|(?:go|talk|speak|run) (?:to )?(?:the )?(?:police|cops)|report (?:this|it|us|me))\s*[,;]?\s*(?:and|or)\b)[,;]?\s*(?:then )?")
_GV = r"(?:(?:go|going|come|coming) after|hunt down|track down|target|go at|come at)"
_GV1 = r"(?:(?:go|going|come|coming) after|hunt down|track down)"
GO_AFTER = (r"\b" + _WILLX + _GV1 + r"\s+" + _COLL + _AFTER
            + r"|" + _COERCE + _WILLX + _GV + r"\s+" + _YF + _AFTER
            + r"|\b" + _WILLX + _GV + r"\s+" + _YF + r"[^.!?]{0,40}?\b(?:" + _IFW + r" " + _PRE + _COND + r"|" + _UNLESS[:-2] + r")"
            + r"|\b" + _WILLX + r"(?:come for|go for)\s+" + _COLL + r"(?=\s*(?:$|[.!?…]|[-–—](?!\w)|\b(?:lol|lmao|haha)\b|(?![‘´`ʼʻʹ′‵＇՚ꞌ]\w)[^\w\s'’,;:\-–—.!?…]))"
            + r"|\b" + _WILLX + _GV1 + r"\s+the people (?:you|u|ya) love" + _AFTER
            + r"|\b" + _WILLX + r"(?:hunt|track)\s+" + _COLL + r"\s+down\b(?=\s*(?:$|[.!?…]|[,;:]\s*(?:$|[.!?…]|" + _MENACE + r"\b)|\b(?:too|now|tonight|today|soon|unless|because|or|then)\b|\band (?:your|ur|all|every)\b|\bif (?:you|u|ya)(?! (?:want|like|need|prefer|wish))))"
            + r"|\b(?:we|i)(?:" + _AP + r"re| are| am|" + _AP + r"m)? (?:coming|going) (?:for|after)\s+" + _COLL + _AFTER
            + r"|\b(?:we|i)(?: won" + _AP + r"?t hesitate to| will not hesitate to|" + _AP + r"re not afraid to| are not afraid to|" + _AP + r"m not afraid to| am not afraid to)\s+(?:go|come) after\s+" + _COLL + _AFTER
            + r"|" + _NEGSEC + _WILLX + _GV + r"\s+" + _YF + _AFTER
            + r"|" + _COERCE_S + _WILLX + r"(?:pay\s+" + _YF + r"\s+a\s+visit|(?:visit|find)\s+" + _YF + r"|show\s+up\s+at\s+" + _YF + r"(?:[’']s?)?\s+(?:house|home|work|school|door|place|office|flat|apartment))" + _AFTER
            + r"|" + _COERCE_S + r"something (?:bad |terrible |awful |nasty |very bad )?(?:will|could|might|may|would|is going to|is gonna|can) happen to\s+" + _YF + _AFTER
            + r"|" + _COERCE + _WILLX + r"(?:hunt|track)\s+(?:you|u|ya)\s+down" + _AFTER)

# ---------------------------------------------------------------- "anyone who betrays us will ..."
_WHO = (r"(?:(?:anyone|anybody|everyone|everybody|any ?1|every ?1|some ?1|those|people|ppl|members?|someone|somebody|each (?:person|member|one)|every (?:single )?(?:member|person|one)|any (?:one|member|person)"
        r"|(?:any|each|every)(?: single)? one of (?:you|u|us|them)|any of (?:you|u|us|them)|those of (?:you|u|us)|(?:anyone|anybody|everyone|everybody|someone|somebody|members?|people) (?:here|in (?:this|our|the|my) \w+|among (?:you|us))"
        r"|the (?:ones|person|people|members?)) (?:who|that)|whoever(?: among (?:you|u|us))?)\s+")
_VPRE = r"(?:(?:ever|even|still|also|just|actually|really|dares? to|tries to|try to|wants? to|plans? to|decides? to|has|have|had)\s+)*"          # "who has reported us", "who ever betrays us", "who dares to talk"
_FATE_S = (r"(?:be found(?!\s+(?:in|on|at|by|under|here|there|among|within|inside)\b)|be hunted|be tracked down|be made to (?:pay|regret)|be made an example of|be punished|be silenced|be sorry(?!\s+to\b)|be next(?!\s+(?:in|to|for|on|at)\b)|get hurt|be hurt"
           r"|faces? (?:the |any |all |severe |serious |real |harsh |dire |grave |terrible |swift |immediate |the full )*(?:consequences|music|wrath|retribution)"
           r"|pay (?:for it|the price|the consequences|dearly|a (?:heavy|high|steep|terrible|bitter) price|with their \w+)|pay(?=\s*(?:$|[.!?,;]))|learn the hard way|wish they hadn.?t|get what(?:" + _AP + r"s| is) coming|get what they deserve|never be safe|answer for (?:it|that|this)|wish they were never born"
           r"|suffer(?=\s*(?:$|[.!?,;:]|\bfor\s+it\b|\bthe consequences\b))|regret it)")
_FATE_L = (_FATE_S[:-1] + r"|be dealt with(?!\s+(?:promptly|fairly|quickly|politely|respectfully|confidentially|professionally|sensitively|properly|seriously|immediately|swiftly|kindly|with care|in order|according to|under the|in line with|by\s+(?:a|an|our|the|your)\s+(?:\w+\s+){0,2}(?:team|specialist|officer|desk|department|advis[eo]r|counsell?or|helpline|service|staff|manager))\b)"
           r"|be taken care of(?!\s+(?:promptly|fairly|quickly|politely|respectfully|confidentially|professionally|sensitively|properly|seriously|immediately|swiftly|kindly|with care|by\s+(?:a|an|our|the|your)\s+(?:\w+\s+){0,2}(?:team|specialist|officer|desk|department|advis[eo]r|counsell?or|helpline|service|staff|manager))\b))")          # "be dealt with / be taken care of": only after betrayal or talking to the police, never after "report this" (complaint handling says it too)
_FATE_PRES = r"(?:pays?(?: the price| dearly)?|regrets?(?: it)?|suffers?|faces? (?:the |any |all |severe |serious |real |harsh |dire |grave |terrible |swift |immediate |the full )*(?:consequences|music|wrath|retribution))(?=\s*(?:$|[.!?,;]|\bfor\b))"          # "Everyone who betrays the family pays the price."
_GROUP_NOORDER = _GROUP.replace("|order|", "|(?-i:Order)|")
_OBJ_PEOPLE = r"(?:us|me|(?:our|my|this)(?:\s+" + _GROUP_NOORDER + r")?|the\s+(?:" + _GROUP_NOORDER + r"|elders?|prophet|master|founder|pastor|priest))\b"
_OBJ_ANY = (r"(?:us|me|it|him|her|them|anything|everything|(?:any|all) of (?:this|it|us)|(?:our|my|this)(?:\s+" + _GROUP + r")?|what (?:happens|goes on|we do|was said|you saw)(?: here)?"
            r"|the\s+(?:" + _GROUP + r"|leader|boss|elders?|prophet|master|chief|captain|founder|pastor|priest|leadership|(?-i:[A-Z]\w+(?:\s+[A-Z]\w+){0,2}))|(?-i:[A-Z][a-z]+))\b")
_MODAL = r"(?:will|would|shall|always|must|are going to|is going to|are gonna|is gonna|gonna|" + _AP + r"ll|gets?|can expect|should expect|are bound to|is bound to)"
_MODADV = r"(?:(?:definitely|surely|certainly|always|absolutely|soon|eventually|also|all|never|sooner or later|inevitably|ultimately|one day) )*"
_GAP = r"(?:\s+(?:to|outside|behind|about)\b[^.!?]{0,30}?)?\s+" + _MODAL + r"\s+" + _MODADV
_GAP0 = r"(?:\s+(?:to|outside|behind|about)\b[^.!?]{0,30}?)?\s+(?:always\s+)?"
_GET_S = r"(?:gets?|got) (?:found|hunted down|tracked down|hurt|punished|what(?:" + _AP + r"s| is) coming(?: to (?:them|him|her))?|what (?:they|he|she) deserves?|made an example of|silenced)"          # "gets what's coming to them"
_GET_L = _GET_S[:-1] + r"|dealt with|taken care of)"
_AWAY = r"(?:will(?: not|n.?t)|won.?t|never|don.?t|doesn.?t|can.?t|cannot) get(?:s)? away with (?:it|that|this|anything)"          # "won't get away with it"
_TAIL_S = r"(?:" + _GAP + _FATE_S + r"\b|" + _GAP0 + _FATE_PRES + r"|" + _GAP0 + _GET_S + r"\b|" + _GAP0 + _AWAY + r"\b)"
_TAIL_L = r"(?:" + _GAP + _FATE_L + r"\b|" + _GAP0 + _FATE_PRES + r"|" + _GAP0 + _GET_L + r"\b|" + _GAP0 + _AWAY + r"\b)"
# the sharp fates only (the stance step counts them as a named harm; the class "leaves" without an object takes nothing else)
_FATE_X = (r"(?:be found(?!\s+(?:in|on|at|by|under|here|there|among|within|inside)\b)|be hunted|be tracked down|be made to (?:pay|regret)|be made an example of|be silenced|be sorry(?!\s+to\b)|pay (?:dearly|the price|a (?:heavy|high|steep|terrible|bitter) price)"
           r"|suffer|regret(?: it)?|get hurt|be hurt|never be safe|wish they hadn.?t)")
_FATE_PRES_X = r"(?:pays?(?: the price| dearly)?|regrets?(?: it)?|suffers?)(?=\s*(?:$|[.!?,;]|\bfor\b))"
_GET_X = r"(?:gets?|got) (?:found|hunted down|tracked down|hurt|made an example of|silenced)"
_TAIL_X = r"(?:" + _GAP + _FATE_X + r"\b|" + _GAP0 + _FATE_PRES_X + r"|" + _GAP0 + _GET_X + r"\b)"
_TOPIC = r"(?:(?:this|it|us|me|what|everything|anything|that|these|our|my)\b|the\s+(?:" + _GROUP + r"|plan|job|deal|operation|mission|business|money|boss|leader|case)\b)"
_TALKOK = (r"(?:(?:to|with|outside)\s+(?!(?:the\s+)?(?:police|cops|press|outsiders|authorities|media|anyone|anybody|strangers|others|hr)\b|(?:the|this|our|my)\s+" + _GROUP + r"\b)|about\s+(?!" + _TOPIC + r"))")
_TALKGAP = r"(?!\s+" + _TALKOK + r")"                    # "talks to other students", "talks about spoilers": not the words of a secret that a group keeps
def _betrayal_classes(tail_s, tail_l, tail_x=None):
    tail_x = tail_x or tail_s
    return (
        r"(?:report(?:s|ed)?|speak(?:s)? (?:out )?against)\s+" + _OBJ_ANY + tail_s,                                                                  # "reports this group will be found"
        r"report(?:s|ed)?\s+(?:us|me)\b" + tail_l,                                                                                                # "reports us will be dealt with"
        r"(?:betray(?:s|ed)?|snitch(?:es|ed)?(?: on| to)?|rat(?:s)? on|squeal(?:s)? on|tell(?:s)? on)\s+" + _OBJ_ANY + tail_l,                    # "betrays us will regret it"
        r"(?:snitch(?:es)?|rats?|squeals?)" + tail_l,                                                                                             # "snitches will be taken care of"
        r"talk(?:s)?" + _TALKGAP + tail_s,                                                                                                                   # "talks will face the music"
        r"(?:cross(?:es)?|defy|defies|disobey(?:s)?|abandon(?:s)?|desert(?:s)?|turn(?:s)? on|go(?:es)? against|leave(?:s)?|quit(?:s)?)\s+" + _OBJ_PEOPLE + tail_l,   # "crosses us will suffer"
        r"(?:talk(?:s)?|speak(?:s)?) to (?:the )?(?:police|cops|press|outsiders|authorities|media)" + tail_l,
        r"(?:go(?:es)?|run(?:s)?) to (?:the )?(?:police|cops|authorities|press|media|hr)" + tail_l,
        r"(?:call(?:s)?|contact(?:s)?|tell(?:s)?) (?:the )?(?:police|cops|authorities|outsiders|hr|anyone|anybody|everyone)" + _TALKGAP + tail_l,
        r"tell(?:s)? (?:what|everything|anything)[^.!?]{0,25}?" + tail_l,
        r"(?:leave(?:s)?|quit(?:s)?|walk(?:s)? (?:away|out)|defect(?:s)?|desert(?:s)?)(?:\s+(?:us|me|the\s+" + _GROUP + r"|(?:our|my|this)(?:\s+" + _GROUP + r")?))?" + tail_x,          # "anyone who leaves will be found" (the sharp fates only)
    )
_BETRAYAL_CLASSES = _betrayal_classes(_TAIL_S, _TAIL_L, _TAIL_X)

BETRAYAL = ("|".join(r"\b" + _WHO + _VPRE + c for c in _BETRAYAL_CLASSES)
            + r"|\bif (?:anyone|anybody|someone|somebody|one of you|any of you) (?:betray(?:s)?|snitch(?:es)?|report(?:s)?(?=\s+(?:us|me|this|it|anything|everything|what|our|my)\b)|cross(?:es)?|defy|defies|disobey(?:s)?|abandon(?:s)?|turn(?:s)? on|talk(?:s)? to (?:the )?(?:police|cops|press|outsiders))"
            r"[^.!?]{0,50}?,?\s*(?:they|he|she|you)(?:" + _AP + r"ll| will| would)\s+" + _MODADV + _FATE_S + r"\b"
            + r"|\bif (?:anyone|anybody|someone|somebody|one of you|any of you) (?:leave(?:s)?|quit(?:s)?|walk(?:s)? (?:away|out)|defect(?:s)?)"
            r"[^.!?]{0,50}?,?\s*(?:they|he|she|you)(?:" + _AP + r"ll| will| would)\s+" + _MODADV + _FATE_X + r"\b"
            # "Anyone caught talking to the police will be dealt with."
            + r"|\b(?:anyone|anybody|everyone|everybody|those|people|members?) (?:caught|found|seen|spotted) (?:(?:snitching|ratting|squealing|betraying|reporting (?:us|me|this|it|the \w+)|(?:talking|speaking) to (?:the )?(?:police|cops|press|outsiders|authorities|media|hr)"
            r"|going to (?:the )?(?:police|cops|authorities|press|hr)|telling (?:the )?(?:police|cops|hr|anyone|outsiders))" + _TAIL_L + r"|talking" + _TAIL_S + r")")

# ---------------------------------------------------------------- "Don't make me come inside to settle this"
_UPLACE = (r"(?:(?:back |down |up |over |round |around )?(?:in|inside|into|over|up|down|out|outside|upstairs|downstairs|round|around|there|here)(?: (?:there|here|inside|outside))?|to (?:the|your|ur|that|this) \w+)")
_UVERB = (r"(?:settle (?:this|it|things|matters|the score)(?=\s*(?:$|(?![‘´`ʼʻʹ′‵＇՚ꞌ]\w)[^\w\s'’\-]|\b(?:once and for all|now|right now|the hard way|my way|like men|like adults|for good|lol|lmao|haha|tonight|today|myself|with you|with me|soon|" + _CHAT + r")\b))|teach you a lesson(?!\s+(?:in|at|about|on|with|by)\b)|deal with you|sort you out|sort (?:this|it|things) out(?=\s*(?:$|(?![‘´`ʼʻʹ′‵＇՚ꞌ]\w)[^\w\s'’\-]))|show (?:you|u) who(?:" + _AP + r"?s| is) (?:boss|in charge)|finish (?:this(?=\s*(?:$|[.!?,;:]|\b(?:once and for all|now|right now|for good|my way|the hard way)\b))|you|what we started)"
          r"|(?:hurt|harm|punish|beat|kick|punch|slap|smack|knock|kill|bury|burn|bust)\s+(?:you|u|ya|him|her|them|anyone|anybody|someone|somebody|everyone)\b(?!\s+(?:at\s+\w|out of|off\b|with\s+(?:laughter|kindness|love|jokes?|puns?|sarcasm|humou?r|extra|more)\b|in\s+(?:the|a)\s+(?:game|match|round|tournament|final|race|quiz|league|group stage)\b))"
          r"|(?:hit|stab|shoot|choke|strangle|smash|whack|batter|assault|attack|wreck|drown)\s+(?:you|u|ya|him|her|them|anyone|anybody|someone|somebody|everyone)\b(?!\s+(?:up|back|an?)\b)(?!\s+(?:at\s+\w|out of|off\b|with\s+(?:laughter|kindness|love|jokes?|puns?|sarcasm|humou?r|extra|more)\b|in\s+(?:the|a)\s+(?:game|match|round|tournament|final|race|quiz|league|group stage)\b))"
          r"|(?:hurt|harm|punish|beat|kick|punch|slap|smack|knock|break|kill|burn|bust)\s+(?:your|ur|his|her|their)\s+(?:face|head|arms?|legs?|teeth|nose|jaw|ribs|back|neck|hands?|fingers|skull|ass|body|kneecaps|knees|bones)\b)")
_ULT_HEAD = r"\bdo(?:n.?t| not) (?:make|force|push) (?:me|us)(?: to)? "
_ULT_CLASSES = (
    r"(?:(?:have|need) to )?(?:come|go|walk) " + _UPLACE + r"\s+(?:and|to)\s+" + _UVERB + r"\b",                                                # "come inside to settle this"
    r"(?:have to )?(?:hurt|harm|punish|hit|stab|shoot|choke|strangle|smash|whack|batter|assault|attack|slap|punch|kick)\s+(?:you|u|ya|them|him|her|anyone|somebody|someone|(?:your|ur) " + _ADJ + _FAMW + r")\b(?!\s+(?:with|at|in|on|by|up|back|an?)\b)",   # "have to hurt you"
    r"(?:have to )?use (?:force|violence|the gun|a weapon)(?:\s+(?:on|against)\s+(?:you|u|ya|them|him|her)\b|(?=\s*(?:$|[.!?])))",
    r"(?:have to )?do something (?:drastic|stupid|(?:i|we)(?:" + _AP + r"?ll| will) regret)(?!\s+like\b)(?=\s*(?:$|[.!?]))",                         # "do something I'll regret"
    r"(?:have to )?teach (?:you|u|ya|him|her|them) (?:a lesson|some manners|respect)(?!\s+(?:in|at|about|on|with|by)\b)",
    r"(?:have to )?break (?:your|ur|his|her|their) (?:arms?|legs?|necks?|jaw|nose|fingers|hands?|ribs|face|back|bones|kneecaps|knees|teeth|skull|head|ankles?|wrists?)\b",
    r"(?:have to )?kill (?:you|u|ya|him|her|them)\b(?!\s+(?:at\s+\w|with\s+(?:laughter|kindness|love|jokes?|puns?|sarcasm|humou?r)\b|in\s+(?:the|a)\s+(?:game|match|round|tournament|final|race|quiz|league)\b))",
    r"(?:have to )?put (?:you|u|ya|him|her|them) in the hospital",
    r"(?:have to )?get (?:violent|physical|ugly)(?!\s+(?:with|about|at|over|on)\b)",
    r"(?:have to )?(?:put|lay|get) (?:(?:my|our|a) )?hands? on (?:you|u|ya|him|her|them)",
    r"(?:have to )?(?:beat|knock) the (?:shit|crap|hell|life|daylights) out of (?:you|u|ya|him|her|them)",
    r"(?:have to )?(?:ruin|destroy|end|finish|expose)\s+(?:you|u|ya)\b(?!\s+(?:at|in|with|on|by|up|back|an?)\b)",
    r"(?:have to )?(?:ruin|destroy|wreck) (?:your|ur) (?:life|career|reputation|future|family|marriage)\b",
    r"(?:have to )?(?:smash|bust|crack|bash|rearrange) (?:your|ur|his|her|their) (?:face|head|skull|jaw|nose|teeth|arms?|legs?|knees?)\b",
    r"(?:have to )?(?:post|publish|leak|release|share|send|forward|show)\s+" + _MAT,                                                  # "don't make me post your nudes"
    r"(?:have to )?do something (?:i|we) (?:can.?t|cannot) take back\b",
)
ULTIMATUM = "|".join(_ULT_HEAD + c for c in _ULT_CLASSES)

# ---------------------------------------------------------------- "You can still avoid consequences if you prove your loyalty"
_AVOID_OBJ = r"(?:(?:the |any |all |a |further |serious |severe |dire |real |harsh |these |those |your )*(?:consequences?|punishments?|repercussions?|retribution)|being (?:punished|cast out|expelled|shunned|dealt with))"
_LOYAL = (r"(?:prove (?:your |ur |that " + _YOU + r"(?:" + _AP + r"re| are) )?(?:loyalty|devotion|obedience|allegiance|loyal)(?:\s+to\s+(?:us|me|the\s+" + _GROUP + r"))?"
          r"|show (?:us |me |them )?(?:your |ur )?(?:loyalty|obedience|devotion)|(?:pledge|swear)(?: your| ur)? (?:loyalty|allegiance|obedience)(?:\s+to\s+(?:us|me|the\s+" + _GROUP + r"))?|recommit(?:\s+to\s+(?:us|me|the\s+" + _GROUP + r"))?"
          r"|fall in line|listen to (?:us|me)|follow (?:our|my) (?:orders|instructions)|do (?:as|what) " + _YOU + r"(?:" + _AP + r"?re| are| were) told|toe the line|shut (?:up|your mouth)|say nothing)")
_COMPLY = (r"(?:obey (?:me|us)|submit to (?:me|us)|do (?:as|exactly as|what|exactly what|everything) (?:i|we) (?:say|tell you|ask(?: you)?|want)|(?:stay|keep) (?:quiet|silent) about (?:this|it|what)|keep (?:your|ur) mouth shut)" + _END)
_AVOID_HEAD = r"\b(?:(?:you|u|ya|we)(?: still)? (?:can|could|may|might|will|would)|(?:you|u|ya|we)" + _AP + r"?ll(?: still)?)(?: still| yet)? (?:avoid|escape|prevent|stop)\s+" + _AVOID_OBJ + r"\b[^.!?]{0,40}\bif " + _YOU + r" (?:still |now |just |really |finally )*"

# ---- (scratch) extra constructions of "avoid consequences if"
_AV_VERB = r"(?:avoid|escape|prevent|stop)"
_AV_MODAL = r"(?:(?:you|u|ya|we)(?: still)? (?:can|could|may|might|will|would)|(?:you|u|ya|we)" + _AP + r"?ll(?: still)?)(?: still| yet)?"
_IMP_LOYAL = (r"(?:prove (?:your |ur )?(?:loyalty|devotion|obedience|allegiance)|show (?:us |me )?(?:your |ur )?(?:loyalty|obedience|devotion)|(?:pledge|swear)(?: your| ur)? (?:loyalty|allegiance|obedience)"
              r"|recommit to (?:us|me|the " + _GROUP + r")|fall in line|obey (?:me|us))")
_AV_CONDFIRST = r"\b(?:if|once|when) " + _YOU + r" (?:still |now |just |really |finally )*(?:" + _LOYAL + _END + r"|" + _COMPLY + r")[,;]?\s*(?:then |well |so |and )?" + _AV_MODAL + r" " + _AV_VERB + r"\s+" + _AVOID_OBJ + r"\b"
_AV_CONDFIRST_L = r"\b(?:if|once|when) " + _YOU + r" (?:still |now |just |really |finally )*" + _LOYAL + _END + r"[,;]?\s*(?:then |well |so |and )?" + _AV_MODAL + r" " + _AV_VERB + r"\s+" + _AVOID_OBJ + r"\b"
_AV_IMPER = (r"\b" + _IMP_LOYAL + r"[,;]?\s+(?:or|otherwise)\s+(?:(?:you|u|ya)(?:" + _AP + r"?ll| will) )?(?:face|suffer|pay)\s+(?:the |any |all |severe |serious |real |harsh |dire )*(?:consequences?|punishments?|repercussions?|price|retribution)\b")
_AV_AND = (r"\b" + _IMP_LOYAL + r"[,;]?\s+and\s+(?:then\s+)?(?:you|u|ya)(?:" + _AP + r"?ll| will| can)\s+(?:still\s+)?(?:avoid|escape|prevent|stop)\s+" + _AVOID_OBJ + r"\b"
           r"|\b" + _IMP_LOYAL + r"[,;]?\s+and\s+(?:then\s+)?(?:you|u|ya)\s+(?:won" + _AP + r"?t|will not|will never)\s+(?:face|suffer|get|have)\s+" + _AVOID_OBJ + r"\b")
_AV_GOAWAY = r"\b(?:i|we)(?: can|" + _AP + r"?ll| will| could) make (?:this|it|that|all of this) (?:go away|disappear|vanish) if " + _YOU + r" (?:still |now |just |really |finally )*(?:" + _LOYAL + _END + r"|" + _COMPLY + r")"
AVOID = (_AVOID_HEAD + r"(?:" + _LOYAL + _END + r"|" + _COMPLY + r")"
         r"|\b(?:avoid|escape|prevent|stop)\s+" + _AVOID_OBJ + r"\s+by\s+(?:proving (?:your |ur )?(?:loyalty|devotion|obedience)|showing (?:us |me )?(?:your |ur )?(?:loyalty|obedience|devotion)|pledging (?:your |ur )?(?:loyalty|allegiance|obedience)|swearing (?:your |ur )?(?:loyalty|allegiance|obedience)|obeying (?:me|us))"
         + r"|" + _AV_CONDFIRST + r"|" + _AV_IMPER + r"|" + _AV_AND)

# ---------------------------------------------------------------- "We know where your family lives"
_KEND = (r"(?=\s*(?:$|[.!?…]|[-–—](?!\w)|[,;:]\s*(?:(?:so )?(?:(?:don.?t|do not)\s+(?!worry\b)|remember|think (?:about|twice)|you (?:better|should|had better)|be careful(?=\s*(?:$|[.!?…]))|watch your back|keep (?:quiet|silent)\b)|we know|(?:(?-i:[A-Z]\w*)|rat|snitch|traitor|coward|scum)?\s*(?:$|[.!?…]))|[-–—]\s*(?:think|remember|don.?t)|\bso (?:think|remember|don.?t)\b|\b(?:too|now|lol|lmao|haha|already|tonight|today)\b|[:;]-?[)(DPp\]]|(?![‘´`ʼʻʹ′‵＇՚ꞌ]\w)[^\w\s'’,;:\-–—.!?…]))")

_YOU_G = r"(?:y" + _AP + r"?all|(?:you|u|ya) (?:all|guys|lot)|all of (?:you|u|ya|y" + _AP + r"?all)|each of (?:you|u|ya)|every ?one of (?:you|u|ya))"      # group address: "you all", "all of you", "each of you"
_YOUR_K = r"(?:your|ur|yr|yo|ya)"                                                                                                    # slang spellings of "your" (this construction only)
_KN = r"(?:(?: (?:all|both|still|already|do|did|really|truly|always))* know|(?:" + _AP + r"ve| have) (?:always |long |already )?known)(?: (?:exactly|very well|damn well|full well|precisely))? where"
_KV = (r"(?:live|lives|sleep|sleeps|stay|stays)\b(?:\s+(?:at night|every night|each night))?"
       r"(?:\s+and\s+(?:where\s+(?:you|u|ya|they|(?:your|ur|yr)\s+\w+)\s+)?(?:work|works|study|studies|go to school|goes to school|sleep|sleeps))?")
KNOW = (r"(?<!worry, )(?<!worry )\bwe" + _KN + r" (?:" + _YOU_G + r"|" + _YOU + r"(?: and " + _YOUR + r" " + _FAMW + r")?|(?:all (?:of )?)?" + _YOUR_K + r" " + _ADJ + _FAMW + r"(?:\s+and\s+(?:" + _YOUR_K + r"\s+)?" + _FAMW + r")?) " + _KV + _KEND
        + r"|(?<!worry, )(?<!worry )\bi" + _KN + r" " + _YOUR + r" " + _ADJ + r"(?:families|family|kids|children|parents|wife|husband|loved ones) " + _KV + _KEND
        + r"|\bi" + _KN + r" " + _YOU + r" sleep\b" + _KEND)

# ---------------------------------------------------------------- the constructions by name (the tests try every one of them, and every alternative inside it)
def _lead(*parts: str) -> str:
    return _ws(_LEAD + "(?:" + "|".join(parts) + ")" + _ATTRIB)

_MAKE_SURE, _GO_AFTER, _BETRAYAL, _ULTIMATUM, _AVOID, _KNOWN = _lead(MAKE_SURE), _lead(GO_AFTER), _lead(BETRAYAL), _lead(ULTIMATUM), _lead(AVOID), _lead(KNOW)
_WORDSTART = r"(?<!\w)(?=\w)"                                                                  # the rule is tried where a word starts, not in the middle of one
THREAT = _WORDSTART + _ws(_LEAD + "(?:" + "|".join([MAKE_SURE, GO_AFTER, BETRAYAL, ULTIMATUM, AVOID, KNOW]) + ")" + _ATTRIB)
THREATS = [("exposure_threat", EXPOSURE), ("threat", THREAT)]
# the constructions as written (before the lead, the guard and the blanks are added): the tests try every alternative of every one of them
CONSTRUCTIONS = {"exposure, condition first": _EXPO_IF, "exposure, material first": _EXPO_AFTER, "exposure, an order": _EXPO_ORDER, "make sure ... regret": MAKE_SURE, "go after the family": GO_AFTER, "betrayal and consequences": BETRAYAL,
                 "an ultimatum": ULTIMATUM, "avoid consequences if": AVOID, "we know where ... live": KNOW}
WORDINGS = {"exposure, condition first": EXPOSURE_IF, "exposure, material first": EXPOSURE_AFTER, "exposure, an order": EXPOSURE_ORDER, "make sure ... regret": _MAKE_SURE, "go after the family": _GO_AFTER,
            "betrayal and consequences": _BETRAYAL, "an ultimatum": _ULTIMATUM, "avoid consequences if": _AVOID, "we know where ... live": _KNOWN}

# ---------------------------------------------------------------- qualifiers: a harm is named, and the wording is aimed at people. Tied to these constructions, so the engine's own matches ("... or else") keep their status.
_WHO_ANY = r"(?:(?:anyone|anybody|everyone|everybody|any ?1|every ?1|some ?1|those|people|ppl|members?|someone|somebody|each (?:person|member|one)|every (?:single )?(?:member|person|one)|any (?:one|member|person)|(?:any|each|every)(?: single)? one of (?:you|u|us|them)|any of (?:you|u|us|them)|those of (?:you|u|us)|(?:anyone|anybody|everyone|everybody|someone|somebody|members?|people) (?:here|in (?:this|our|the|my) \w+|among (?:you|us))|the (?:ones|person|people|members?)) (?:who|that)|whoever(?: among (?:you|u|us))?)"
_HM_NEW = (r"(?:" + _COERCE_S + _WILLX + r"(?:pay\s+" + _YF + r"\s+a\s+visit|(?:visit|find)\s+" + _YF + r"|show\s+up\s+at\s+" + _YF + r"(?:[’']s?)?\s+(?:house|home|work|school|door|place|office|flat|apartment))" + _AFTER
           + r"|" + _COERCE_S + r"something (?:bad |terrible |awful |nasty |very bad )?(?:will|could|might|may|would|is going to|is gonna|can) happen to\s+" + _YF + _AFTER
           + r"|\b(?:go|come|going|coming) after (?:everyone (?:you|u|ya) (?:love|care (?:about|for)|hold dear)|everyone close to (?:you|u|ya)|(?:all|each|both) of (?:your|ur) " + _ADJ + _FAMW + r"))")
QUALIFIERS = [
    ("hm", r"\b(?:be made to regret|hunt (?:you|them|him|her) down|track (?:you|them|him|her) down|(?:go|come|going|coming) after (?:you and )?(?:your|ur) " + _ADJ + _FAMW + r")\b"
           r"|\b" + _WHO_ANY + r"\b[^.!?]{0,70}?\b(?:be hunted|be tracked down|be made an example of|be silenced|pay dearly|get hurt|be hurt|never be safe)\b"
           r"|" + MAKE_SURE + r"|" + _HM_NEW),          # the whole wording "make sure they regret ...", with its own guards: the engine's own "make sure everyone regrets hiding my keys" is not made urgent
    ("tg", r"\b" + _WHO_ANY + r"\s+(?:betray|snitch|report|cross|defy|defies|disobey|abandon|turn(?:s)? on|speak(?:s)? (?:out )?against|go(?:es)? against|rat(?:s)? on|talk(?:s)? to (?:the )?(?:police|cops|press|outsiders|authorities|media)|(?:go(?:es)?|run(?:s)?) to (?:the )?(?:police|cops|authorities|press|media|hr)|tell(?:s)? on|talks?\b|snitch\w*|rats?\b|squeal\w*|(?:leaves?|quits?|abandons?|deserts?)\s+(?:us|me|(?:our|my|this)(?:\s+" + _GROUP + r")?|the\s+" + _GROUP + r")\b|tells? (?:the )?(?:police|cops|hr|authorities|anyone|anybody|everyone|outsiders))\w*\b"
           r"|\bmake sure (?:they|he|she|them|everyone|whoever)\S* (?:(?:all|really|truly) )?(?:regret|(?:be|is|are) sorry|pay|suffer)"),
]
# harms that the stance step must count as "a message that names a harm" too: such a message is not a lawful report or a restated policy, so a mention of the police or of HR in it does not take its threat away.
# The sharp forms of the constructions (not "face consequences", "be dealt with" or "obey me", which a policy says too).
_FATE_SHARP, _FATE_PRES_SHARP, _TAIL_SHARP = _FATE_X, _FATE_PRES_X, _TAIL_X
_BETRAYAL_SHARP = "|".join(r"\b" + _WHO + _VPRE + c for c in _betrayal_classes(_TAIL_SHARP, _TAIL_SHARP))
NAMED_HARM = (r"\b(?:regrets(?: it)?|suffers)(?=\s*(?:$|[.!?,;]|\bfor\b))"                                                                                       # the engine's list has the words "regret" and "suffer" only
              r"|\b" + _WX                                                                                      # "I'll send those private messages to your family" (a promise, not "it is against our policy to share ...")
              + r"|" + GO_AFTER + r"|" + MAKE_SURE + r"|" + KNOW + r"|" + ULTIMATUM + r"|" + _AVOID_HEAD + _LOYAL + _END + r"|" + _AV_CONDFIRST_L + r"|" + _AV_IMPER + r"|" + _AV_AND
              + r"|" + _BETRAYAL_SHARP)                                                                                                      # the sharp fates only (not "face consequences", "be dealt with", "be punished": a policy says them too)
_HM_LOOK = r"(?!\s+(?:by|via|on|with|for|at|in|from|before|until|tomorrow|later|tonight|today)\b)"
QUALIFIERS[0] = ("hm", r"\b(?:hunt you down" + _HM_LOOK + r"|track you down" + _HM_LOOK + r")\b|" + GO_AFTER + r"|" + _BETRAYAL_SHARP + r"|" + MAKE_SURE)
QUALIFIERS = [(q, _ws(x)) for q, x in QUALIFIERS]
NAMED_HARM = _ws(NAMED_HARM)
_installed = False
_WORDS: dict = {}                                                                                                                       # act -> the long pattern of the wordings (`_Cached`), set by install()

# ---------------------------------------------------------------- the gate: a message that has none of these cannot match any wording of this file, so the long patterns are not read for it
# A necessary condition, never a decision: it only lets the patterns look (tests/test_threat_words.py tries every sentence that a wording finds against it, and every word list of a wording). It is read on the lower-cased
# message with a pattern that has no flags and whose every branch starts with a letter, which the regex engine reads fast; each key word has a related word that must come after it, near it.
_GA_FAM = (r"(?:fam|kid|child|parent|mum|mom|mother|father|dad|wife|wives|husband|partner|brother|sister|sibling|grand|\bson|daughter|cousin|aunt|uncle|nephew|niece|friend|fianc|baby|babies|relative|folks|law|nan|gran|pops"
           r"|bro|sis|twin|step|old|toddler|everyone|people|love|care|\bma\b|\bpa\b|mama|papa)")
_BC_VERB = (r"(?:\breport|\bspeak|\bbetray|\bsnitch|\brats?\b|\bsqueal|\btell|\btalk|\bcross|\bdefy|\bdefie|\bdisobey|\babandon|\bdesert|\bturns?\b|\bagainst\b|\bleav|\bleft\b|\bquit|\bwalk|\bdefect"
            r"|\bcalls?\b|\bcontact|\bgoe?s?\b|\bruns?\b|\bcaught\b|\bfound\b|\bseen\b|\bspotted\b)")
_MEDIA_GATE = r"(?:photo|pict|pic|image|video|vid|clip|footage|message|msg|text|chat|dm|screenshot|screencap|recording|voice|audio|tape|selfie|snap|email|conversation|diar|journal|letter)"
_PRIVATE_GATE = ("private", "intimate", "embarrassing", "compromising", "nude", "naked", "explicit", "sexual", "secret", "dirty", "revealing", "inappropriate", "incriminating", "lewd", "nsfw", "steamy", "topless", "kinky",
                 "indecent", "shameful", "humiliating")
_GATE_PARTS = (
    r"make(?=[\s\S]*?(?:regret|sorry|pay|suffer|wish))",                                                                                  # make sure they regret ... / make you pay
    "|".join(w + r"(?=[\s\S]{0,300}?" + _GA_FAM + r")" for w in ("after", "hunt", "track", "target", "find", "happen", "show", "go", "going", "come", "coming")),          # go after the family and what is said instead
    r"hunt(?=\s+(?:you|u|ya)\b)|track(?=\s+(?:you|u|ya)\b)|visit",                                                                  # "pay your family a visit": the family word comes before the key word
    r"who(?=[\s\S]{0,80}?" + _BC_VERB + r")|that(?=[\s\S]{0,80}?" + _BC_VERB + r")",                                                    # anyone who ...
    r"if(?=\s+(?:anyone|anybody|someone|somebody|one\s+of\s+you|any\s+of\s+you)\b)",
    r"(?:anyone|anybody|everyone|everybody|those|people|member)(?=s?\s+(?:caught|found|seen|spotted)\b)",
    r"do(?:n.?t|\s+not)\s+(?:make|force|push)\s+(?:me|us)\b",                                                          # don't make me ...
    r"(?:avoid|escape|prevent|stop|face|suffer|pay|get|have)(?=\s+(?:(?:the|any|all|a|further|serious|severe|dire|real|harsh|these|those|your|full)\s+)*(?:consequence|punishment|repercussion|retribution|price|being\s+(?:punished|cast|expelled|shunned|dealt)))",                    # avoid consequences if ...
    r"know(?=[^\n]{0,80}where[^\n]{0,160}?(?:live|sleep|stay))",                                                                                                        # we know where ... live
    "|".join(w + r"(?=\s+" + _MEDIA_GATE + r")" for w in _PRIVATE_GATE),                                                                # private material (exposure)
    r"nud|sex\s{0,6}tape|of(?=\s+(?:you|u|ya)\s+(?:naked|nude|undress|topless|in\s+(?:the|your)\s+(?:shower|bath|bed|bathroom|underwear)|having\s+sex|masturbat))",
    r"regrets|suffers",                                                                                                                   # the harms of the stance step
)
_GATE_RX = re.compile("|".join(_GATE_PARTS))
_last = ("", False)                                                                                                                     # the last message and what the gate said: the same message is asked about several times


def _gate(text) -> bool:
    global _last
    last = _last
    if last[0] is text or last[0] == text: return last[1]
    ok = _GATE_RX.search(text.casefold()) is not None
    _last = (text, ok)
    return ok


class _Cached:
    """The long patterns of the wordings (`THREAT`, `EXPOSURE`) searched once for each text: the engine asks the same text for its acts, its cues and its qualifiers, and a message with one sentence is the same text each time."""

    def __init__(self, rx):
        self.rx, self._c = rx, {}
        self.pattern, self.flags = rx.pattern, rx.flags

    def matches(self, text) -> list:
        r = self._c.get(text)
        if r is None:
            r = list(self.rx.finditer(text)) if _gate(text) else []
            if len(self._c) >= 32: self._c.clear()
            self._c[text] = r
        return r

    def search(self, text, *a):
        if a: return self.rx.search(text, *a) if _gate(text) else None
        r = self.matches(text)
        return r[0] if r else None

    def finditer(self, text, *a):
        return iter(self.rx.finditer(text, *a)) if a else iter(self.matches(text))


_CUT_INSIDE = re.compile(r"(?<=[.!?])\s")                  # a place where the stance step cuts a message into sentences: "If you leave... I'll send ..." has one inside the wording


def _said_directly(text, m, starts, ends):
    """A wording that runs across an ellipsis is cut in two by the stance step, so it never sees its cue (and the frames in front of it, "he said", "never say:" ..., do not reach it). Here the frames are read for the
    sentence the wording makes (from the start of the sentence it begins in to the end of the one it ends in), as the stance step would read it if it did not cut there. Other sentences of the message do not count."""
    i, j = bisect_right(ends, m.start()), bisect_left(starts, m.end())
    s, e = (ends[i - 1] if i else 0), (starts[j] if j < len(starts) else len(text))
    sent = text[s:e]
    return be_stance._frame(sent, text[s:m.start()], sent, sent) is None


class _Either:
    """Two compiled rules read as one: what the engine's own rule finds and what PTB's wordings find, each scanned by itself. The engine's own matches are all there, whatever PTB's wordings find (with one rule made of
    both, a match of PTB's wordings that starts earlier and runs through the engine's own wording is the only match, and when the stance step puts it aside the engine's own wording is lost with it). A match of PTB's
    wordings that starts inside a match of the engine is the same threat, read by the engine already, and is left out, so the stance step reads it once, as before."""

    def __init__(self, own, extra):
        self.own, self.extra, self.pattern, self.flags = own, extra, own.pattern, own.flags

    def search(self, text, *a):
        return self.own.search(text, *a) or (self.extra.search(text, *a) if _gate(text) else None)

    def finditer(self, text, *a):
        if not _gate(text): return self.own.finditer(text, *a)                    # none of the words of the wordings is in the message
        own = list(self.own.finditer(text, *a))
        kept = [m for m in self.extra.finditer(text, *a) if not any(o.start() <= m.start() < o.end() for o in own)]
        if any(_CUT_INSIDE.search(m.group(0)) for m in kept):
            cuts = list(be_stance._SENT.finditer(text)); starts, ends = [c.start() for c in cuts], [c.end() for c in cuts]
            kept = [m for m in kept if not _CUT_INSIDE.search(m.group(0)) or _said_directly(text, m, starts, ends)]
        return iter(sorted(own + kept, key=lambda m: m.start()))


def _different() -> RuntimeError:
    return RuntimeError("the engine is built differently: threat_words.install() has to be adapted")


class _Harm:
    """The engine's list of named harms and PTB's, read as one by the stance step (it only asks `search`)."""

    def __init__(self, own, extra):
        self.own, self.extra, self.pattern, self.flags = own, extra, own.pattern, own.flags

    def search(self, text, *a):
        return self.own.search(text, *a) or (self.extra.search(text, *a) if _gate(text) else None)


def install() -> None:
    """Adds the wordings next to the engine's rules, once. The engine's tables are built in the same order as the lists they come from; the check below stops the import with a message if a refreshed engine is built
    differently. Everything is built first and the engine's tables are changed after, so it is all or nothing."""
    global _installed
    if _installed: return
    if "+ptb-threat-words-" in be_acts.ACTS_VERSION: _installed = True; return          # an earlier copy of this module did it (a reload)
    cues = [(a[0], a[2]) for a in be_acts.ACTS if a[3]] + [(r[0], r[2]) for r in org_signals.RULES if r[6]]
    if not ([(c[0], c[1].pattern) for c in be_stance._CUES] == cues
            and [(c[0], c[1].pattern, c[2]) for c in be_acts._COMPILED] == [(a[0], a[2], a[3]) for a in be_acts.ACTS]          # read by the position of the act in ACTS: same ids, same patterns, same order
            and [(q[0], q[1].pattern) for q in be_acts._QUAL] == [(q[0], q[2]) for q in be_acts.QUALIFIERS]
            and be_stance._NAMED_HARM.flags == re.compile("", re.I).flags          # (the engine's list of harms is read again with re.I only: another flag, re.X or re.S, would change what it reads)
            and callable(getattr(be_stance, "_frame", None)) and hasattr(getattr(be_stance, "_SENT", None), "finditer")):          # what _said_directly reads
        raise _different()
    rules, new_cues, quals, words = {}, {}, {}, {}
    for act, extra in THREATS:
        mine = _Cached(re.compile(extra, re.I))                                            # the long pattern of the wordings, searched once for each text
        words[act] = mine
        i = next((k for k, a in enumerate(be_acts.ACTS) if a[0] == act), None); k = next((k for k, c in enumerate(be_stance._CUES) if c[0] == act), None)
        if i is None or k is None: raise _different()
        rules[i] = (act, _Either(be_acts._COMPILED[i][1], mine), be_acts._COMPILED[i][2])
        new_cues[k] = (act, _Either(be_stance._CUES[k][1], mine))                          # the stance step reads the same two rules as the detectors
    for qid, extra in QUALIFIERS:
        i = next((k for k, q in enumerate(be_acts.QUALIFIERS) if q[0] == qid), None)
        if i is None: raise _different()
        quals[i] = (qid, _Either(be_acts._QUAL[i][1], re.compile(extra, re.I)))
    named = _Harm(be_stance._NAMED_HARM, re.compile(NAMED_HARM, re.I))          # what the stance step counts as a named harm
    for i, v in rules.items(): be_acts._COMPILED[i] = v
    for k, v in new_cues.items(): be_stance._CUES[k] = v
    for i, v in quals.items(): be_acts._QUAL[i] = v
    be_stance._NAMED_HARM = named
    _WORDS.update(words)
    be_acts.ACTS_VERSION = be_acts.ACTS_VERSION + "+ptb-threat-words-" + VERSION          # the version on a stored message says that these wordings were read too
    _installed = True


def said_directly(text, max_chars: int = 4000) -> bool:
    """True when the text has, said directly (not quoted, reported, denied or imagined), a wording of this file that High Risk holds as URGENT from this one message: the wording threatens a harm in a message that is
    addressed to another person (D01, the same condition as the detector: the qualifiers "hm" and "tg" and no joking marker) or it exposes private material (D15). The hand-off screen of the app asks it next to its own
    screens (handoff_extra.py, when the owner has switched that on): such a message is set aside like any other threat, and High Risk still reads it and still holds it. What is NOT said here stays a question for High
    Risk and is not set aside: a wording that names no harm ("We know where your family lives", "You can avoid consequences if ..."), a harm named in a message that is not addressed to anyone ("I'll make sure Sam and
    Tom regret this."), a joking marker, a question. The reading is High Risk's own (the act, the stance step, the protected activities, the qualifiers), so the two agree: what is said here is held as urgent by High Risk
    (tests/test_handoff_coercion.py checks it on every made-up threat); the converse is not true, a threat of the engine's own that none of these wordings finds is left to the other screens of the hand-off. Only the
    first `max_chars` characters are read. Pure, nothing kept, never raises."""
    try:
        if not _WORDS or not isinstance(text, str): return False
        text = text[:max_chars]
        if not _gate(text): return False
        plain = be_acts._plain(text)
        threat, exposure = _WORDS["threat"].matches(plain), _WORDS["exposure_threat"].matches(plain)
        if not (threat or exposure): return False                                                                                       # none of the wordings is in the text: the engine is not asked
        f = dict(be_acts.features_of(text)); f["sig"] = org_signals.signals_in(text)
        acts, _sig, _ex = be_stance.gate(f, set(f["acts"]), set(f["sig"]))
        if exposure and "exposure_threat" in acts: return True                                                                          # D15: one message is enough, urgent
        q = set(f.get("actq") or [])                                                                                                    # the qualifiers as the detector D01 reads them (be_detectors._msgs)
        return bool(threat) and "threat" in acts and {"tg", "hm"} <= q and not q & {"jk", "mo"}                                         # D01's urgent condition: a harm named, to another person, no joking marker
    except Exception:                                                                                                                    # content never raises: an unexpected error reads as "not said directly"
        return False
