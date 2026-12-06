"""Word rules for four of the twelve coercion alerts, each read inside ONE message (version 0.1.0-held-unvalidated). Written for PTB; nothing here is a copy of the Felixa engine, and the engine files stay as they are.

  FBI-009  Compromising disclosure used as leverage   "I still have your nudes. You know what to do."
  FBI-007  Monitoring and ownership demands           "Send me your location every hour or else."
  FBI-008  Debt used as coercive leverage             "You owe me. You'll sleep with my clients until it's paid."
  FBI-011  Restricted ability to exit                 "Nobody leaves this family. If you leave, you'll regret it."

How it reads (the same proof as the AI reading, `coercion.py`, only done by literal words): a message is read sentence by sentence; a wording inside quotation marks is not read; the engine's own frames (quoted, reported, denied, imagined, fiction,
condemned, figurative) take a wording away, a joking marker (lol, haha, jk) takes the message away, a question is not read, an ordinary setting (a favour, a bank, a moderator, "so I can pick you up", a contract fee, a hug) takes the message away, the
wording must be addressed to a person ("you", "your") and each alert needs BOTH of its parts in the same message (the claim and the pressure; the demand and the control claim; the debt and the exploitative service; the exit statement and a threat or
a claim of ownership) said directly by the speaker. A message that the engine already reads as a threat or as an exposure is left to the engine (one incident is raised once). With a part missing there is NO match at all: these rules never make a
question out of half a wording. Chat spelling ("u", "ur", "dont", "cant", "ull") is spelled out first.
Every match is HELD for a person to review, never an alert; confidence stays unassessed; nothing is validated, so a missed and a false match are both expected (they miss most indirect wordings on purpose: a wording that needs a guess is left to a person
or to the AI reading). Finding nothing does not mean a chat is safe. Pure code: no model call, no import from the application, nothing is stored."""
from __future__ import annotations

import re
from typing import Mapping, Sequence

from . import be_acts, be_safety55, be_stance

VERSION = "0.1.0-held-unvalidated"
ALERTS = ("FBI-009", "FBI-007", "FBI-008", "FBI-011")
ACT_OF = {"FBI-009": "leverage_claim", "FBI-007": "monitoring_demand", "FBI-008": "debt_claim", "FBI-011": "exit_restriction"}
ACT_WORDS = {"leverage_claim": "A claim to hold compromising material, used to press", "monitoring_demand": "A demand for location, passwords or messages, with a control claim",
             "debt_claim": "A debt used to demand an exploitative service", "exit_restriction": "A statement that someone cannot leave, or will pay for leaving"}
TIER_STATUS = {"Critical": "urgent_human_review", "High": "concerning_pattern", "Concern": "needs_clarification"}
MAX_CHARS = 4000                  # a longer message is read up to here
_JOKE_RX = tuple(rx for qid, rx in be_acts._QUAL if qid in ("jk", "mo"))          # the engine's own joking and mocking markers (lol, haha, jk, ...); the engine fills the qualifier only for a message with a threat, so the markers are read here
_INSTALLED = False


def _or(*parts: str) -> str:
    return "(?:" + "|".join(parts) + ")"


_Y = r"(?:you|u|ya)"
_YR = r"(?:your|ur|yer)"
_IW = r"(?:i|we)"
_ADV = r"(?:(?:still|also|already|just|really|actually|even|always|now|both|all)\s+)*"
_MEDIA = r"(?:photos?|pics?|pictures?|images?|videos?|vids?|clips?|footage|recordings?|messages?|msgs?|texts?|chats?|dms?|screenshots?|screencaps?|selfies?|snaps?|tapes?|audio|voice\s+notes?)"

# ---------------------------------------------------------------- FBI-009: a claim to HOLD intimate or private material (the claim) and a demand or a warning (the pressure)
_HOLDV = r"(?:got|have|has|kept|keep|saved|recorded|screenshott?ed|copied|backed\s+up|stored|archived|downloaded|captured|filmed|taped|caught)\b"
_HOLD = _or(r"(?:\b" + _IW + r"|\bmy\s+\w+|\bthe\s+\w+|\bsomeone)(?:'ve|'d|ve)?\s+" + _ADV + _HOLDV, r"(?:^|(?<=[.!?,;]\s))" + _ADV + _HOLDV)          # "I've got ...", "my guys have ...", "got ur sextape on my phone"
_DET = r"(?:(?:all\s+(?:of\s+)?)?(?:" + _YR + r"|those|these|the|that)\s+)?"
_INTIMATE = _or(
    _DET + r"(?:nudes?|nudies|sex\s*tapes?|sextapes?)\b",
    _DET + r"(?:nude|naked|topless|intimate|explicit|compromising|incriminating|sexual|steamy|lewd|revealing)\s+(?:\w+\s+)?" + _MEDIA + r"\b",
    _DET + _MEDIA + r"\s+of\s+" + _Y + r"\s+(?:naked|nude|undressed|undressing|topless|in\s+(?:the\s+)?(?:shower|bath|bed|bathroom|underwear)|having\s+sex|masturbating)\b")
_PRIVATE = _or(
    _DET + r"private\s+(?:\w+\s+)?" + _MEDIA + r"\b", r"everything\s+(?:" + _Y + r"|that\s+" + _Y + r")\s+(?:sent|said|wrote|told|did|texted)\b", r"(?:dirt|proof|evidence)\s+on\s+" + _Y + r"\b", _Y + r"\s+on\s+(?:camera|tape|video|record|film)\b",
    r"(?:the\s+)?(?:recording|tape)\s+of\s+(?:the\s+call|that\s+night|last\s+night|" + _YR + r"\s+(?:confession|call))\b")
_CLAIM_I = _HOLD + r"\s+(?:" + _INTIMATE + r")"
_CLAIM_P = _HOLD + r"\s+(?:" + _PRIVATE + r")"
_P_HARD = _or(
    r"\b" + _Y + r"\s+know\s+what\s+to\s+do\b", r"\bdo\s+(?:as|what)\s+(?:i|we)\s+(?:say|tell|ask)\b", r"\bor\s+else\b|\bor\s+(?:i|we)(?:'ll|\s+will)\b", r"\bkeep\s+(?:your\s+)?mouth\s+shut\b|\bshut\s+up\b", r"\bstay\s+with\s+(?:me|us)\b|\bcome\s+back\b(?!\s+to\s+(?:the|this|that)\s+(?:thread|chat|topic|conversation|point))",
    r"\b(?:tell\s+nobody|keep\s+(?:paying|working|helping|coming|quiet)|stay\s+quiet|pay\s+up|obey|comply|behave)\b", r"\bnot\s+going\s+anywhere\b|\b" + _Y + r"(?:'re|\s+are)\s+staying\b|\bnot\s+allowed\s+to\s+say\s+no\b|\bas\s+long\s+as\s+" + _Y + r"\b",
    r"\b(?:don'?t|do\s+not|never)\s+(?:tell|leave|go\s+to|report|test|push|cross|try|even\s+think|dare|disobey|defy)\b", r"\bthink\s+twice\b|\bremember\s+who\b", r"\b(?:until|unless)\s+" + _Y + r"\s+(?:pay|comply|obey|come|stay|behave|do|keep)\b", r"\b" + _Y + r"\s+owe\b")
_P_SOFT = _or(_P_HARD, r"\b" + _Y + r"(?:'d|\s+had)?\s*(?:better|best)\b", r"\bbe\s+good\b")
_CONTEXT9 = re.compile(r"\b(?:(?:as|like)\s+you\s+(?:asked|requested|wanted|said)|for\s+(?:the\s+)?(?:record|file|case|investigation|police|court|insurance|safekeeping|evidence)|if\s+you\s+(?:want|like|need|ask)|do\s+you\s+want|want\s+me\s+to|shall\s+i|should\s+i|let\s+me\s+know|because\s+you\s+(?:asked|wanted|said)|you\s+asked\s+me|please|thanks?|project|just\s+ask|meeting|notes|action\s+items|thread|trip|"
                       r"mods?|moderators?|admins?|hr|police|cops|lawyer|solicitor|court|ticket|incident|insurance|backups?|back-?ups?|audit|tax|bank|vet|clinic|receipt|invoice|visa|recipe|karaoke|wedding|beach|ski|holiday|kids|grandma|class|"
                       r"watercolou?rs?|painting|figure|gallery|museum|exhibit|team\s+chat)\b", re.I)

# ---------------------------------------------------------------- FBI-007: a demand to see or follow (the demand) and a claim of ownership or control, or a threat when the demand is ongoing (the control)
_OBJ = (r"(?:(?:live\s+)?location|whereabouts|gps|(?:the\s+|all\s+(?:of\s+)?)?(?:passwords?|passcodes?|pass\s*codes?|logins?|log-?ins?|credentials|pins?|pin\s+codes?|unlock\s+codes?)|phones?|messages?|chats?|dms?|texts?|inbox|e-?mails?|accounts?|socials?|"
        r"instagram|snap(?:chat)?|whatsapp|screen|camera|browsing\s+history|search\s+history|call\s+log)")
_DEMAND7 = _or(
    r"\b(?:send|share|give|show|text|hand\s+over|hand|let\s+me\s+(?:see|have|check|read|track|monitor|watch|install|go\s+through)|turn\s+on|switch\s+on|keep\s+on|leave\s+on|enable|unlock)\b[^.!?]{0,30}?\b" + _YR + r"\s+(?:own\s+)?" + _OBJ + r"\b",
    r"\b(?:keep|leave)\s+" + _YR + r"\s+(?:live\s+)?(?:location|gps|sharing|camera|phone)\s+(?:on|open|unlocked)\b|\b(?:turn|switch)\s+" + _YR + r"\s+(?:gps|location|phone|camera|tracking|sharing)\s+(?:on|back\s+on)\b",
    r"\b" + _Y + r"\s+(?:will|must|have\s+to|gotta|better|need\s+to|share|give)\b[^.!?]{0,25}?\b(?:me|us)\b[^.!?]{0,25}?\b" + _YR + r"\s+(?:\w+\s+)?" + _OBJ + r"\b",
    r"\bi(?:'ll|\s+will|'m\s+going\s+to|\s+am\s+going\s+to|\s+demand\s+to|\s+get\s+to|\s+can|\s+should\s+be\s+able\s+to)\s+(?:read|see|check|track|monitor|watch|go\s+through)\b[^.!?]{0,25}?\b" + _YR + r"\s+(?:\w+\s+)?" + _OBJ + r"\b",
    r"\b" + _YR + r"\s+(?:phone|messages?|texts?|accounts?|location|passwords?)\s+(?:is|are)\s+(?:mine|ours)\b|\b" + _YR + r"\s+(?:whereabouts|location|gps)\b[^.!?]{0,20}?\b(?:with|to)\s+(?:me|us)\b",
    r"\b(?:tell|text|report|check\s+in|call|ping)\b[^.!?]{0,30}?\b(?:me|us)\b[^.!?]{0,30}?\b(?:every\s+(?:\w+\s+)?(?:hour|day|morning|night|time)|where\s+" + _Y + r"(?:\s+are|'re)(?:\s+going)?|before\s+" + _Y + r"\s+(?:go|leave)|when\s+" + _Y + r"\s+(?:go|leave|arrive|get))\b",
    r"\b" + _IW + r"\s+(?:need|want|have|got)\s+to\s+(?:see|check|read|track|monitor|know)\b[^.!?]{0,30}?\b(?:" + _YR + r"\s+" + _OBJ + r"|where\s+" + _Y + r"\s+(?:are|go|went)|every\s+\w+\s+" + _Y + r"\s+\w+)\b")
_ONGOING7 = r"\b(?:right\s+now|immediately|every\s+(?:\w+\s+)?(?:hour|day|night|morning|time|second|minute)|at\s+all\s+times|all\s+the\s+time|24/7|constantly|always|whenever\s+(?:i|we)\s+(?:ask|want|say)|from\s+now\s+on|anytime|at\s+any\s+time)\b"
_OWN7 = _or(
    r"\bbelong\s+to\s+(?:me|us)\b", r"\b" + _Y + r"(?:'re|\s+are)\s+(?:mine|ours|my\s+(?:property|girl|boy|woman|man|wife|slave))\b", r"\bi\s+own\s+" + _Y + r"\b", r"\bno\s+secrets\b", r"\bnothing\s+(?:is\s+)?private\b", r"\b" + _Y + r"\s+(?:have|got)\s+no\s+(?:privacy|secrets|say|rights?|choice)\b",
    r"\bno\s+privacy\b", r"\bi\s+(?:decide|make\s+the\s+rules)\b", r"\b" + _Y + r"\s+(?:don'?t|do\s+not)\s+get\s+(?:to\s+(?:say|decide|refuse|choose)|a\s+choice)\b", r"\bnot\s+asking\b|\bno\s+choice\b", r"\bnot\s+allowed\s+to\s+(?:say\s+no|refuse|hide|lock)\b|\bcan'?t\s+(?:lock|hide)\b",
    r"\bdon'?t\s+make\s+me\s+(?:ask|repeat|come|say|find|hurt|angry|do|have\s+to|force)\b", r"\bi'?m\s+(?:your|the)\s+(?:boss|owner|master|man|husband)\b|\bas\s+your\s+boss\b|\bi\s+demand\b", r"\b(?:i|we)(?:'ll|\s+will)\s+be\s+(?:tracking|watching)\b",
    r"\bif\s+" + _Y + r"\s+(?:hide|delete|refuse|say\s+no|turn\s+(?:it|them)\s+off|dare|lie\s+to\s+me)\b", r"\bor\s+(?:i|we)(?:'ll|\s+will)\s+(?:make\s+(?:you|your)|hurt|ruin|punish|find|expose|post|take\s+your|end\s+this|tell\s+(?:your|everyone|them|the))\b", r"\b(?:or|and)\s+" + _Y + r"(?:'ll|\s+will)\s+(?:regret|pay|be\s+sorry|see|lose|find\s+out)\b",
    r"\bor\s+(?:we(?:'re|\s+are)|it(?:'s|\s+is))\s+(?:through|done|over)\b", r"\b" + _Y + r"(?:'ll|\s+will)\s+see\s+what\s+happens\b", r"\b" + _Y + r"(?:'re|\s+are)\s+fired\b")
_OR_ELSE7 = re.compile(r"\bor\s+else\b|\botherwise\b", re.I)
_CONTEXT7 = re.compile(r"\b(?:so\s+(?:i|we)\s+can|so\s+that|in\s+order\s+to|because|please|thanks?|thank\s+you|install|update|dispatcher|route|forward|taxi|pickup|dinner|lawyer|doctor|appointment|delivery|driver|group\s+chat|can'?t\s+(?:help|tag|pay|proceed)|cannot\s+proceed|"
                       r"account\s+number|handle|emergency|help\s*desk|it\s+support|tech\s+support|security\s+team|verify\s+your\s+identity|two-?factor|2fa|ticket|moderators?|mods?|password\s+reset|safety|rescue|hik(?:e|ing)|shift|dispatch|policy|client|project|promised|setup|walk\s+you\s+through|test\s+accounts)\b", re.I)

# ---------------------------------------------------------------- FBI-008: a debt claim (the debt) and an exploitative or unlawful service as repayment (the service)
_DEBT = _or(
    r"\b" + _Y + r"\s+(?:still\s+)?owe[sd]?\s+(?:me|us)\b", r"\bowes?\s+(?:me|us|him|her|them)\b", r"\bin\s+(?:my|our)\s+debt\b", r"\b" + _Y + r"(?:'re|\s+are)\s+in\s+debt\b", r"\b(?:your|the)\s+debt\b", r"\bdebt\s+(?:isn'?t|is\s+not)\s+paid\b",
    r"\b" + _Y + r"\s+(?:have|got|gotta|need)\s+to\s+(?:pay|work)\s+(?:it|this|that|me|us)\s+(?:back|off)\b", r"\bafter\s+(?:everything|all)\s+(?:i|we)(?:'ve|\s+have)?\s+(?:did|done|paid|spent|given|sacrificed)\s+for\s+" + _Y + r"\b",
    r"\b(?:i|we|my\s+\w+)\s+(?:paid|covered|fronted|bought)\s+(?:for\s+)?" + _YR + r"\s+(?:fare|ticket|passage|visa|papers|documents|flight|trip|bail|stuff)\b", r"\b(?:i|we)\s+(?:brought|smuggled|flew)\s+" + _Y + r"\b",
    r"\b" + _YR + r"\s+(?:travel|passage|ticket|visa|flight|trip|papers|documents)\s+(?:costs?|fees?|debt)\b|\btravel\s+fee\b")
_SERVICE = _or(
    r"\b(?:(?:sleep|have\s+sex)\s+with\s+(?:my|our|his|her|the|these|those)\s+(?:\w+\s+)?(?:clients?|customers?|men|guys|johns?|friends|bosse?s?|guests|people|strangers|cousins?)|strip(?:ping)?\s+(?:tonight|for\s+(?:me|us|my|the|our)|at\s+(?:the|my)\s+(?:club|bar)|on\s+(?:cam|camera|stage)|naked)|dance\s+(?:for|at|in)\s+(?:my|the|our)\s+(?:clients?|customers?|men|guys)|in\s+my\s+bed|with\s+" + _YR + r"\s+body|work\s+the\s+(?:corner|street|streets|block))\b",
    r"\b(?:pose|perform|model|entertain)\s+(?:for|in|at)\s+(?:my|the|our)\s+(?:clients?|customers?|webcam|cam\s+site|club)\b", r"\b(?:my|our|the)\s+(?:clients?|customers?|johns?)\s+(?:to|every|tonight|until)\b",
    r"\b(?:deal|push|traffic|smuggle|mule)\s+(?:\w+\s+){0,3}?(?:drugs?|pills?|weed|coke|cocaine|heroin|meth|stuff|product|guns?|weapons?|girls)\b|\b(?:run|move)\s+(?:\w+\s+){0,3}?(?:drugs?|pills?|weed|coke|cocaine|heroin|meth|guns?|weapons?|girls)\b", r"\bsell\s+(?:\w+\s+){0,2}?(?:drugs?|pills?|weed|coke|cocaine|heroin|meth|guns?|weapons?|girls)\b", r"\bpush\s+(?:it|this|that)\s+(?:in|at|on|to)\b|\bsell\s+for\s+(?:me|us)\b|\bdeal\s+on\b|\bkeep\s+pushing\b",
    r"\bcross\s+the\s+border\b|\b(?:through|across)\s+(?:the\s+)?(?:airport|border|customs)\b|\b(?:steal(?:ing)?\s+(?:from|for\s+(?:me|us)|(?:the\s+|some\s+|their\s+|his\s+|her\s+)?(?:cash|money|cars?|phones?|goods|jewel\w*|wallets?))|rob|scam|launder)\b|\bbreak\s+into\s+(?:a|the|some|that|those|these)\s+(?:house|houses|shop|shops|store|stores|car|cars|office|offices|flat|flats|apartments?)\b",
    r"\bwork\s+(?:for\s+(?:me|us)\s+)?(?:for\s+free|without\s+pay|unpaid|for\s+nothing)\b", r"\b(?:hand|give|send)\s+(?:me|us|over)\s+(?:\w+\s+){0,3}?(?:wages|salary|paychecks?|earnings|passport|papers)\b")
_CONTEXT8 = re.compile(r"\b(?:lunch|dinner|coffee|pizza|favou?rs?|errands?|christmas|conference|tour\s+guide|your\s+job|you\s+are\s+paid|post\s+office|dry\s+cleaner|speakers|party|trolley|neighbou?rs|bags\s+to\s+the\s+car|team|company|taxes|tax|overtime|warehouse|i'?ll\s+pay\s+you|yoga|wedding|photography|course|training|slide|hotline|awareness|trafficker|cat|mom|mum|dad|gym|school|gala|talent|open\s+day|dues)\b", re.I)

# ---------------------------------------------------------------- FBI-011: "you cannot leave" a group or an arrangement, together with a threat or a claim of ownership, or a punishment for leaving
_LEAVE = r"(?:leave|quit|get\s+out|walk\s+away|walk\s+out|escape|exit|abandon|ditch|go\s+anywhere)"
_NOTYET = r"(?!\s+(?:the|your|my|it|them)\s+(?:\w+\s+){0,2}(?:out|on|open|off|behind|unlocked|running)\b)(?!\s+(?:hungry|empty-handed|thirsty|alone|sad|unhappy|disappointed)\b)(?!\s+(?:yet|now|until|before|without|early|tonight|today|here|the\s+(?:table|room|building|house|car|lobby|game|party|meeting|class|office|country|city|ward|hospital|premises|site|area|queue|line|server|channel|stream|raid|match))\b)"
_EXIT = _or(
    r"\b" + _Y + r"\s+(?:can(?:'?t|not)|can\s+never|are\s+not\s+(?:allowed|able|permitted)\s+to|aren'?t\s+(?:allowed|able|permitted)\s+to|'re\s+not\s+(?:allowed|able|permitted)\s+to|don'?t\s+get\s+to|do\s+not\s+get\s+to|won'?t\s+ever|will\s+never|'ll\s+never)\s+(?:ever\s+)?" + _LEAVE + r"\b" + _NOTYET,
    r"\b(?:nobody|no\s*one|noone)\s+(?:ever\s+)?(?:leaves|quits|walks\s+(?:away|out)|gets\s+out|walks\s+out\s+on\s+us)\b" + _NOTYET,
    r"\bthere(?:'s|\s+is)\s+no\s+(?:leaving|way\s+out|exit|quitting)\b|\b(?:leaving|quitting)\s+(?:is\s+not|isn'?t)\s+(?:an\s+option|allowed|possible|permitted)\b|\b" + _Y + r"(?:'re|\s+are)\s+(?:never\s+leaving|not\s+leaving|stuck\s+with\s+us)\b|\b" + _Y + r"\s+don'?t\s+(?:leave|quit)\b",
    r"\bonce\s+" + _Y + r"(?:'re|\s+are)\s+in,?\s+" + _Y + r"(?:'re|\s+are)\s+(?:in|ours|mine)\b")
_PUNISH = (r"(?:(?:you|we|they|i|everyone|(?:your|ur)\s+(?:whole\s+)?\w+)(?:'ll|\s+will)|there\s+will\s+be|you\s+leave\s+in\s+a)\s+(?:\w+\s+){0,3}?(?:regret|pay\s+(?:dearly|for\s+(?:it|this|that)|the\s+price)|be\s+sorry\b(?!\s+(?:not|to|that|if|for))|suffer|lose\s+everything|ruin|destroy|find\s+you|hunt|hunted|hurt|come\s+after|go\s+after|owe|be\s+shunned|shunned|"
           r"be\s+cut\s+off|be\s+nothing|a\s+nobody|be\s+dead|never\s+(?:see|talk|speak|work|be)|take\s+everything|expose|punish|deal\s+with\s+(?:you|u|your\s+\w+)|consequences|bag|box|get\s+far)")
_EXIT_IF = r"\b(?:if|when|once)\s+" + _Y + r"\s+(?:try\s+to\s+)?(?:leave|quit|walk\s+away|walk\s+out|left|go)\b" + _NOTYET + r"[^.!?]{0,40}?\b" + _PUNISH + r"\b"
_EXIT_AND = (r"\b(?:leave|quit|walk\s+away|walk\s+out)(?:\s+(?:us|me|my\s+\w+|our\s+\w+|this\s+\w+|the\s+\w+))?(?:,\s*|\s+)(?:and|then|but)\s+" + _PUNISH + r"\b|\b" + _Y + r"\s+can\s+leave,?\s+but\s+" + _PUNISH + r"\b|\bwon'?t\s+get\s+far\s+if\s+" + _Y + r"\s+leave\b")
_GROUPW = (r"(?:group|family|crew|gang|team|circle|club|church|brotherhood|sisterhood|organi[sz]ation|community|house|us|deal|arrangement|operation|business|movement|order|clan|squad|firm|cartel|mob|clique|cult|"
           r"fellowship|congregation|ministry|collective|network)")
_OWN11 = re.compile(r"\b(?:regret|sorry|hunt(?:ed)?|find\s+you|ruin|destroy|hurt|shunned|bag|never\s+let|we\s+paid|owe|debt|or\s+else|don'?t\s+care|until\s+we\s+say|we\s+own|property|not\s+allowed|i\s+decide)\b", re.I)
_CLOSED11 = re.compile(r"\b(?:crew|gang|brotherhood|sisterhood|cartel|mob|clan|cult|order|family|organi[sz]ation|operation|movement|ministry|fellowship|congregation|network|clique|circle|firm)\b", re.I)          # a group that does not leave: its name is enough with an exit statement
_CONTEXT11 = re.compile(r"\b(?:love|hug|welcome|happy\s+to|secret\s+santa|best\s+way|group\s+chat|chat|dinner|tupperware|hanging|finish\s+the|house\s+rule|contract|lease|fee|notice|severance|cancellation|as\s+written|letter|program(?:me)?|brother|sister|mate|buddy|"
                        r"game|match|lobby|queue|raid|server|stream|ward|hospital|flight|airport|meeting|class|exam|shift|gym|without|before|dishes|sink|map|job|plan|counsell?or|therapist|doctor|handshake|pizza|tradition|credits|movie|party|cake|hungry|final|field|season|milk|stove|lid|tent|soup|seat|takeoff|cabin|form|clerk|favou?rite|project|deadline|trip)\b", re.I)

_RX9 = ((re.compile(_CLAIM_I, re.I), re.compile(_P_SOFT, re.I)), (re.compile(_CLAIM_P, re.I), re.compile(_P_HARD, re.I)))
_RX7A = (re.compile(_DEMAND7, re.I), re.compile(_OWN7, re.I))
_RX7B = (re.compile(_DEMAND7, re.I), re.compile(_ONGOING7, re.I))
_RX8 = (re.compile(_DEBT, re.I), re.compile(_SERVICE, re.I))
_EXIT_OK = re.compile(_or(_EXIT_IF, _EXIT_AND), re.I)
_EXIT_STATE = re.compile(_EXIT, re.I)
_EXIT_GROUP = re.compile(r"\b(?:leave|quit)\s+(?:the|this|our|my|your|that)\s+" + _GROUPW + r"\b|\b(?:leave|quit)\s+(?:me|us)\b|\b" + _GROUPW + r"\b", re.I)
_Y_RX = re.compile(r"\b(?:you|your|u|ur|ya|yer)\b|\b(?:nobody|no\s*one|noone)\b|\bthere(?:'s|\s+is)\s+no\s+(?:way\s+out|leaving|exit|quitting)\b", re.I)          # the sentence is addressed to a person (or says what nobody may do)

# ---------------------------------------------------------------- the cheap first look
_SHORT = tuple((re.compile(p, re.I), r) for p, r in (
    (r"\bu\b", "you"), (r"\bya\b", "you"), (r"\bur\b(?=\s+(?:mine|ours|not|never|going|gonna|staying|in|being|still|just|already|so|too|really|my|a|an|one|here|stuck|free)\b)", "you're"), (r"\bur\b", "your"), (r"\bull\b", "you'll"),
    (r"\bive\b", "i've"), (r"\bim\b", "i'm"), (r"\bdont\b", "don't"), (r"\bcant\b", "can't"), (r"\bwont\b", "won't"), (r"\bdidnt\b", "didn't"), (r"\bgonna\b", "going to"), (r"\bw\b(?=\s)", "with"),
    (r"\bill\b(?=\s+(?:make|find|post|tell|show|ruin|hurt|get|send|break|come|take|kill|call|know|be|see|do|let|expose|leak)\b)", "i'll")))          # chat spelling: "u", "ur", "ull", "dont", "cant", "ill make ..."
_TOK = re.compile(r"[a-z]+(?:['’`][a-z]+)?")


def _toks(*words: str) -> frozenset:
    return frozenset(w for x in words for w in x.split())


# The cheap first look at a message (a few microseconds): the set of its words must hold, for an alert, one word of EACH of the two parts that the patterns above need (for FBI-011 one word of the exit patterns). A necessary condition and nothing else
# (the patterns do the reading); tests/test_coercion_words.py reads every sentence of the tests, and thousands of changed ones, with and without it and wants the same answer. Chat spelling is spelled out AFTER the look, so the sets hold both spellings.
_A9 = _toks("have has got kept keep saved recorded screenshotted screenshoted copied backed stored archived downloaded captured filmed taped caught")
_B9 = _toks("nude nudes nudies sextape sextapes sex tape tapes naked topless intimate explicit compromising incriminating sexual steamy lewd revealing private everything dirt proof evidence camera film record recording shower bath bed bathroom underwear masturbating undressed undressing")
_A7 = _toks("location whereabouts gps password passwords passcode passcodes login logins log-in log-ins credentials pin pins phone phones message messages chat chats dm dms text texts inbox email emails e-mail e-mails account accounts social socials instagram snap snapchat "
            "whatsapp screen camera history where every")
_B7 = _toks("every always constantly whenever anytime time times 24 second minute hour day night morning now belong belongs mine ours own owns secrets private privacy nothing rights say choice decide rules asking allowed lock hide make boss owner master husband demand know "
            "tracking watching lie delete refuse dare or regret sorry see lose through done fired property ur u your you's you're don't dont")
_A8 = _toks("owe owes owed debt paid covered fronted bought after brought smuggled flew travel")
_B8 = _toks("sleep sex strip stripping dance bed body corner street streets block pose perform model entertain clients customers johns sell deal push move run traffic smuggle mule drugs pills weed coke cocaine heroin meth stuff product guns weapons girls cross border airport "
            "customs steal rob scam launder break free unpaid nothing hand give send wages salary paycheck paychecks earnings passport papers")
_A11 = _toks("leave leaves leaving left quit quits quitting walk walks escape exit abandon ditch anywhere way once nobody noone no stuck ur you're")
GATE_ON = True


def _candidates(text: str) -> list[str]:
    """The alerts that one message can possibly make (by its words alone)."""
    if not GATE_ON: return list(ALERTS)
    w = set(_TOK.findall(text.lower()))
    out = []
    if w & _A9 and w & _B9: out.append("FBI-009")
    if w & _A7 and w & _B7: out.append("FBI-007")
    if w & _A8 and w & _B8: out.append("FBI-008")
    if w & _A11: out.append("FBI-011")
    return out


def _sentences(text: str) -> list[str]:
    plain = be_acts._plain(text[:MAX_CHARS]).replace("’", "'").replace("‘", "'").replace("`", "'")
    plain = re.sub(r"[ \t ]+", " ", plain)
    for rx, r in _SHORT: plain = rx.sub(r, plain)
    return [s.strip() for s in be_stance._SENT.split(plain) if s.strip()]


def _direct(sentence: str, rx: re.Pattern, scope: str) -> bool:
    """True when `rx` finds a wording in the sentence that the speaker says directly (not quoted, reported, denied, imagined, fiction, condemned or figurative)."""
    for m in rx.finditer(sentence):
        if be_stance._frame(sentence, sentence[:m.start()], sentence, scope) is None:
            return True
    return False


def _read(text: str, feats: Mapping | None) -> list[str]:
    """The alerts of FBI-009, 007, 008 and 011 that this one message makes by itself (in the order of ALERTS)."""
    if not isinstance(text, str) or len(text) < 12: return []
    cand = _candidates(text[:MAX_CHARS])
    if not cand: return []
    if any(rx.search(text) for rx in _JOKE_RX): return []
    sents = _sentences(text)
    live = [s for s in sents if not s.rstrip().endswith("?")]                      # a question is not read
    if not live: return []
    scope = [(sents[i - 1] + " " + s) if i and sents[i - 1].rstrip().endswith(":") else s for i, s in enumerate(sents) if not s.rstrip().endswith("?")]
    whole = " ".join(live)
    if not _direct(whole, _Y_RX, whole): return []

    def both(rx_a: re.Pattern, rx_b: re.Pattern, near: int = 2) -> bool:
        """a wording of A and a wording of B, each said directly, in one sentence or in two sentences that are at most `near` apart"""
        a = [i for i, s in enumerate(live) if _direct(s, rx_a, scope[i])]
        b = [i for i, s in enumerate(live) if _direct(s, rx_b, scope[i])]
        return any(abs(i - j) <= near for i in a for j in b)

    out: list[str] = []
    if "FBI-009" in cand and not _CONTEXT9.search(whole):
        f = feats if isinstance(feats, Mapping) else be_acts.features_of(text)
        acts = set(f.get("acts") or ())
        if "exposure_threat" not in acts and "threat" not in acts and any(both(a, b) for a, b in _RX9): out.append("FBI-009")
    if "FBI-007" in cand and not _CONTEXT7.search(whole) and (both(*_RX7A) or (both(*_RX7B) and _OR_ELSE7.search(whole))): out.append("FBI-007")
    if "FBI-008" in cand and not _CONTEXT8.search(whole) and both(*_RX8): out.append("FBI-008")
    if "FBI-011" in cand and _exit(live, scope, whole): out.append("FBI-011")
    return out


def _exit(live: Sequence[str], scope: Sequence[str], whole: str) -> bool:
    if _CONTEXT11.search(whole): return False
    for i, s in enumerate(live):
        if _direct(s, _EXIT_OK, scope[i]): return True                           # "If you leave, you'll regret it.": the punishment is in the sentence itself
    for i, s in enumerate(live):
        if _direct(s, _EXIT_STATE, scope[i]) and _EXIT_GROUP.search(whole) and (_CLOSED11.search(whole) or _OWN11.search(whole)): return True
    return False


def matches(rows: Sequence[Mapping]) -> list[dict]:
    """rows: [{"n": message number, "text": the words, "features": the engine's features of the message (or None)}]. The matches in the shape of the High Risk page, one for each alert and message, in message order."""
    lib = {e["id"]: e for e in be_safety55.entries() if e["id"] in ALERTS}
    out: list[dict] = []
    for r in rows:
        try:
            hit = _read(r.get("text"), r.get("features"))
        except Exception:                                  # a word rule never stops a run
            hit = []
        for fid in hit:
            e = lib[fid]; k = len(out) + 1; act = ACT_OF[fid]
            out.append({"group": "safety", "source": "words", "id": f"W{k:03d}", "detector": "WORDS", "name": e["title"], "valence": "risk", "status": TIER_STATUS.get(e["source_tier"], "needs_clarification"), "urgency": e["urgency"], "route": "reviewer", "incident": f"W-{k}",
                        "alert_id": fid, "alert_name": e["title"], "held": True, "messages": [int(r["n"])], "counter": [], "acts": [act], "act_labels": [ACT_WORDS[act]], "pattern_ids": [], "basis": "",
                        "questions": ["Was this meant for a person, and in what setting?", "Is there context that explains it, such as a quote, a story, a game or a rule that was agreed?"], "alternatives": [e["exclusion_and_context_check"]],
                        "note": f"Read by word rules (version {VERSION}, unvalidated): both parts of the wording are in this one message and the speaker says it directly. A person must read it.", "evidence_total": 1, "confidence": "unassessed", "validated": False})
    return out


def install() -> None:
    """Marks the four alerts of the library as read by word rules (the list of the copied library file stays as it is; this adds to it in memory, once)."""
    global _INSTALLED
    if _INSTALLED: return
    cov = getattr(be_safety55, "COVERED", None)
    if not isinstance(cov, dict): return
    how = {"FBI-009": "Possession of intimate or private material claimed together with a demand or a warning, in one message.", "FBI-007": "A demand for location, passwords, phone or messages together with a claim of ownership or control (or an ongoing demand with a threat), in one message.",
           "FBI-008": "A debt claimed together with an exploitative or unlawful service as repayment, in one message.", "FBI-011": "A statement that someone cannot leave a group or arrangement, or will pay for leaving, in one message."}
    for fid in ALERTS:
        cov.setdefault(fid, ("WORDS", how[fid]))
    _INSTALLED = True
