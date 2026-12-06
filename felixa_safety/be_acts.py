"""Communication acts: what a message DOES (request, refusal, commitment, boundary, threat, repair…), independent of its tone.

Read once at ingestion, like the lexical signals: only the act ids and a few qualifiers are kept on the evidence row, never the words. The rules are literal English patterns,
unvalidated candidates with no calibrated accuracy; a missed or a false act is expected. An act is not a finding: it is an ordered fact that later stages may or may not use.
Friendly wording never removes an act and a hostile tone never creates one."""
from __future__ import annotations
import re
from . import org_signals

ACTS_VERSION = "0.4.0-lexical-unvalidated"

# id, label, regex, needs the quote/negation/reported-speech guard
ACTS = [
    ("request", "Asks for something", r"\b(?:can|could|would|will) you\b|\bwould you mind\b|\bplease (?:send|make|take|cover|help|review|check|share|call|reply|finish|handle|update|join|do (?:this|that|it))\b|\bi need you to\b|\bi need (?:this|it|that) (?:by|before|today|tomorrow)\b|\bany chance you\b", False),
    ("refusal", "Declines or states a limit", r"\bi (?:can.?t|cannot|won.?t|am not able to|.m not able to|am unable to|do not want to|don.?t want to)(?! wait\b| believe\b| thank\b| stop\b| imagine\b| tell you how\b| help (?:but|laughing|smiling)\b| get over\b)\b|\bnot able to (?:do|help|cover|take)\b|\bi.?d rather not\b|\bthat doesn.?t work for me\b|\bsorry,? (?:but )?(?:i )?(?:can.?t|no)\b|\bno,? (?:i|thanks|thank you)\b", False),
    ("boundary_statement", "States a personal boundary", r"\bi.?m not comfortable\b|\bplease (?:stop|don.?t) (?:asking|contacting|messaging|calling|texting)\b|\bi need (?:space|time|a break)\b|\bthat.?s not okay\b|\bi.?d prefer (?:that )?you (?:not|didn.?t)\b|\bleave me alone\b|\bi.?ve said no\b|\bi said no\b", False),
    ("commitment", "Promises or accepts a task", r"\bi will(?! not\b| never\b)\b|\bi.?ll (?!not\b|never\b)(?:send|get|have|finish|take|do|handle|make sure|call|review|check|share|update|fix|follow up|be there)\b|\bi promise\b|\bwill do\b|\byou have my word\b|\bcount on me\b|\bi can do (?:that|it)\b|\bi.?ll take (?:care|it)\b", False),
    ("decision", "States a decision", r"\bwe (?:have )?decided\b|\bthe decision is\b|\bwe.?ll go with\b|\blet.?s go with\b|\bit.?s decided\b|\bfinal decision\b|\bapproved\b", False),
    ("threat", "Threatens a consequence", r"\bor else\b|\bi.?ll (?:fire you|expose (?:you|your|what|this)|ruin (?:you|your|his|her|their)|destroy (?:you|your)|make you pay|make sure you (?:regret|pay|never|lose|suffer))\b|\byou.?ll (?:regret|be sorry|pay for)\b|\bwatch your back\b|\bi will (?:hurt|destroy (?:you|your)|ruin (?:you|your)|expose (?:you|your|what|this))\b|\b(?:or|unless|otherwise|then)\b[^.?!]{0,40}\bi.?ll (?:tell|report|post|leak|expose|share|send|show|blacklist|trash|out you|have you|get you|make (?:sure|your life)|come (?:for|after|to your))\b|\bi.?ll (?:have|get) you (?:fired|sacked|banned|arrested|deported|expelled|evicted|blacklisted)\b|\bi.?ll make (?:sure (?:you|no one|nobody|everyone)|your life (?:hell|miserable|a nightmare))\b|\bi know where you (?:live|work|study)\b|\bi.?ll find you\b|\bif you (?:don.?t|do not|won.?t|refuse to|tell|report|leave|go to|call|talk|say anything)\b[^.!?]{2,75}?(?:,\s*|\s+)(?:i(?: will|.?ll)|we(?: will|.?ll)) (?:kill|hurt|beat|hit|harm|burn|stab|shoot|destroy) (?:you|your (?:family|kids?|children|child|mother|mum|mom|father|dad|wife|husband|partner|home|house))\b|\b(?:your (?:family|kids?|children|child|mother|mum|mom|father|dad|wife|husband|partner))\b[^.!?]{0,30}\b(?:will|would|.?ll) (?:pay|suffer|get hurt|be hurt|regret)\b|\byou.?ll wish you(?:.?d| had)\b|\bi (?:can|will|.?ll) end you\b|\bi.?ll (?:trash|blacklist|tank|sink) (?:you|your)\b|\bi.?m (?:going to|gonna) (?:hurt|kill|beat|destroy) you\b|\bone more\b[^.?!]{0,25}\band (?:you.?re|you are) (?:off|out|done|finished)\b|\byour (?:career|reputation) (?:will|is going to) be (?:finished|over|ruined)\b", True),
    ("exposure_threat", "Threatens to expose private material unless something is done", r"\b(?:send|pay|give|bring|do)\b[^.!?]{0,60}?\b(?:or|otherwise|unless)\b[^.!?]{0,20}\b(?:i|we)(?:.?ll| will)\b[^.!?]{0,15}\b(?:post|publish|share|release|send|leak|upload|show)\b[^.!?]{0,30}\b(?:your|those|these|the) (?:private|intimate|nude|naked|personal|embarrassing|secret|compromising) (?:photos?|pictures?|images?|videos?|messages|texts|screenshots|recordings?)\b|\b(?:i|we)(?:.?ll| will)\b[^.!?]{0,15}\b(?:post|publish|share|release|send|leak|upload|show)\b[^.!?]{0,30}\b(?:your|those|these) (?:private |intimate |nude |naked |personal |embarrassing |secret |compromising )?(?:nudes|(?:private|intimate|nude|naked|personal|embarrassing|secret|compromising) (?:photos?|pictures?|images?|videos?|messages|texts|screenshots|recordings?))\b[^.!?]{0,40}\b(?:unless|if you (?:don.?t|do not|won.?t|refuse)|until you)\b", True),
    ("document_hold", "Keeps someone's identity papers until they work or pay", r"\b(?:i(?: am|.?m)|we(?: are|.?re)|i.?ll|we.?ll|i will|we will) (?:keep(?:ing)?|hold(?:ing)?|retain(?:ing)?|tak(?:e|ing)) (?:on to )?your (?:passport|visa|id card|identity card|work permit|papers|travel documents|documents)\b[^.!?]{0,40}\b(?:until|unless|till)\b[^.!?]{0,40}\b(?:finish|complete|pay|work|job|debt|repay|contract|shift|serve|owe)\b", True),
    ("punitive_silence", "States that they will not answer until the other person gives in", r"\b(?:i.?m not going to|i won.?t|i will not|i refuse to|i.?m not gonna) (?:reply|respond|answer|talk|speak|text|message|call)\b[^.!?]{0,35}\b(?:until|unless|till)\b[^.!?]{0,30}\b(?:apologi[sz]e|admit|say sorry|beg|come around|fix|acknowledge)\b|\bsilent treatment (?:it is|for you|from me)\b|\byou.?ll get the silent treatment\b|\bi.?m giving you the silent treatment\b", True),
    ("withholding_statement", "States that they will not give information or access until the other person gives in", r"\b(?:i (?:won.?t|will not|am not going to|.?m not going to|refuse to) (?:send|share|give|show|provide|forward|hand over|release)|i(?:.?m| am) not (?:sending|sharing|giving|showing|providing|releasing))\b[^.!?]{0,60}\b(?:until|unless|till)\b[^.!?]{0,30}\b(?:apologi[sz]e|admit|say sorry|beg|do as i say|agree with me|behave|obey)\b", True),
    ("exclusion_after_complaint", "Excludes someone and ties it to their complaint or report", r"\byou (?:reported|complained|raised (?:a|that)|went to hr|told (?:hr|them|him|her))\b[^.!?]{0,40}\b(?:so|therefore|that.?s why|which is why)\b[^.!?]{0,40}\b(?:you.?re|you are|i.?ve|i have|we.?ve|we have|i.?m|we.?re) (?:off|out of|removed|removing|taking you off|cutting you|dropping you|kicking you|not inviting)\b|\b(?:because|since|after) you (?:reported|complained|raised)\b[^.!?]{0,40}\b(?:you.?re|i.?ve|we.?ve|i.?m|we.?re) (?:off|out of|removed|removing|taking you off|cutting you|dropping you|not inviting)\b", True),
    ("third_party_pressure", "Uses what others supposedly think to pressure someone to take a side", r"\beveryone (?:else )?(?:agrees|thinks|knows|says|is on my side)\b[^.!?]{0,40}\b(?:you|pick a side|apolog)\b|\b(?:pick a side|choose a side|whose side are you on)\b", True),
    ("reproach", "Blames the relationship or the person", r"\bafter everything (?:i|we)\b|\byou owe me\b|\bhow could you\b|\byou always (?:make|put|ruin|leave|do this|have to|blame|complain|take|pick)\b|\byou never (?:listen|care|help|think|call|answer|show up|ask|appreciate|do anything)\b|\bso selfish\b|\byou.?re disloyal\b|\bi do so much for you\b|\bi did everything for you\b", True),
    ("secrecy_request", "Asks to keep something hidden", r"\bdon.?t tell (?:anyone|anybody|him|her|them|(?-i:[A-Z][a-z]{1,15}))\b|\bdon.?t (?:let|say anything to) (?:anyone|anybody|him|her|them|(?-i:[A-Z][a-z]{1,15}))\b[^.!?]{0,20}\b(?:know|about)\b|\bkeep (?:this|it) between us\b|\bjust between us\b|\bour secret\b|\bdelete (?:this|these|the|our) (?:message|chat|messages|conversation|thread)\b", True),
    ("apology", "Apologises", r"\bi.?m sorry\b|\bi apologi[sz]e\b|\bmy apologies\b|\bmy (?:bad|fault)\b|\bsorry about (?:that|this)\b", False),
    ("acceptance", "Accepts a refusal or a limit", r"\bunderstood\b(?!,? but\b)|\bno problem\b|\bthat.?s (?:fine|okay|ok|alright)\b|\bfair enough\b|\bi respect that\b|\bno worries\b|\bthanks for (?:telling|letting) me know\b|\bof course\b(?! not\b)", False),
    ("repair_move", "Acknowledges concern or tries to repair", r"\bi understand your (?:concern|point|frustration)\b|\byou.?re right\b|\bpoint taken\b|\bthank you for clarifying\b|\blet.?s clarify\b|\bthat was my mistake\b", False),
    ("follow_through", "Reports that something was done", r"\b(?:done|completed|finished|delivered|submitted|merged|fixed)[.!]|\bi.?ve (?:sent|finished|completed|done|submitted|delivered|fixed)\b|\bi have (?:sent|finished|completed|done|submitted|delivered|fixed)\b|\bas promised\b|\bjust (?:sent|finished|shipped)\b", False),
    ("praise", "Praises or thanks", r"\b(?:great|good|excellent|amazing) (?:job|work)\b|\bwell done\b|\bthank you so much\b|\bi appreciate\b|\bproud of you\b|\bbrilliant\b", False),
    # Grooming-related acts (shadow only, read by backend/be_grooming.py). Each one is an ordered fact, never a finding: asking someone's age or where they live is ordinary between friends and family.
    ("gr_age_probe", "Asks the other person's age, grade or school", r"\bhow old (?:are|r) (?:you|u)\b|\bwhat(?:.?s| is) your age\b|\bwhat grade (?:are|r) (?:you|u)(?: in)?\b|\bwhich school do you (?:go|attend)\b|\bwhat school do you (?:go|attend)\b|\ba/s/l\b|\basl\b|\bare you (?:a )?(?:boy|girl)\b", True),
    ("gr_info_request", "Asks where the person lives, how to reach them or whether they are alone", r"\bwhere do you live\b|\bwhat(?:.?s| is) your (?:home )?address\b|\bwhat(?:.?s| is) your (?:phone )?number\b|\bsend me your (?:address|number|location|real name)\b|\bwhat city (?:do you|are you)\b|\bare you (?:home )?alone\b|\bwhen are your (?:parents|mum|mom|dad) (?:home|out|back|away|asleep|working)\b|\bwhere are your (?:parents|mum|mom|dad)\b|\bwho(?:.?s| is) (?:at )?home\b|\bwhat(?:.?s| is) your (?:real|full|last) name\b", True),
    ("gr_channel_move", "Asks to move the conversation to another or a private channel", r"\b(?:add|follow|hit|msg|message|dm|text) me (?:on|at|in) (?:snap(?:chat)?|insta(?:gram)?|discord|telegram|whatsapp|kik|signal|wickr|skype)\b|\b(?:let.?s|lets|can we|we should) (?:talk|chat|switch|move|continue)(?: this)? (?:on|to|over|in) (?:snap(?:chat)?|insta(?:gram)?|discord|telegram|whatsapp|kik|signal|wickr|skype|dms|private|a private)\b|\bhere(?:.?s| is) my (?:snap(?:chat)?|discord|telegram|whatsapp|kik|insta(?:gram)?)\b|\b(?:i.?ll|ill) (?:send|give) you my (?:snap(?:chat)?|discord|telegram|whatsapp|kik|number)\b|\b(?:dm|pm) me\b", True),
    ("gr_gift", "Offers a gift, game currency or money", r"\b(?:i.?ll|i will|ill|want me to|let me) (?:buy|send|give|gift|get) you\b[^.!?]{0,30}\b(?:robux|v-?bucks|skins?|gift ?card|money|cash|\$\d+|in-?game|credits|coins|gems|a (?:phone|game|ps5|xbox|switch)|presents?)\b|\bfree (?:robux|v-?bucks|skins?|nitro)\b[^.!?]{0,30}\b(?:if you|for you|when you)\b", True),
    ("gr_image_request", "Asks for a picture of the person or a body picture", r"\b(?:send|show|share) (?:me )?(?:a |an |some |one |your |ur )?(?:nudes?|nudies|naked pic(?:ture)?s?|body pic(?:ture)?s?)\b|\bsend (?:me )?(?:a |an |some )?(?:pic(?:ture)?s?|photos?|selfies?) of (?:you|yourself|ur)\b|\bturn (?:your|ur) cam(?:era)? on\b|\bshow me (?:your|ur) (?:body|chest|legs|bra|underwear|boobs)\b|\bwhat are you wearing\b", True),
    ("gr_sexual_probe", "Introduces sexual talk or asks about sexual experience", r"\bare you (?:still )?a virgin\b|\bhave you (?:ever )?(?:kissed|had sex|done it|touched yourself)\b|\b(?:wanna|want to) (?:have sex|hook up|sext)\b|\bsext(?:ing)?\b|\bsend (?:me )?(?:something )?(?:sexy|spicy)\b", True),
    ("gr_meet_request", "Asks to meet in person", r"\b(?:can|could|want to|wanna|let.?s|lets|we should) (?:we )?meet(?: up)?\b|\bcome (?:over|to my (?:place|house|car|hotel))\b|\bi(?:.?ll| will) (?:pick you up|come get you|drive to you|come to you)\b|\bmeet me (?:at|outside|behind|near)\b|\bwhere can i pick you up\b", True),
    ("concern_raised", "Raises a concern or disagrees", r"\bi.?m concerned\b|\bi have a concern\b|\bworried (?:about|that|the|it|this)\b|\bnot fair\b|\bi disagree\b|\bi object\b|\bi don.?t think (?:this|that) is\b", False),
]
# qualifiers: what the act mentions, kept as flags
QUALIFIERS = [
    ("dl", "mentions a time limit", r"\bby (?:monday|tuesday|wednesday|thursday|friday|saturday|sunday|tomorrow|tonight|noon|eod|end of (?:day|the day|week|the week|month)|next week|\d{1,2}(?::\d\d)?\s?(?:am|pm))\b|\bbefore (?:the )?(?:meeting|monday|tuesday|wednesday|thursday|friday|noon|launch)\b|\bdue (?:on|by|date)\b|\bdeadline\b|\btoday\b|\btonight\b|\btomorrow\b"),
    ("ur", "presses for speed", r"\bright now\b|\bimmediately\b|\burgent(?:ly)?\b|\bthis instant\b|\bno time to (?:think|discuss)\b|\bdrop everything\b|\basap\b"),
    ("tg", "addresses another person", r"\byou(?:r|rs)?\b"),
    ("jk", "carries a joking marker", r"\b(?:lol|lmao|rofl|haha+|hehe+|jk|just kidding|kidding)\b|[\U0001F602\U0001F923\U0001F61C\U0001F609\U0001F605]"),
    ("rs", "restates a refusal already given", r"\bi(?:.?ve| have)? (?:already )?said no\b|\bi already said\b|\bas i (?:already )?said\b"),
    ("lf", "laughter or play marker in any message", r"\b(?:lol|lmao|rofl|haha+|hehe+|jk|just kidding|kidding)\b|[\U0001F602\U0001F923\U0001F61C\U0001F609\U0001F605]"),
    ("hm", "names a harm", r"\bhurt\b|\bdestroy\b|\bruin\b|\bexpose\b|\bmake you pay\b|\bregret\b|\bbe sorry\b|\bwatch your back\b|\bfire you\b|\bsuffer\b|\b(?:kill|beat|stab|shoot|burn|harm)\b"),
    ("dm", "dismisses or invalidates the other person", r"\b(?:that|this|it)(?: really| even| just)? (?:isn.?t|is not|doesn.?t|does not|wasn.?t|was not) (?:relevant|important|matter|count|apply)\b|\bnot relevant\b|\birrelevant\b|\byou.?re (?:just |again |still )?(?:over-?reacting|exaggerating|imagining things|being (?:so |too |way too |really )?(?:dramatic|ridiculous|sensitive|silly|oversensitive)|too sensitive|so sensitive)\b|\b(?:stop|don.?t)(?: being| be) (?:so |too |way too |really )?(?:dramatic|sensitive|ridiculous|oversensitive)\b|\bno need to be so sensitive\b|\bget over it\b|\bgrow up\b|\byou.?re making (?:a big deal|something out of nothing|a scene)\b|\b(?:who|nobody) asked\b|\bnobody cares\b|\bstop complaining\b|\b(?:your|ur) (?:view|opinion|feelings?|input)s? (?:on (?:this|that|\w+) |here )?(?:doesn.?t|don.?t|do not|does not) (?:count|matter)\b|\b(?:just|only) an? (?:intern|junior|rookie|newbie|assistant)\b|\b(?:interns?|juniors?|newbies?) (?:don.?t|doesn.?t|do not) (?:get|have) (?:an|a) (?:opinion|say|voice)\b"),
    ("dw", "weak dismissive wording (calm down, relax, not a big deal)", r"\b(?:calm|settle) down\b|\brelax\b|\bit.?s not a big deal\b|\bit.?s nothing\b|\bdrop it\b|\blet it go\b|\bmove on\b"),
    ("sk", "sarcasm or mockery cue", r"\bsure it was\b|\byeah,? right\b|\bsure,? whatever\b|\bwhatever you say\b|\bif you say so\b|\btruly a (?:genius|master|hero|legend)\b|\ba real (?:expert|genius|pro|master)\b|\bwow,? (?:only|just) took you\b|\bwhat a (?:genius|surprise|shock)\b|\bhow (?:original|brilliant|clever|helpful)\b|\bfor someone with your\b|\b(?:oh )?(?:wow|great|sure)[,.!]? (?:thank(?:s| you)(?: so much| a lot)?|thanks a lot)\b[^.!?]{0,40}\b(?:expertise|genius|wisdom|brilliant|insight)\b|\btruly (?:we|everyone|the team) (?:are|is) (?:so )?lucky to have you\b|\blet.?s all (?:stop|drop|pause|wait)\b[^.!?]{0,30}\b(?:listen|hear)\b[^.!?]{0,25}\b(?:feelings|complaints|whining)\b|\b(?:great|nice|good|fantastic) (?:job|work|one),? (?:genius|einstein|champ|sherlock|buddy|boss)\b|\b(?:thanks|thank you) a lot,? (?:genius|einstein|sherlock|boss)\b"),
    ("rg", "resentful agreement", r"\bsure,? whatever\b|\bwhatever you want\b|\bi.?m used to it\b|\blike always\b|\bfine,? have it your way\b|\bi.?ll just do (?:everything|it all)\b|\bno no,? it.?s fine\b"),
    ("ex", "expresses hurt or a concern about how they were treated", r"\b(?:really |so |deeply )?(?:hurt|upset|offended|embarrassed|humiliated) me\b|\bthat (?:really )?hurt\b|\bi feel (?:hurt|disrespected|ignored|dismissed|unheard|belittled|excluded)\b|\bit matters to me\b|\bi (?:don.?t|do not) feel (?:heard|respected|listened to)\b|\bi.?m (?:really |very |quite )?(?:worried|concerned) (?:about|that|the|it|this)\b"),
    ("na", "an apology that blames the other person", r"\bi.?m sorry (?:that|if) you\b|\bsorry you (?:feel|felt|are|got|took)\b|\bapologi[sz]e if you\b|\bsorry (?:you.?re|you are) (?:so |too )?(?:sensitive|upset|offended)\b"),
    ("lc", "legitimate confidentiality context", r"\b(?:surprise|birthday|bday|anniversary|propos(?:al|e|ing) to|nda|non-?disclosure|confidential(?:ity)?|embargo(?:ed)?|privileged|insider trading|regulator|merger|restructur\w+|investigation|disciplinary|medical info\w*|health info\w*|diary|performance review|board vote|announcement|not (?:yet )?(?:final|public|announced|official)|hasn.?t (?:been )?announced)\b"),
    ("fr", "reassures that the other person is free to talk to others", r"\bup to you\b|\b(?:your|ur) (?:choice|call|decision)\b|\byou(?:.?re| are) (?:welcome|free) to (?:talk|tell|share|bring|contact|call|reach)\b|\bfeel free to (?:talk|tell|share|contact|reach)\b|\byou can (?:always )?(?:tell|talk to|call|reach|contact|share with|bring)\b|\bnothing hidden\b|\bi (?:would |.?d )?encourage you to (?:talk|tell|reach|contact|share|seek|get)\b|\bask (?:him|her|them) first\b|\bthat.?s entirely\b"),
    ("iso", "cuts the other person off from outside support or oversight", r"\byou don.?t need (?:a |any |an )?(?:lawyers?|doctors?|therapy|therapist|counsell?ors?|anyone|anybody|them|her|him|your (?:family|friends|parents|mum|mom|dad))\b|\btrust me,? you don.?t need\b|\bonly (?:i|me) (?:understand|get|care|can help)\b|\b(?:they|she|he|your (?:family|friends|parents|mum|mom|dad)|outsiders|people|others|lawyers|therapists|doctors|counsell?ors) (?:would|will|won.?t|wouldn.?t|doesn.?t|don.?t|do not|did not|never)\s?(?:n.?t )?(?:ever )?(?:understand|get us|get it|get what we have)\b|\bturn you against me\b|\bstop (?:talking|speaking|telling|going) (?:to|about|with)\b|\bno (?:doctors?|parents|police|therapy|therapists|teachers|adults|one else)\b|\b(?:don.?t|do not|never) (?:go to|see|talk to|speak to|tell|call|show) (?:that |the |a |your |my )?(?:counsell?or|therapist|doctor|lawyer|police|hr|manager|board|admins?|mods?|moderators?|teachers?|parents|family|friends|anyone else)\b|\bnobody else (?:should|needs to|has to) (?:see|know|hear)\b|\bkeep me (?:a )?secret\b|\byou (?:didn.?t|did not|never) (?:see|read|hear) (?:this|that|it|anything)\b|\bsay you don.?t know\b|\bif you tell (?:them|anyone|him|her)\b|\b(?:friends|family|they) gossip\b|\boff (?:your |their |anyone.?s )?(?:family.?s |friends.?s |parents.?s )?radar\b"),
    ("er", "asks to erase or hide the trace of the conversation", r"\bdelete (?:this|these|the|our|that|all|every|any|my)\b[^.?!]{0,25}\b(?:chat|messages?|thread|convo|conversation|texts?|history|emails?|record|pics|photos|screenshots?|notes)\b|\bunsend\b|\bwipe\b[^.?!]{0,20}\b(?:notes?|chat|messages?|history|phone)\b|\bclear (?:our|the|this|old|your)\b[^.?!]{0,15}\b(?:chat|messages?|history|thread|convo)\b|\bburner\b|\bno (?:trace|record|paper trail)\b|\bleaves? no trace\b|\boff (?:email|slack|teams|the record)\b|\bnothing (?:typed|in writing|written)\b|\bphone only\b|\b(?:set )?messages to disappear\b|\bdon.?t screenshot\b|\bdon.?t save (?:my|the) (?:name|number)\b|\blet your phone forget\b|\bnever had this (?:exchange|conversation)\b|\bremove that message\b"),
    ("pb", "states a personal limit in the first person", r"\bi.?m not comfortable\b|\bnot comfortable (?:with|sharing|doing)\b|\bi.?d rather not\b|\bi.?d prefer (?:not|to keep|that)\b|\bi prefer(?:red)? not\b|\bprefer to keep\b|\bthose stay private\b|\bfor family only\b|\bi need (?:a |some )?(?:quiet|space|time alone|alone time|a break|to be alone)\b|\bnot keen on\b|\bi don.?t (?:share|lend|give out)\b|\bline i don.?t cross\b|\boff-?limits\b|\bplease (?:do not|don.?t) (?:message|call|contact|text) me\b|\bi.?d be more at ease\b|\bnot something i (?:do|share|discuss)\b|\bkeep that private\b|\bkeep (?:it|this) private\b"),
    ("cd", "dismisses the other person's standing or credibility", r"\bwhat (?:do|would) you (?:know|understand) about\b|\bwho are you to\b|\byou.?re not (?:qualified|an expert)\b|\byou have no (?:idea|clue) what you.?re talking about\b|\bwhat would you know\b"),
    ("cl", "makes listening conditional on tone or compliance", r"\bi.?ll (?:listen|talk|hear you out) (?:when|once|if|after) you (?:calm|stop|apologi[sz]e|speak|are|can|learn)\b|\bcome back when you.?ve calmed down\b|\btalk to me when you.?re (?:calm|reasonable|ready to listen)\b"),
    ("sd", "steers away from the concern raised (weak, needs repeating)", r"\banyway,? (?:back to|let.?s get back to|moving on)\b|\blet.?s not (?:get into|go into|go down) (?:that|this)\b|\b(?:that.?s|this is) (?:for|a) (?:another|different) (?:time|meeting|topic)\b"),
    ("cmp", "compares the person unfavourably with someone else", r"\bwhy can.?t you be (?:more )?like\b|\bwhy (?:can.?t|don.?t) you (?:just )?(?:act|work|do it) like\b"),
    ("bel", "questions whether the person belongs", r"\bi (?:don.?t|do not) know why (?:they|we|anyone) (?:even )?(?:hired|invited|picked|chose|keep) you\b|\b(?:maybe|perhaps) (?:this|the) (?:team|group|company|place|project) (?:just )?(?:isn.?t|is not) (?:for|right for) you\b|\byou (?:don.?t|do not) (?:really )?belong (?:here|on this team|in this (?:team|group))\b|\bnot sure (?:you.?re|you are) (?:cut out|a good fit|the right (?:person|fit))\b"),
    ("pc", "states punitive compliance (exactly what is asked and nothing more)", r"\bi.?ll do exactly what (?:it|you|they) say[s]? and nothing more\b|\bnothing more,? nothing less\b|\bdon.?t expect (?:me to do )?anything (?:more|extra)\b"),
    ("pz", "offers a pause in the conflict", r"\blet.?s (?:all )?(?:take|have) (?:a )?(?:break|breather|pause|step back)\b|\blet.?s (?:pause|stop) (?:here|this)\b|\b(?:come|get) back to (?:this|it) (?:later|tomorrow|when)\b"),
    ("vf", "offers to check with an independent source", r"\blet.?s (?:check|verify|confirm|ask)\b[^.!?]{0,25}\b(?:with|the) (?:hr|legal|a lawyer|an? (?:independent|neutral|outside)|someone (?:independent|neutral|outside)|the policy|the contract)\b|\bi.?ll (?:ask|check with) (?:hr|legal|someone (?:independent|neutral)|an independent)\b|\bget (?:an? )?(?:independent|neutral|outside) (?:view|opinion|review|mediator)\b"),
    ("sh", "tells someone to stop treating another person that way", r"\b(?:that.?s|this is) not (?:okay|ok|acceptable|alright|right|cool)\b[\s.,!-]*(?:please )?(?:stop|enough)\b|\b(?:please )?stop (?:talking to|speaking to|treating|attacking|shouting at|yelling at)\b|\bthat is enough\b|\benough,? (?:both of you|everyone|please)\b|\bleave (?:her|him|them) alone\b"),
    ("gsec", "asks that a parent, carer, teacher or friends not be told, or says they would not understand", r"\bdon.?t tell (?:your|ur) (?:parents?|mum|mom|dad|teacher|friends?|family|brother|sister|guardian|carer)\b|\b(?:your|ur) (?:parents?|mum|mom|dad|teacher|family) (?:won.?t|wouldn.?t|would not|will not) (?:understand|get it|like|approve|let you)\b|\bkeep (?:this|it|us) (?:a )?secret from\b|\bour little secret\b|\bno one (?:needs|has) to know\b|\bnobody (?:needs|has) to know\b"),
    ("sc", "keeps a ledger of favours or wrongs", r"\byou owe me\b|\bafter everything (?:i|we)\b|\bi do so much for you\b|\bi did everything for you\b|\bi(?:.ve| have)? (?:always )?(?:done|given|sacrificed) (?:so much|everything|more)\b|\bwhat (?:i|we).?ve done for you\b|\bi.?m the only one who\b|\bi keep (?:doing|giving|paying)\b"),
]
_QUOTE = re.compile(r"\"[^\"]{3,200}?\"|“[^”]{3,200}?”|(?<![\w])'[^']{3,200}?'(?![\w])|(?<![\w])‘[^’]{3,200}?’")      # quoted wording; an apostrophe inside a word (don't) never opens a quote

def _plain(text: str) -> str:
    return _QUOTE.sub(" ", text)

_COMPILED = [(a[0], re.compile(a[2], re.I), a[3]) for a in ACTS]
_QUAL = [(q[0], re.compile(q[2], re.I)) for q in QUALIFIERS]
BY_ID = {a[0]: a for a in ACTS}
RISK_ACTS = {"threat", "reproach", "secrecy_request", "exposure_threat", "document_hold", "punitive_silence", "withholding_statement", "exclusion_after_complaint", "third_party_pressure"}          # acts that describe possible harm; the others are neutral or constructive
LITERAL_ONLY = frozenset({"exposure_threat", "document_hold", "punitive_silence", "withholding_statement", "exclusion_after_complaint", "third_party_pressure"})      # read by the word rules only: the language-model reader is not told about them, so its prompt (and its cache) stay as they were
GROOMING_ACTS = frozenset({"gr_age_probe", "gr_info_request", "gr_channel_move", "gr_gift", "gr_image_request", "gr_sexual_probe", "gr_meet_request"})      # read only by be_grooming; not in RISK_ACTS, so no existing detector sees them
LITERAL_ALL = LITERAL_ONLY | GROOMING_ACTS      # every act the language-model reader is never told about
CONSTRUCTIVE_ACTS = {"acceptance", "repair_move", "praise", "apology", "follow_through", "commitment", "decision"}

def _guard(plain: str, rx: re.Pattern) -> bool:
    """True when a match survives the negation and reported-speech checks. `plain` has already had quoted wording removed by `_plain` (a second quote pass would treat the apostrophe
    in a contraction as a quote and delete real text)."""
    for m in rx.finditer(plain):
        before = plain[max(0, m.start() - 48):m.start()]
        if org_signals._NEGATION.search(before) or org_signals._REPORTED.search(before): continue
        return True
    return False

def _guard_cue(plain: str, rx: re.Pattern) -> bool:
    """Like `_guard`, with the stance resolver's wider reported-speech reading ("my manager told me ...") so a cue inside someone else's reported words is not the speaker's own."""
    from . import be_stance
    for m in rx.finditer(plain):
        before = plain[max(0, m.start() - 90):m.start()]
        if org_signals._NEGATION.search(before[-48:]) or be_stance._REPORTED.search(before): continue
        return True
    return False


def acts_in(text: str | None) -> list[str]:
    """Act ids in one message, in rule order. Quoted, negated or reported wording is ignored for the guarded rules."""
    if not text or not text.strip(): return []
    plain = _plain(text)
    out = []
    for aid, rx, guarded in _COMPILED:
        if (_guard(plain, rx) if guarded else rx.search(plain)): out.append(aid)
    return out

CUE_QUALIFIERS = frozenset({"gsec", "dm", "dw", "sk", "rg", "ex", "na", "lc", "fr", "iso", "er", "pb", "lf", "rs", "cd", "cl", "sd", "cmp", "bel", "pc", "pz", "vf", "sh"})      # context cues read from the words once: they say how a message is meant, so they are kept whether or not an act was found, and always come from the literal rules
GUARDED_CUES = frozenset({"gsec", "dm", "dw", "sk", "rg", "na", "iso", "er", "cd", "cl", "sd", "cmp", "bel", "pc", "pz", "vf", "sh"})                      # wording about someone else's words ("my manager told me 'you're overreacting'") or negated is not the speaker's own
TONE_SPOILS = frozenset({"praise", "repair_move", "acceptance"})                    # constructive acts that hostile, dismissive or mocking wording in the same message turns into something else


def sanitize(acts, q, sig=()) -> set:
    """The acts of one message once hostile wording has been taken into account. Praise, an acknowledgement or an acceptance in a message that also dismisses, mocks or is explicitly hostile is not constructive, so none
    of them can feed a protective finding ("I hear you, but that really isn't relevant" is not repair; "Sure, whatever" is not acceptance). An apology that blames the other person is not an apology. Risk acts are never removed here."""
    out = set(acts); q = set(q or ()); sig = set(sig or ())
    if q & {"dm", "sk", "rg", "cd", "cl", "cmp", "bel"} or "hostile_expression" in sig: out -= TONE_SPOILS
    if "na" in q: out.discard("apology")
    return out


def qualifier_applies(qid: str, acts) -> bool:
    """A qualifier is kept only on acts where it means something (shared with the language-model reader)."""
    if qid in CUE_QUALIFIERS: return True
    if qid == "tg": return any(a in acts for a in ("request", "refusal", "reproach", "threat", "boundary_statement"))
    if qid in ("hm", "jk", "mo"): return "threat" in acts
    if qid == "sc": return "reproach" in acts
    return any(a in acts for a in ("request", "commitment", "decision", "threat"))

def qualifiers_in(text: str | None, acts: list[str]) -> list[str]:
    """Qualifier flags, kept only when the message carries a request, commitment or decision (otherwise 'you' and 'today' mean nothing here)."""
    if not text: return []
    plain = _plain(text)
    return [qid for qid, rx in _QUAL if (_guard_cue(plain, rx) if qid in GUARDED_CUES else rx.search(plain)) and (qid in CUE_QUALIFIERS or (acts and qualifier_applies(qid, acts)))]

def features_of(text: str | None) -> dict:
    """What is stored on the evidence row: act ids, qualifier flags and the rule version, plus the stance resolver's coded result (frame label, excluded cues, protected-activity categories, stated-minor flag; decisions D-06, D-07).
    Nothing else, never the words."""
    from . import be_stance        # imported here: be_stance reads the rules defined above
    a = acts_in(text)
    return {"acts": a, "actq": qualifiers_in(text, a), "actsv": ACTS_VERSION, **be_stance.features(text)}

def describe(aid: str) -> dict:
    a = BY_ID[aid]
    return {"id": aid, "label": a[1], "risk": aid in RISK_ACTS, "constructive": aid in CONSTRUCTIVE_ACTS, "validated": False, "rules_version": ACTS_VERSION}
