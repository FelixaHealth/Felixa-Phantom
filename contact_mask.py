"""Masking before any model. Emails, links (with or without https://), web and IP addresses, @handles, phone, card, account and ID numbers and street addresses become [email], [link], [handle], [phone] and [address].

The masked text is only what a model sees. Evidence on the page always shows the original text kept on this computer. If a model repeats a placeholder in its answer, `unmask_words` turns it into plain words
("a link", "an address") so a placeholder never reaches the page. Nothing here keeps or logs text.

The rules lean toward masking (a missed phone number is worse than a masked time) but leave ordinary text alone: dates, times, prices written with spaces ("1 000 000"), versions ("10.0.19045"), order and ticket numbers
with their word in front ("order #1234567", "pedido nº 7654321", "bestelling 7654321", "RMA 55667788"), set scores, decimals, "e.g.", "Mr." and "ok.Thanks" stay as they are. Street addresses are read in ANY case (chat text on a phone is often lower case), but only when a street word
AND a house number both stand there, and a word that is no part of a street name ("the", "minutes", "times") ends the name. Where a rule has to guess, it says so next to the rule.
A name after a platform word ("insta", "snap", "tiktok" ...) and a number after an ID word ("passport", "DNI", "Ausweis" ...) are read when the little words of the languages of the app stand between them ("mi DNI es ...",
"mój insta to ...", "mon insta c'est ...", "il mio passaporto è ...", "meine Ausweisnummer ist ..."): the lists of those words (_IS_LIST, _ID_WORDS) are in the code and are never complete.
Every rule is bounded, so that a long run of letters, digits, dots, dashes or spaces cannot make them slow (tests/test_audit_guard.py and tests/test_audit2_mask.py time them on hostile text).

NOT masked (limits, not promises): an email or number said in words in another way than "name at host dot com", "name(at)host(dot)com" and seven or more digit words with a repeat; a lone zip code and city ("10115 Berlin"), a lone
UK, Dutch or Spanish postcode; a street name without a house number ("I live on Baker Street", "House number 7, green lane") and a street written without its street word and in lower case ("na długiej 5"); a handle after "is" (or its
word in another language) that is a plain word ("my IG is johndoe", "mi insta es sarah"); an ID number more than six words after its word; a link or an email written with spaces ("anna . kowalska @ gmail . com", "evil-site .com"); dates of birth, plates, VINs, MAC addresses, an IMEI without its word; an address in a script other than
Latin; a US state that is also an everyday word ("in", "or", "me", "ok") without a comma before it; a zip code of digits ("my zip is 90210"); a street of Norway or Denmark written "Karl Johans gate 12" or "Ege Allé 4"; a map position
with decimal commas and no letter ("52,2297 21,0122"); a MAC address; a user name after "my user is X on that site". A four-part number such as 14.0.0.123 cannot be told from an IP address and is masked as a link; 1.2.3.4 alone stays.
A list of three groups of digits with commas ("100,200,300") looks like a phone number written with commas, as it does with spaces, and is masked.

Wave 4 (the third check): 142 lines of contact details written before the fixes, in the plain wordings people use: the masker of before wave 3 let 53.5 percent of them through, the masker of wave 3 47.2 percent, now 3.5 percent (5 lines).
110 lines written after the fixes and not tuned on: 18.2, 10.0 and 1.8 percent (2 lines). Of 171 harmless lines next to the new rules one changes (a list of three numbers). `cut_masked` masks a text first and cuts it after, for a caller that
has to shorten a message before a model sees it."""
from __future__ import annotations
import re


def _alt(words) -> str:
    """A regex piece that matches any of the words, built as a prefix tree: a word that does not fit is dropped after a few steps and not after one try per word, so the long word lists below stay fast."""
    root: dict = {}
    for w in words:
        node = root
        for ch in w: node = node.setdefault(ch, {})
        node[""] = {}

    def build(node: dict) -> str:
        kids = sorted(k for k in node if k)
        if not kids: return ""
        parts = [re.escape(k) + build(node[k]) for k in kids]
        if "" in node: return "(?:" + "|".join(parts) + ")?"
        return parts[0] if len(parts) == 1 else "(?:" + "|".join(parts) + ")"
    return build(root)


# ---- clean-up ----------------------------------------------------------------------------------------------------------------------------------------------------------------
_INVISIBLE = "\u200b\u200c\u200d\u2060\ufeff\u00ad\u180e\u200e\u200f\u2061\u2062\u2063\u2064\u034f"
_INVISIBLE_RUN = re.compile("(?<=[\\x00-\\x7f])[" + _INVISIBLE + "]+|(?<![" + _INVISIBLE + "])[" + _INVISIBLE + "]+(?=[\\x00-\\x7f])")          # a zero-width character next to a plain ASCII character splits a number, an email or a link for the rules and hides nothing from a reader: it goes
_FULLWIDTH = {0xFF20: "@", 0xFE6B: "@", 0xFF0E: ".", 0xFF3F: "_"}                                                  # the full-width @ . _ are the same characters for a reader (letters and digits already count as letters and digits)


def _clean(text: str) -> str:
    """The text without invisible characters that sit next to plain characters (emoji joiners and the joiners of other scripts stay: they sit between two non-ASCII characters) and with full-width @ . _ made plain."""
    if text.isascii(): return text
    return _INVISIBLE_RUN.sub("", text).translate(_FULLWIDTH)


# ---- email -------------------------------------------------------------------------------------------------------------------------------------------------------------------
EMAIL = re.compile(r"(?<![\w.+'-])[\w.+'-]+@[\w-]+(?:\.[\w-]+)+")                      # starts at the start of a run of name characters only (a long run without an @ is read once, not once per letter)
_EMAIL_NODOT = re.compile(r"(?<![\w.+'-])(?=[\w.+'-]*[^\W\d_])[\w.+'-]+@[^\W\d_][\w-]{1,30}(?![\w@-]|\.\w)")      # anna@localhost, name@gmail: a name with a letter, an @ and a word with no dot
_AT_WORD = _alt("at arroba ät małpa malpa chez arobase arobas arobaz chiocciola apenstaartje klammeraffe zavinac zavináč kukac snabel-a".split())
_DOT_WORD = _alt("dot punkt punto point kropka ponto punt tecka tečka pont punktum".split())
_DEFANG = re.compile(r"(?<=\w)\s*[\[({]\s*(?:\.|dot)\s*[\])}]\s*(?=\w)", re.I)                              # example[.]com, example (dot) com
_TLD_WORD = _alt("com org net edu gov io co uk de fr es it pl nl ru ch at be se no dk fi pt br mx ca au nz info biz eu".split())
_OPEN, _CLOSE = r"[(\[{<]", r"[)\]}>]"
EMAIL_BR = re.compile(rf"(?<![\w.+'-])[\w.+'-]+\s*{_OPEN}\s*(?:{_AT_WORD}|@)\s*{_CLOSE}\s*[\w-]+(?:(?:\s*{_OPEN}\s*(?:{_DOT_WORD})\s*{_CLOSE}\s*|\.)[\w-]+)+", re.I)       # anna(at)gmail.com, anna [at] gmail [dot] com
EMAIL_WORDS = re.compile(rf"(?<![\w.+'-])[\w.+'-]{{2,40}}(?:\s+(?:{_DOT_WORD})\s+[\w.+'-]{{2,40}}){{0,3}}\s+(?:{_AT_WORD})\s+[\w-]{{2,30}}(?:\s+(?:{_DOT_WORD})\s+[\w-]{{2,30}}){{0,3}}\s+(?:{_DOT_WORD})\s+(?:{_TLD_WORD})(?![\w-])", re.I)     # anna at gmail dot com (a known ending after "dot")

_EMAIL_AT = re.compile(rf"(?<![\w.+'-])([\w.+'-]{{2,40}})\s+at\s+((?:[\w-]{{1,30}}\.){{1,3}}(?:{_TLD_WORD}))(?![\w-])", re.I)
_MAIL_HOSTS = frozenset("gmail yahoo hotmail outlook icloud wp o2 onet interia gmx web mail protonmail proton live aol yandex zoho msn orange free libero tiscali ziggo sapo qq 163 me pm fastmail".split())


def _email_at(m: re.Match) -> str:
    """"maria at gmail.com": an email when the name looks like one (a dot, digit, _ - or +) or the host is a mail provider; "look at amazon.com" is not."""
    return "[email]" if re.search(r"[._+\d-]", m.group(1)) or m.group(2).split(".")[0].lower() in _MAIL_HOSTS else m.group(0)


# ---- links -------------------------------------------------------------------------------------------------------------------------------------------------------------------
_HOST = r"(?:[\w-]{1,63}\.){1,8}"                                   # one or more labels, each followed by a dot
_END = r"[^\s<>\"')\]\.,;:!?]"                                      # a character a link may end on (not the full stop, comma or question mark that ends a sentence)
_ANY = r"[^\s<>\"')\]]"
_PATH = rf"/(?:{_ANY}*{_END})?"                                     # "/" or "/something"
_PATH1 = rf"/(?:{_ANY}*{_END})"                                     # a path with something after the slash
_TLD_OLD = "com|org|net|io|co|ca|uk|de|fr|eu|app|ai|dev|me|ly|us|biz|info|edu|gov"                                          # these endings make a link on their own, in any case
_TLD_BARE = ("xyz|online|site|shop|tech|club|icu|buzz|vip|mobi|asia|cc|ws|vc|tv|gg|gl|tk|ml|ga|cf|gq|onion|"               # these too, but only in lower case (so "Thanks.Life" is a sentence) and no word that is also a
             "pl|ru|nl|es|se|dk|fi|cz|sk|hu|ro|bg|gr|pt|br|mx|cl|pe|au|nz|jp|cn|kr|sg|hk|tw|za|ng|ke|ie|ch|ua|lt|lv|ee|tr|il|ae|sa|pk|bd|ph|vn|th")   # common name in code ("obj.store", "x.link", "page.top")
URL = re.compile(
    rf"(?:\b[a-z][a-z0-9+.-]{{1,12}}://|\bwww\.){_ANY}*{_END}"                                                       # a scheme (https://, ftp://) or www.
    rf"|\b{_HOST}(?:(?i:{_TLD_OLD})|(?-i:{_TLD_BARE}))(?![\w@-])(?::\d{{2,5}})?(?:{_PATH})?"                         # a known ending, with or without a path
    rf"|\b{_HOST}(?-i:[a-z]{{2,24}})(?::\d{{2,5}})?{_PATH1}", re.I)                                                  # any lower-case ending, but then a path is needed (youtu.be/x, discord.gg/x, linktr.ee/x, notion.so/x)
_TLD_EXT = _alt("store live fun cloud agency network email team space website page link top pro world today life studio digital center zone media news social chat games game bet cam".split())
_EXT_LINK = re.compile(rf"(?<![\w@./-])(?:[\w-]{{1,40}}\.){{1,4}}(?-i:{_TLD_EXT})(?![\w@-]|\.\w)(?::\d{{2,5}})?(?:{_PATH})?", re.I)         # evil-site.store, deals24.live: more endings, but only when a name has a dash or a digit ("obj.store", "user.email", "page.top" are code)


def _ext_link(m: re.Match) -> str:
    host = m.group(0).split("/")[0].rsplit(".", 1)[0]
    return "[link]" if re.search(r"[-\d]", host) else m.group(0)


_TLD_DOT = _alt("com org net edu gov io uk de fr pl nl ru ch se dk fi pt br mx ca au nz info biz eu".split())
_LINK_WORDS = re.compile(rf"(?<![\w.@-])([\w-]{{2,40}})\s+dot\s+(?:{_TLD_DOT})(?![\w-])", re.I)         # evil-site dot com


def _link_words(m: re.Match) -> str:
    return m.group(0) if m.group(1).lower() in _LINK_WORDS_NOT else "[link]"


# ---- IP addresses and ports --------------------------------------------------------------------------------------------------------------------------------------------------
_OCT = r"(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)"
IPV4 = re.compile(rf"(?<![\w.:/@-])(?<!\d\.)(?:{_OCT}\.){{3}}{_OCT}(?![\w@-]|\.\d)(?::\d{{2,5}}(?!\d))?(?:{_PATH})?")
_IP_CUE = re.compile(r"\b(?:ip|dns|host|server|ssh|ping|vpn|proxy|gateway|router|address|addr|telnet|curl|wget|traceroute|nslookup|connect(?:ed)?(?: to)?)\s*(?:is|=|:)?\s*$", re.I)


def _ipv4(m: re.Match) -> str:
    s = m.group(0)
    if ":" in s or "/" in s: return "[link]"                                                  # an address with a port or a path is a machine, not a version
    a, b = (int(x) for x in s.split(".")[:2])
    if sum(c.isdigit() for c in s) >= 7 or a == 10 or (a == 192 and b == 168) or (a == 172 and 16 <= b <= 31) or (a == 169 and b == 254): return "[link]"
    return "[link]" if _IP_CUE.search(m.string, max(0, m.start() - 24), m.start()) else s     # 1.2.3.4 alone is more likely a version


_H4 = r"[0-9A-Fa-f]{1,4}"
IPV6 = re.compile(rf"(?<![\w:.])(?:(?:{_H4}:){{7}}{_H4}|(?:{_H4}(?::{_H4}){{0,6}})?::(?:{_H4}(?::{_H4}){{0,6}})?)(?:/\d{{1,3}})?(?![\w:]|\.\d)")


def _ipv6(m: re.Match) -> str:
    s = m.group(0); core = s.split("/")[0]
    if not re.search(r"\d", core) or core == "::1": return s                                  # "dead::beef", "a::b": words, not an address; ::1 is the machine itself
    if "::" in core and len([g for g in core.split(":") if g]) < 3 and not re.search(r"[A-Fa-f]", core) and core != "::1": return s       # "10::30" can be a typo for a time
    return "[link]"


_LOCAL_HOST = re.compile(rf"(?<![\w.@/-])(?:[\w-]{{1,63}}\.){{1,8}}(?:local|lan|internal|corp|intranet):\d{{2,5}}(?![\w])(?:{_PATH})?", re.I)               # db.internal.acme.local:5432, raspberrypi.local:8080: a machine of a private network, with its port
_LOCALHOST = re.compile(rf"(?<![\w.@/-])localhost:\d{{2,5}}(?![\w])(?:{_PATH})?", re.I)

# ---- handles: @name, and a name after "IG:", "snap:" and the like ------------------------------------------------------------------------------------------------------------
_GROUP_WORDS = frozenset("everyone everybody here all channel group team admin admins mods moderators anyone someone".split())            # @everyone is a call to the group, not a person
_NOT_HANDLE = frozenset("""ok okay yes no yeah yep nope sure fine maybe please thanks thank hi hey hello later soon now here there this that the and but not can will is it we you i so if or to of in on at for was are do
did have has had see let lets just also still again today tomorrow never always good great nice cool done same next new old more less all any some none what why how when where who me my mine your yours
with from about because only very really actually then than they them he she her him his its our their an as by up out off over be been being am were would could should may might must shall one two three yesterday tonight
morning evening there's here's it's i'm we're they're thats yes! working down off up busy ready fine""".split())
_AT = re.compile(r"(?<![\w@])@(\w(?:[\w.]{0,28}\w)?)")
_PLAT = _alt("ig insta instagram snap snapchat tiktok tg telegram twitter discord skype kik wechat facebook fb steam psn gamertag username handle ign twitch reddit kakao kakaotalk viber vk qq bluesky mastodon onlyfans xbox roblox bereal venmo cashapp instagramie snapie snapchacie tiktoku telegramie discordzie facebooku twitterze twitchu skypie steamie".split())
# The small words between a platform word and its name, in the languages of the app: "my insta IS sarah_j92", "mi insta ES ...", "meu snap É ...", "il mio insta È ...", "mon insta C'EST ...", "mein snap IST ...", "mijn insta IS ...",
# "mój insta TO ...". A word list, so it is never complete; it stands for the sentence "<platform> is <name>" and for "on <platform> as <name>". After one of these only a name that looks like a handle (an underscore, a dot or
# a digit, and a letter) is taken, as after "is": a plain word stays ("mi insta es muy aburrido", "mój snap to fajna aplikacja").
_IS_LIST = ("is are was were it's it’s its that's that’s thats as "                                                       # English
            "es era fue son como soy sou é foi são è e' e’ sono come "                                                             # Spanish, Portuguese, Italian (e' is how è is often typed)
            "est c'est c’est était etait comme "                                                                           # French
            "ist war sind lautet lauten heißt heisst als "                                                                 # German
            "zijn luidt heet to jest był była było są brzmi jako "                                                         # Dutch (is, was, als are shared with English and German), Polish
            "är heter be sería seria será sera serait sarà sarebbe wäre waere").split() + ["se llama", "se chama", "chama-se", "si chiama", "s'appelle", "s’appelle", "nazywa się", "might be", "should be", "may be", "must be", "will be", "would be", "wird sein"]   # Swedish, Norwegian; "is called" in a few languages
_IS_WORDS = _alt(_IS_LIST)
_ADV_LIST = "called named simply basically really literally usually mostly now currently still just also actually then ahora ya actualmente jetzt nun momenteel nu teraz obecnie maintenant adesso attualmente agora atualmente".split()
_ADV_WORDS = _alt(_ADV_LIST)
_IS_SEP = rf"(?:\s*,\s*|\s+)(?:{_IS_WORDS})(?![\w'’])\s*(?:[:=]\s*)?(?:(?:{_ADV_WORDS})(?![\w'’])\s+)?"                                # " is ", ", c'est ", " es: ", " is now "
_LABEL_NOUN = _alt("""id name handle user username tag account acc nick nickname me profile page link
cuenta perfil usuario nombre conta usuário compte profil pseudo nom nome profilo utente konto seite naam nazwa gebruikersnaam benutzername nutzername gamertag
actual atual attuale actuel aktuell aktuelle huidige obecny current""".split())
_LABEL_TAIL = rf"(?:(?:[-‑]|\s+)?(?:{_LABEL_NOUN})(?![\w]))?(?:['’]s)?"                                                              # "insta name", "insta account", "tiktok-name", "tiktok-naam", "snap actual"
_USER_WORD = _alt("""nick nickname login alias pseudo usuario usuário usuaria usuária utente utilisateur utilisatrice identifiant benutzername nutzername benutzer gebruikersnaam gebruiker
użytkownik użytkownika uzytkownik uzytkownika brukernavn användarnamn""".split())
_LABELLED = re.compile(rf"\b({_PLAT}){_LABEL_TAIL}{_LABEL_TAIL}"
                       rf"(\s*[:=]\s*|{_IS_SEP}|\s+(?:=|-|–|—)\s+|\s*(?:→|➜|=>|->)\s*|\s*[(\[]\s*|\s+(?!(?:{_PLAT}|{_LABEL_NOUN}|{_USER_WORD})(?![\w])))"
                       r"([@$]?)(?:live:)?(\w(?:[\w.]{0,28}\w)(?:#\d{4})?)(?![\w'’])", re.I)
_LABELLED_STRICT = re.compile(r"\b(?:line|signal|threads|user|userid|login|nick|nickname|alias)(?:\s+(?:id|name))?(?:\s*[:=]\s*|\s+is\s+)(@?)(\w(?:[\w.]{0,28}\w))(?![\w'’])", re.I)           # words that are also everyday words: only a name that looks like a handle
_LABELLED_USER = re.compile(rf"\b({_USER_WORD})(?:\s+(?:id|name))?(?:\s*[:=]\s*|{_IS_SEP})(@?)(\w(?:[\w.]{{0,28}}\w))(?![\w'’])", re.I)                    # "mi usuario es lola_p_94", "mon pseudo est ...", "il mio nome utente è ...", "mein Benutzername ist ...": a word for a user name, and only a name that looks like a handle
_TRAIL_PREP = "on|at|in|en|auf|bei|sur|su|sul|no|na|em|op"
_TRAIL_LABEL = re.compile(rf"(?<![\w@'’.])([^\W\d_][\w.]{{2,28}}\w)(\s+(?:{_TRAIL_PREP})\s+(?:{_PLAT})\b)", re.I)                                           # "I'm anna_k on instagram", "maria_l_88 en insta"
_REDDIT = re.compile(r"(?<![\w/.@-])/?u/(?!(?:me|my|you|your|ur|them|him|her|us|we|they|it|all|any|both|and|or|the|of|a)\b)[A-Za-z0-9_-]{3,20}(?![\w/-])", re.I)       # u/name (a user of Reddit)
_TIME_OR_NUMBER = re.compile(r"\d+(?:[:.]\d{2})?(?:am|pm|h|hrs)?", re.I)
_PLAIN = _NOT_HANDLE | frozenset("""fun funny boring useless slow fast broken blocked banned deleted dead private public open closed free paid main only official personal business gaming social chat video photos pics messages dms
account profile page app server group channel bot link handle name id username user tag stories reels posts feed live lol haha nothing everything something anything
sucks rocks lame meh trash awful terrible horrible love hate best worst weird creepy toxic addictive overrated underrated useless dying dead banned blocked down""".split())


_ENDS_THOUGHT = re.compile(r"\s*(?:$|[.,;!?)\n]|(?:and|or)\b)")                                                  # the word is the last of its clause: "Snapchat - johnsmith", "Snapchat - johnsmith, Insta - john.smith"


def _handle_like(tok: str) -> bool:
    return bool(re.search(r"[_.\d#]", tok))


def _strict_handle(tok: str) -> bool:
    return len(tok) >= 4 and bool(re.search(r"[^\W\d_]", tok)) and _handle_like(tok) and not _TIME_OR_NUMBER.fullmatch(tok)


def _at_handle(m: re.Match) -> str:
    tok = m.group(1)
    if tok.lower() in _GROUP_WORDS or _TIME_OR_NUMBER.fullmatch(tok) or re.fullmatch(r"-?\d+(?:\.\d+)?", tok): return m.group(0)       # @everyone, @5pm, @12, @52.2297 (half of a map position)
    return "[handle]"


_QUANTITY = re.compile(r"\d+(?:[:.,]\d+)?(?:am|pm|h|hr|hrs|min|mins|sec|secs|s|k|m|x|st|nd|rd|th|km|kg|mb|gb|tb|hz|ms)?", re.I)                    # 15, 3.5, 15min, 2hrs, 10k, 1st: a number, not a name


def _named(tok: str) -> bool:
    """A name needs a letter, and a time or a quantity ("15 minutes", "10k") is no name."""
    return any(c.isalpha() for c in tok) and not _QUANTITY.fullmatch(tok)


_STRONG_LABEL = re.compile(r"\b(?:handle|username|nick|nickname)\b", re.I)                     # "insta handle sunnydays", "my insta username is sunnydays": the word for a user name makes a plain word a name
_PLAIN2 = frozenset("taken gone wrong right correct different same changed hidden locked disabled suspended verified fake real empty missing unavailable stupid dumb silly cringe wild crazy secret temporary".split())


def _labelled(m: re.Match) -> str:
    sep, at, tok = m.group(2), m.group(3), m.group(4)
    handle_like = _handle_like(tok) or bool(at)
    low = tok.lower(); s = sep.strip()
    if s.startswith(":"): ok = low not in _NOT_HANDLE                                                # "Telegram: yes", "fb = font(30)": after a colon any word is a handle, after "is" or "=" only a handle-like word
    elif not s: ok = _strict_handle(tok)                                                            # "ig anna_k": a bare space, so only a name that looks like a handle
    elif re.fullmatch(r"(?:-|–|—|→|➜|=>|->)", s):                                                   # "Snapchat - name", "Instagram -> anna_k": a plain word counts when it ends the thought
        ok = (handle_like and low not in _NOT_HANDLE) or (low not in _PLAIN and _ENDS_THOUGHT.match(m.string, m.end()) is not None)
    else: ok = handle_like and low not in _NOT_HANDLE and (bool(at) or _named(tok))                  # "is", "es", "c'est", "=": a name that looks like a handle and has a letter ("my snap is 15 minutes late" has no handle)
    if not ok and low not in _NOT_HANDLE and low not in _PLAIN and low not in _PLAIN2 and len(tok) >= 3 and _named(tok) and _STRONG_LABEL.search(m.group(0)[len(m.group(1)):m.start(2) - m.start()]): ok = True       # a plain word after "insta handle" or "insta username is"
    if not ok: return m.group(0)
    return m.group(0)[:m.start(3) - m.start()] + "[handle]"


def _labelled_strict(m: re.Match) -> str:
    return m.group(0)[:m.start(1) - m.start()] + "[handle]" if _strict_handle(m.group(2)) or m.group(1) else m.group(0)


def _labelled_user(m: re.Match) -> str:
    return m.group(0)[:m.start(2) - m.start()] + "[handle]" if _strict_handle(m.group(3)) or m.group(2) else m.group(0)


def _trail_label(m: re.Match) -> str:
    return "[handle]" + m.group(2) if _strict_handle(m.group(1)) else m.group(0)


_TAG1234 = re.compile(r"(?<![\w@#])([A-Za-z][\w.]{1,31})#\d{4}(?![\w#])")                                              # mikey#4821, Sarah#2291: a name and four digits after a # is the tag of a game or chat service
_TICKET_WORDS = frozenset("issue issues bug bugs ticket tickets room rooms apt apartment flat unit order orders pr case cases task tasks invoice item items step steps level part chapter episode season flight gate bay seat seats lot suite slot plan version v track page row table report".split())       # Issue#4821, Room#1234: a thing with a number, not the tag of a person
_FOLLOW = re.compile(rf"\b(follow|add|find|dm|message|msg|text|contact|reach|ping|search|check)\s+(me\s+|us\s+)?([a-z][a-z0-9]{{3,29}})(\s+(?:on|at|in|via)\s+(?:{_PLAT})\b)", re.I)       # "follow me sunnydays on insta"


_FOLLOW_ASK = frozenset("find search check".split())                                           # "find recipes on tiktok": these ask for a thing, not a person; only "find me sunnydays" or a name with a digit is a handle


def _tag1234(m: re.Match) -> str:
    return m.group(0) if m.group(1).lower() in _TICKET_WORDS else "[handle]"


def _follow(m: re.Match) -> str:
    tok = m.group(3).lower()
    if m.group(1).lower() in _FOLLOW_ASK and not m.group(2) and not any(c.isdigit() for c in tok): return m.group(0)
    if tok in _NOT_HANDLE or tok in _PLAIN or tok in _PLAIN2 or tok.endswith("ly") or tok in ("everywhere", "anywhere", "somewhere", "everyone", "everybody", "anybody", "somebody", "friends", "people", "others", "again"): return m.group(0)
    return m.group(0)[:m.start(3) - m.start()] + "[handle]" + m.group(4)


_NAME_BEFORE = re.compile(rf"(?<![\w@'’.])([^\W\d_][\w.]{{2,28}}\w)(\s+(?:{_IS_WORDS})(?![\w'’])\s+(?:(?:my|your|his|her|their|our|mi|tu|su|mój|twój|mein|dein|mon|ton|son|il mio|la mia|mijn|jouw|meu|minha|moje)\s+)?(?:{_PLAT})(?![\w]))", re.I)       # "sarah_k91 is my insta", "maria_l_88 es mi insta"


def _name_before(m: re.Match) -> str:
    return "[handle]" + m.group(2) if _strict_handle(m.group(1)) else m.group(0)


# ---- numbers -----------------------------------------------------------------------------------------------------------------------------------------------------------------
_SEPS = " ()\u00a0\u2007\u2009\u202f.\\-\u2010-\u2015\u2212"          # space, no-break spaces, ( ) . - and the dashes and the minus sign (not the slash: "8797/8798" is two numbers)
PHONE = re.compile(rf"(?:(?<![\w.:/-])|(?<=[A-Za-z]:)|(?<=[A-Za-z]\.))\+?\(?\d[\d{_SEPS}]{{5,}}\d(?![\w-]|:\d)")      # this is the shape of a number; `_phones` applies it in one pass over each run of digits and separators (a regex that fails at one start would try the next start inside the same run, which is slow on a long run). A number may follow a label with a colon or a dot ("Phone:5551234568", "tel.600100200") but not a time ("12:30 5551234")
_RUN = re.compile(rf"(?:(?<![\w.:/-])|(?<=[A-Za-z]:)|(?<=[A-Za-z]\.))\+?\(?\d[\d{_SEPS}]*")      # a run of digits and separators, from a place where a number may start


class _Span:
    """The part of the text that `_phone` decides about (the same four things as a regex match)."""
    __slots__ = ("string", "_s", "_e")

    def __init__(self, string: str, s: int, e: int): self.string, self._s, self._e = string, s, e
    def group(self, n: int = 0) -> str: return self.string[self._s:self._e]
    def start(self) -> int: return self._s
    def end(self) -> int: return self._e


def _phones(t: str) -> str:
    """PHONE applied to the text in one pass: of each run the longest stretch from its first digit to a last digit that is not followed by a letter, digit, "-" or ":digit" (so a long run is read once, not once per start)."""
    out: list[str] = []; pos = 0; n = len(t)
    for m in _RUN.finditer(t):
        s0, e0 = m.span(); first = s0
        while not t[first].isdecimal(): first += 1                                                  # past "+" and "("
        q = e0 - 1; end = -1
        while q >= first + 6:
            if t[q].isdecimal():
                nxt = t[q + 1] if q + 1 < n else ""
                if not (nxt == "-" or nxt == "_" or nxt.isalnum()) and not (nxt == ":" and q + 2 < n and t[q + 2].isdecimal()): end = q + 1; break
            q -= 1
        if end < 0: continue
        out.append(t[pos:s0]); out.append(_phone(_Span(t, s0, end))); pos = end
    out.append(t[pos:])
    return "".join(out)


_DSEP = r"[-./ \u00a0\u2009\u202f\u2010-\u2015\u2212]"
PHONE_SLASH = re.compile(r"(?<![\w.:/-])(?:\+\d{1,3}(?:/\d{1,10}){2,4}"                                          # +49/171/1234567
                         r"|0\d{1,5}(?:\s?/\s?\d{2,10}(?:[ \u00a0\-.]\d{2,4}){0,3}){1,3}"                          # 0171/1234567, 089/123 456 78
                         r"|\d{3}/\d{3}[/ \-.]\d{4})(?![\w/-])")                                                     # 555/123/4568
_DATE = re.compile(rf"\d{{4}}{_DSEP}\d{{1,2}}{_DSEP}\d{{1,2}}|\d{{1,2}}{_DSEP}\d{{1,2}}{_DSEP}\d{{2,4}}")
_TIMES = re.compile(r"\d{1,2}[.:h]\d{2}\s?[-\u2013\u2014]\s?\d{1,2}[.:h]\d{2}")                           # 10.30-11.45
_YEARS = re.compile(r"(?:19|20)\d{2}\s?[-\u2013\u2014]\s?(?:19|20)\d{2}")                                              # 2024-2025
_AMOUNT = re.compile(r"\d{1,2}(?:\.\d{3}){2,}|\d{4,}\.\d{1,3}")                                         # 1.000.000 and 1234567.89
_GAP = "[ \u00a0\u202f\u2009]"
_AMOUNT_SP = re.compile(rf"\d(?:{_GAP}\d{{3}}){{2}}|\d{{1,3}}(?:{_GAP}000){{2,}}")                         # 1 000 000 and 100 000 000: one digit and then two groups of three is no phone number, and a number whose last groups are 000 is round
_AMOUNT_CTX = re.compile(rf"\d{{2,3}}(?:{_GAP}\d{{3}}){{2}}")                                              # 12 345 678 and 600 100 200 are an amount only with a price or a count next to them: Latvia and Slovenia write a local mobile number as 21 234 567
_CURRENCY_AFTER = re.compile(r"\s*(?:zł|zl|pln|zloty|zlotych|złotych|eur|euro|euros|usd|dollars?|gbp|pounds?|\$|\u20ac|\u00a3|kč|chf|rub|uah|ron|huf|sek|nok|dkk|czk|"
                             r"views|users|people|followers|subscribers|visitors|visits|downloads|likes|votes|inhabitants|residents|citizens|customers|copies|clicks|shares|members|students|employees|fans|players|"
                             r"km|miles|tons|tonnes|kg|litres|liters|meters|metres|years|days|hours|m/s|km/h|mph|(?:a|per|each|every)\s+(?:year|month|week|day|hour))(?![\w])", re.I)                     # a number of groups of three digits can be a price or a count
_CURRENCY_BEFORE = re.compile(r"(?:[$\u20ac\u00a3]|\b(?:price|prices|cost|costs|paid|pay|pays|worth|earn|earns|earned|makes|made|spent|spend|salary|budget|raised|sold|owe|owes|debt|revenue|profit|income|turnover|valued|valuation|population|inhabitants|total|sum|won|lost)\b\W{0,3}(?:(?:is|was|of|about|around|nearly|almost|over|only|just)\s+){0,2})\s*$", re.I)
_DECIMAL = re.compile(r"\d{1,4}\.\d{5,}")                                                                 # 3.14159265
_ROUND = re.compile(r"[1-9]\d?0{5,}")                                                                       # 1000000, 2500000, 15000000: a round number is no phone number
_SCORES = re.compile(r"\d{1,2}-\d{1,2}(?:[ ,]+\d{1,2}-\d{1,2})+")                                         # 21-19 18-21 21-15: the sets of a match
_ISBN = re.compile(r"97[89]-\d{1,5}-\d{1,7}-\d{1,7}-\d")
_VERSION = re.compile(r"\d{1,3}\.\d{1,2}\.\d{3,6}(?:\.\d{1,6})?")                                          # 10.0.19045 and 10.0.19045.3693 (a 4-part number with a small second part is a version; 1.555.123.4567 is a phone number)
# The word right before a number that names a thing, not a person: "order #1234567", "ticket 4829173", "pedido nº 7654321", "commande n° 5432167", "bestelling 7654321", "ordine n. 7654321", "RMA 55667788",
# "numer zamówienia 3456789", "Sendungsnummer 123456789012". The word may be followed by a number word in any of the languages (no, nr, nº, n°, n., número, numéro, numer, nummer ...), "is" and the like, ":" and "#".
# A word list, never complete. An IMEI is NOT in it: it names a person's phone, so it is masked even with its word.
_REF_ROOTS = ("order orders pedido zamówienie zamówienia zamówieniu zamowienie zamowienia commande bestellung bestelling bestell bestel ordine ticket invoice factura faktura faktury fakturze facture rechnung factuur "
              "fattura fatura tracking seguimiento przesyłka przesyłki przesylka paczka paczki suivi sendung zending spedizione shipment parcel pakket paket booking boeking reserva rezerwacja rezerwacji réservation reservation "
              "buchung prenotazione confirmation case claim ref reference referencia référence referenz referentie referenza receipt recibo transaction sku serial po pnr awb waybill bill policy isbn issn ean upc gtin barcode asin model "
              "rma retour auftrag lieferschein colis encomenda rastreio rastreamento zgłoszenie zgloszenie reklamacja reklamacji zwrot zwrotu "
              "albaran albarán expediente envio envío localizador ricevuta bolla pratica preventivo dossier livraison vorgang bonnummer").split()
_REF_NUMW = r"(?:no\.?|nr\.?|nro\.?|num\.?|núm\.?|number|numer|número|numero|numéro|nummer|n[º°]\.?|n\.[º°]?|id|code|ref)"
_REF_IS = r"(?:is|was|=|es|era|est|ist|war|è|é|jest)"                                                                      # NOT "to": in English "to" follows these words all the time ("send the receipt to 0412345678"), so it is read only after a Polish word (below)
_REF_ROOTS_PL = ("zamówienie zamówienia zamówieniu zamowienie zamowienia faktura faktury fakturze przesyłka przesyłki przesylka paczka paczki rezerwacja rezerwacji zgłoszenie zgloszenie reklamacja reklamacji zwrot zwrotu").split()
_REF_CUE = re.compile(rf"(?<![\w])(?:(?:{_alt(_REF_ROOTS)})(?:s?[-‑]?{_REF_NUMW})?\s*(?:{_REF_NUMW})?\s*(?:{_REF_IS}(?![\w]))?"
                      rf"|(?:{_alt(_REF_ROOTS_PL)})(?:s?[-‑]?{_REF_NUMW})?\s*(?:{_REF_NUMW})?\s*to(?![\w]))"                  # Polish "zamówienie to 3456789", "numer faktury to 12345678": "to" is the Polish "is" after a Polish word only
                      rf"\s*[:#]?\s*#?\s*$", re.I)                                                                         # the word right before a number that names it: "order #1234567", "ticket 4829173"
_IBAN_COUNTRIES = frozenset("AD AE AL AT AZ BA BE BG BH BR BY CH CR CY CZ DE DK DO EE EG ES FI FO FR GB GE GI GL GR GT HR HU IE IL IQ IS IT JO KW KZ LB LC LI LT LU LV MC MD ME MK MR MT MU NL NO PK PL PS PT QA RO RS SA SC SE SI SK SM ST SV TL TN TR UA VA VG XK".split())
IBAN = re.compile(r"(?<![\w])([A-Za-z]{2})[ ]?\d{2}(?:[ -]?[A-Za-z0-9]{3,4}){2,8}(?:[ -]?[A-Za-z0-9]{1,4})?(?![\w])")        # PL61 1090 ..., pl61 1090 ..., PL 61 1090 ...: a country code of the list, two check digits and groups
_ACCOUNT_PL = re.compile(r"(?<![\w.:/+-])\d{2}(?:[ \u00a0\u202f-]\d{4}){6}(?![\w-])")                       # a Polish account number without PL: 61 1090 1014 0000 0712 1981 2874


_CODE_WORDS = frozenset(w for c in "is it at be by do me no".split() for w in (c, c.capitalize()))               # country codes that are everyday words in English (not in capitals)


def _iban(m: re.Match) -> str:
    s = m.group(0); compact = re.sub(r"[ -]", "", s)
    if m.group(1) in _CODE_WORDS and s[2:3] == " ": return s                                    # "is 94 0011 ..." is a word and a number: the number is masked by the phone rule, the word stays
    ok = m.group(1).upper() in _IBAN_COUNTRIES and 15 <= len(compact) <= 34 and sum(c.isdigit() for c in compact) >= 8
    return "[phone]" if ok else s


def _phone_slash(m: re.Match) -> str:
    return "[phone]" if sum(c.isdigit() for c in m.group(0)) >= 9 else m.group(0)             # 05/12/2024 and 1/2/3 are dates and fractions


_COMMA_NUM = re.compile(r"(?<![\w.,:/+-])\+?\d{1,4}(?:[,\u00b7\u2022]\d{2,4}){2,}(?![\w-]|[,.\u00b7\u2022]\d)")                       # 600,100,200 and 555\u00b7123\u00b74567: a comma or a middle dot between the groups of a number
_SORTCODE = re.compile(r"\b(?:sort\s?code|bsb)\b\s*(?:number|no\.?|is|:|=|#){0,2}\s*(\d{2}-\d{2}-\d{2}|\d{3}[- ]?\d{3})(?![\w-])", re.I)       # sort code 60-16-13, BSB 062-000: six digits of a bank branch (too few for the phone rule)


_JSON_NUMLIST = re.compile(r"\"(?:messages|counter_evidence)\"\s*:\s*\[$")                      # the only two lists of message numbers the app writes (chat.py result_context); any other list in brackets is still read as a number


def _comma_num(m: re.Match) -> str:
    s = m.group(0); groups = re.split(r"[,\u00b7\u2022]", s.lstrip("+")); digits = sum(len(g) for g in groups)
    if _JSON_NUMLIST.search(m.string, max(0, m.start() - 24), m.start()) and m.string[m.end():m.end() + 1] == "]": return s       # "messages":[105,108,112]: message numbers in the data block of Ask Felixa, not a phone number
    nums = [int(g) for g in groups]
    if len(nums) >= 4 and len(set(b - a for a, b in zip(nums, nums[1:]))) == 1 and nums[1] != nums[0]: return s       # 5,10,15,20,25,30,35 and 100,200,300,400: a counted list (a phone number has no constant step)
    if digits < 9 or digits > 15: return s                                                      # 10,20,30,40 and 3,500,000: a list or an amount
    if len(groups[0]) == 1 and all(len(g) == 3 for g in groups[1:]): return s                  # 2,500,000,000
    if all(re.fullmatch(r"(?:19|20)\d\d", g) for g in groups): return s                          # 2019,2020,2021: years
    core = "".join(groups)
    if _ROUND.fullmatch(core): return s
    if all(len(g) == 3 for g in groups) and (_CURRENCY_AFTER.match(m.string, m.end()) or _CURRENCY_BEFORE.search(m.string, max(0, m.start() - 40), m.start())): return s       # 123,456,789 views: a count, as with spaces
    return "[phone]"


def _phone(m: re.Match) -> str:
    s = m.group(0); digits = sum(c.isdigit() for c in s)
    if digits < 7: return s
    core = s.strip(" ()+")
    if digits > 19:
        if re.fullmatch(r"\d{20,34}", core): return "[phone]"                                  # 7 to 19 digits: a phone number or a card number (13 to 19); 20 to 34 digits in a row: an account number
        return "[phone]" if digits <= 34 and re.fullmatch(r"\d{2,}(?:[ -]\d{2,})+", core) else s       # the same in groups of 2 digits or more with a space or a dash between them: 0049 1500 05 1234567892
    if s.lstrip().startswith("+"): return "[phone]"                                             # a plus is a country code: +48.600.100.200 is not an amount
    if (_DATE.fullmatch(core) or _TIMES.fullmatch(core) or _AMOUNT.fullmatch(core) or _YEARS.fullmatch(core) or _AMOUNT_SP.fullmatch(core) or _DECIMAL.fullmatch(core)
            or _ROUND.fullmatch(core) or _SCORES.fullmatch(core) or _ISBN.fullmatch(core)):
        return s                                                                                # a date, a time range, an amount, a year range
    if _VERSION.fullmatch(core) and (core.count(".") == 2 or int(core.split(".")[2]) > 255): return s       # a version (a 4-part number whose third part is 255 or less is an IP address)
    if _AMOUNT_CTX.fullmatch(core) and (_CURRENCY_AFTER.match(m.string, m.end()) or _CURRENCY_BEFORE.search(m.string, max(0, m.start() - 40), m.start())): return s       # 600 100 200 zl, paid 12 345 678
    if digits <= 15 and core.isdigit() and _REF_CUE.search(m.string, max(0, m.start() - 40), m.start()): return s       # "order #1234567", "ticket 4829173": the number names a thing
    return "[phone]"


_KEYCAP_RUN = re.compile(r"(?:[0-9]\ufe0f?\u20e3(?:[\s.\-](?=[0-9]\ufe0f?\u20e3))?){7,}")                                    # seven or more emoji keycap digits in a row are a phone number typed with emoji

# Seven or more digit words in a row, one of them twice, in one language: "five five five one two three four" is a phone number said in words ("one two three four five six seven" is counting)
_DIGIT_WORDS = {
    "en": "zero oh one two three four five six seven eight nine", "es": "cero uno dos tres cuatro cinco seis siete ocho nueve", "pl": "zero jeden dwa trzy cztery pięć piec sześć szesc siedem osiem dziewięć dziewiec",
    "de": "null eins zwei drei vier fünf funf sechs sieben acht neun", "fr": "zéro zero un deux trois quatre cinq six sept huit neuf", "it": "zero uno due tre quattro cinque sei sette otto nove",
    "pt": "zero um dois três tres quatro cinco seis sete oito nove"}
_DW_LANGS: dict = {}
for _lang, _ws in _DIGIT_WORDS.items():
    for _w in _ws.split(): _DW_LANGS.setdefault(_w, set()).add(_lang)
_DW = _alt(sorted(_DW_LANGS))
_SAID_NUMBER = re.compile(rf"(?<![\w])(?:{_DW})(?:[\s,.\-]+(?:{_DW})){{6,}}(?![\w])", re.I)


def _said_number(m: re.Match) -> str:
    ws = [w.lower() for w in re.split(r"[\s,.\-]+", m.group(0)) if w]
    langs = set.intersection(*(_DW_LANGS.get(w, set()) for w in ws))
    return "[phone]" if langs and 3 <= len(set(ws)) < len(ws) else m.group(0)


# A passport, ID card or licence number written after its word: "passport number AB1234567", "DNI 12345678Z", "Reisepass C01X00T47", "mi DNI es 12345678Z", "mój paszport to AB1234567", "il mio passaporto è YA1234567",
# "meine Ausweisnummer ist L01X00T47", "mon passeport c'est le 12AB34567". A number that identifies someone is shown to a model as [phone] (the same as a card number).
# The word comes first. Up to six small words may follow it (a number word, "is" in the languages of the list _IS_LIST, an article, any other word) and then the number. After the small words of the lists the number
# needs 5 digits; after any other word only a number that mixes letters and digits is taken (the shape of a passport or ID number), so "passport photos 20240115" and "passport expires 2030-12-31" stay as they are.
# "nie", "dni" and "cf" are everyday words (Polish no and days, "cf." in English): not written in capitals they count only before a number in the exact shape of a Spanish NIE or DNI or an Italian codice fiscale
# ("mi nie x1234567l"). A list of words, never complete.
_ID_WORDS = ["passport", "id", "pass no", "pass no.", "pass. no.", "pass nr", "documento", "carte nationale", "id card", "identity card", "id number", "id no", "id no.", "id nr", "id nr.", "national id", "national insurance", "ni number", "ni no", "ni nr", "nino", "driving licence", "driving license", "driver's licence",
             "driver's license", "driver’s licence", "driver’s license", "drivers licence", "drivers license", "licence number", "license number", "licence", "license", "imei", "meid", "imsi", "iccid",
             "pasaporte", "dni", "nie", "nif", "cif", "d.n.i.", "n.i.e.", "n.i.f.", "c.i.f.", "curp", "cédula", "cedula", "identidad", "carnet de conducir", "carné de conducir", "carnet de identidad", "permiso de conducir", "licencia de conducir",
             "passaporte", "identidade", "cidadão", "cidadao", "carta de condução", "carta de conducao",
             "passaporto", "identità", "identita", "codice fiscale", "c.f.", "cf", "patente",
             "passeport", "identité", "identite", "cni", "permis de conduire", "permis",
             "reisepass", "reisepasses", "personalausweis", "personalausweises", "ausweis", "ausweises", "passnummer", "passnr", "perso", "führerschein", "führerscheins", "fuehrerschein", "fuehrerscheins", "steuernummer", "steuer-id", "steueridentifikationsnummer", "sozialversicherungsnummer", "rentenversicherungsnummer",
             "paspoort", "identiteitskaart", "identiteitsbewijs", "id-kaart", "rijbewijs",
             "paszport", "paszportu", "paszportem", "paszporcie", "paszporty", "dowód osobisty", "dowod osobisty", "dowodu osobistego", "dowodem osobistym", "dowód", "dowod", "dowodu", "dowodem", "dowodzie", "prawo jazdy", "prawa jazdy"]
_ID_LABEL = re.compile(rf"(?<![\w])(?:{_alt(_ID_WORDS)})(?:[-‑]?(?:nummer|nr)\.?)?(?![\w])", re.I)          # Ausweisnummer, Reisepass-Nr., paspoortnr
_ID_KNOWN = frozenset(_IS_LIST) | frozenset(_ADV_LIST) | frozenset("""number no nr nro num numer numero número numéro núm nummer nº n° º ° n code
el la lo los las le les il o a um uma un una the an der die das ein eine einen het een""".split())                       # the small words after which a number of 5 digits is taken
_ID_GAP1 = re.compile(r"[\s,:;=#(\[–—-]*")                                            # right after the word: spaces (also a new line), a comma, a colon, "=", "#", a bracket or a dash
_ID_GAP = re.compile(r"[ \t\xa0,:;=#(\[–—-]*")                                         # between the small words: the same, but no new line and no full stop
_ID_SMALL = re.compile(r"(?:[^\W\d_]+(?:['’][^\W\d_]+)?|n[º°]|[º°])\.?")
_ID_TOKEN = re.compile(r"(?:\d{7,9}[ ][A-Za-z]|[A-Za-z]{2,3}[ ]\d{6,9}|[A-Za-z]{2}(?:[ ]?\d{2}){3}[ ]?[A-Za-z]|[A-Za-z]{2,5}\d{2}[ ]\d{6}[ ][A-Za-z0-9]{5}|[A-Za-z]{2,5}[ ]\d{3}[ ]\d{3}[ ]\d[A-Za-z0-9]{3,4}"
                       r"|[A-Za-z]{0,3}-?\d{1,3}(?:\.\d{3}){2}(?:-[\dA-Za-z])?|\d{2,3}/\d{3}/\d{4,5}|[A-Za-z0-9][A-Za-z0-9-]{5,19})(?![\w])")       # 12345678Z, AB1234567, AB 1234567, 12345678 Z, QQ 12 34 56 C, RSSMRA85T10A562S
_ID_DATE = re.compile(r"\d{1,2}-\d{1,2}-\d{2,4}|\d{4}-\d{1,2}-\d{1,2}")
_ID_SHAPE = re.compile(r"[XYZxyz]-?\d{7}-?[A-Za-z]|\d{8}-?[A-Za-z]|[A-Za-z]{6}\d{2}[A-Za-z]\d{2}[A-Za-z]\d{3}[A-Za-z]")                   # the exact shape of a Spanish NIE or DNI, or of an Italian codice fiscale


_ID_WEAK = frozenset("licence license permis id documento perso".split())                                    # words that mean many things: the number after them is taken only when it looks like an ID number
_ID_GROUPS = re.compile(r"[A-Za-z]{0,3}-?\d{1,3}(?:\.\d{3}){2}(?:-[\dA-Za-z])?|\d{2,3}/\d{3}/\d{4,5}")          # 12.345.678-Z (Spain, Argentina, Chile), 12/345/67890 (a German tax number)


def _id_ok(tok: str, loose: bool, plain: bool) -> bool:
    d = sum(c.isdigit() for c in tok)
    if _ID_DATE.fullmatch(tok): return False
    shaped = bool(_ID_GROUPS.fullmatch(tok)) and d >= 7 or (8 <= len(tok) <= 14 and d >= 2 and tok.isupper())        # the shape of an ID: groups of digits, or capital letters and digits (LZ6CPZ2Z4, C01X00T47)
    if d < 5 and not (shaped and not plain): return False
    if plain: return loose and bool(_ID_SHAPE.fullmatch(tok))
    return loose or shaped or (len(tok) >= 7 and any(c.isalpha() for c in tok))


def _id_after(t: str, m: re.Match) -> tuple[int, int] | None:
    """Where the number after the ID word `m` starts and ends, or None."""
    label = m.group(0); plain = label.lower() in ("nie", "dni", "cf") and not label.isupper()
    i = _ID_GAP1.match(t, m.end()).end(); loose = label.lower() not in _ID_WEAK
    for _ in range(7):
        tm = _ID_TOKEN.match(t, i)
        if tm and _id_ok(tm.group(0), loose, plain): return tm.start(), tm.end()
        wm = _ID_SMALL.match(t, i)                                                      # a word in the way (or a number that is none): up to six of them
        if wm is None: return None
        loose = loose and wm.group(0).lower().rstrip(".") in _ID_KNOWN
        i = _ID_GAP.match(t, wm.end()).end()
    return None


_MY = _alt("my your his her their our mi tu su mój twój jego jej mein dein sein ihr mon ton son ma ta sa il mio la mia mijn jouw zijn haar meu teu seu minha tua sua dein deine meine meinen meinem meiner moje twoje".split())
_ID_BEFORE = re.compile(rf"(?<![\w])([A-Za-z0-9][A-Za-z0-9-]{{5,19}})(\s+(?:{_IS_WORDS})(?![\w'’])\s+(?:(?:{_MY})(?![\w])\s+)?(?:{_alt(_ID_WORDS)})(?![\w]))", re.I)                      # "AB1234567 is my passport", "12345678Z es mi DNI"


def _id_before(m: re.Match) -> str:
    tok = m.group(1)
    ok = sum(c.isdigit() for c in tok) >= 5 and any(c.isalpha() for c in tok) and len(tok) >= 7 and not _ID_DATE.fullmatch(tok)               # a number that mixes letters and digits: the shape of an ID
    return "[phone]" + m.group(2) if ok else m.group(0)


def _id_numbers(t: str) -> str:
    t = _ID_BEFORE.sub(_id_before, t)
    out: list[str] = []; pos = 0
    for m in _ID_LABEL.finditer(t):
        if m.start() < pos: continue
        got = _id_after(t, m)
        if got is None: continue
        out.append(t[pos:got[0]]); out.append("[phone]"); pos = got[1]
    if not out: return t
    out.append(t[pos:])
    return "".join(out)


# ---- addresses ---------------------------------------------------------------------------------------------------------------------------------------------------------------
# Two sets of rules. The first (ADDRESS) reads names written with a capital letter and may guess more loosely (a street word and a name, a number only sometimes). The second (the _LC_ rules) reads ANY case, because chat text on a phone
# is often lower case, but only when a street word AND a house number both stand there, and it leaves out words that are not part of a street name ("the", "minutes", "times").
_CAP = r"(?-i:[A-ZÀ-ÖØ-Þ][\w'’.-]{0,40})"                                       # a word written with a capital: part of a street or place name (at most 41 characters: a longer run of letters, dots and dashes is read once, not once per capital)
_CAPN = r"(?-i:[A-ZÀ-ÖØ-Þ][\w'’-]{0,40})"
_LINK = r"(?:de la|de l'|de los|de las|del|della|dello|dei|de|di|da|do|dos|das|des|du|d'|la|le|les|el|los|las|von|van|der|den|zur|zum)"
_NAME = rf"{_CAP}(?:\s+(?:{_LINK}\s+)?{_CAP}){{0,3}}"                      # 1 to 4 capitalised words, with small joining words allowed
_HOUSE = r"(?:n[ºo°.]?\s*|nr\.?\s*|no\.?\s*|#)?\d{1,4}[A-Za-z]?(?:\s?/\s?\d{1,4}[A-Za-z]?)?"
_UNIT = r"(?:\s*(?:,\s*)?(?:m|lok|mieszk|apt|flat|piso|puerta|esc|bloc|app|wohnung|apto|dpto|depto|portal|int|interno|scala)\.?\s*\d{1,4}[A-Za-z]?)?"
_FLOOR = (r"(?:,\s*\d{1,2}\s?[º°ª]?\s?[A-Za-z]?(?![\w-]))?"                                                                                       # ", 3B"
          r"(?:(?:,\s*|\s+)(?:\d{1,2}\s?[º°ª]|izq|izda|dcha|der|esq|dto|dir|bajo|ático|atico|centro)\.?(?:\s?-?\s?(?:\d{1,2}\s?[º°ª]|[A-Za-z](?![\w-])))?){0,3}")      # Spanish floors and doors: "43 2º 1ª", "5, 3º B", "7 bajo izq"
_ZIPCITY = rf"(?:,?\s*(?:\d{{4}}\s?(?-i:[A-Z]{{2}})|\d{{4,5}}(?:-\d{{3,4}})?|\d{{2}}-\d{{3}})\s+(?-i:[A-ZÀ-ÖØ-Þ][\w'’]{{1,30}}(?:[ -][A-ZÀ-ÖØ-Þ][\w'’]{{1,30}})?))?"          # ", 28013 Madrid", ", 00-590 Warszawa", ", 01304-001 São Paulo" after a street
_NOT_APP = r"(?!(?:Email|E-mail|Zoom|Teams|Skype|Slack|WhatsApp|Facebook|Instagram|Telegram|Phone|Text|SMS|Mail|Messenger|Signal|Discord|Google|Gmail|Video|Voice|Call|Chat|Meet|Webex|Link|Post|Fax|DM|The|My|Your|Our|Their|His|Her|Its|This|That|These|Those|A|An)\b)"       # "Via WhatsApp 5 times"
_ST_SURE = r"street|st|avenue|ave|road|rd|boulevard|blvd|lane|ln|highway|hwy|parkway|pkwy|strasse|straße|straat|gasse|weg|laan|platz|allee|ulica|ul|calle|avenida|rue"     # may follow a number directly ("10 Downing Street")
_ST_ALSO = r"drive|dr|court|ct|way|place|pl|square|sq|terrace|crescent|cres|trail|circle|close|row|heights|plaza|ridge|hollow|vale|quay|wharf|esplanade|promenade|turnpike|byway|pike|causeway|mews|gardens|grove|parade|alley|broadway"          # ordinary words too: only after a capitalised name ("5 Elm Close", not "2 close games"). The second line is street words that are hardly anything else ("17 Cedar Heights", "1 Infinite Loop")
_ST_BARE = r"Street|St|Avenue|Ave|Road|Rd|Boulevard|Blvd|Lane|Ln|Highway|Hwy|Parkway|Pkwy|Broadway|Esplanade|Promenade|Turnpike"                  # a number and a street word with no name ("42 Street", "1500 Broadway"): only with a capital letter and not before another word ("5 road signs")
_CITY = r"(?-i:[A-Z][a-z'’-]+(?: [A-Z][a-z'’-]+)?)"
_UKPOST = r"(?-i:[A-Z]{1,2}\d[A-Z\d]?\s?\d(?!GB|TB|HZ)[ABD-HJLNP-UW-Z]{2}\b)"                                   # SW1A 1AA (the letters a UK postcode never uses, and "8GB", are left out)
_DAYS_DE = r"(?!(?:Montag|Dienstag|Mittwoch|Donnerstag|Freitag|Samstag|Sonntag|Wochenende|Abend|Morgen|Anfang|Ende|Mittag|Nachmittag|Vormittag|Januar|Februar|März|April|Mai|Juni|Juli|August|September|Oktober|November|Dezember|Moment|Jahr|Monat|Tag|Mal|Fall|Grunde|Gegenteil|Beispiel|Zeit|Glück|Schluss|Thema|Sache|Not|Teil|Zweck)\b)"
_NOT_IN_NUMBER = r"(?<!\d{3}[ \u00a0.-]\d{3}[ \u00a0.-])(?<!\d{2}[ \u00a0.-]\d{2}[ \u00a0.-])"            # a house number does not begin inside groups of digits that look like a phone number ("600 100 777 ul. Kwiatowa 7")
_STATES = "AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY PR GU VI AS MP".split()
_STATE_RE = _alt(_STATES)
_ZIP5 = r"\d{5}(?:-\d{4})?"
_DIRECTION = r"(?:\s+(?-i:NE|NW|SE|SW|N|S|E|W)\b\.?)?"                                                       # "Pennsylvania Avenue NW"
_EN_UNIT = r"(?:,?\s+(?:suite|ste|unit|apt|apartment|flat|floor|fl|#)\.?\s*\w+)?"
_USTAIL = rf"(?:,?\s+(?:(?-i:{_STATE_RE})\s+{_ZIP5}|(?-i:NSW|VIC|QLD|WA|SA|TAS|ACT|NT)\s+\d{{4}})\b)?"                       # ", DC 20500" or ", VIC 3066" after a street

ADDRESS = re.compile(
    # 1. the street word first, the number after: Calle Mayor 5, Rue de Rivoli 12, Via Roma 3, ul. Marszalkowska 10/12 m. 5, Av. de la Constitucion 12
    rf"(?-i:\b(?:Calle|Cl\.|C/|Avenida|Avda\.?|Av\.|Paseo|Plaza|Pza\.|Carrer|Camino|Carretera|Rua|Travessa|Via|Viale|Piazza|Corso|Largo|Vicolo|Alameda|Rue|Chemin|Impasse|Quai|Ulica))\s+{_NOT_APP}"
    rf"(?:{_LINK}\s+)?{_NAME}\s*(?:,\s*)?{_HOUSE}{_UNIT}{_FLOOR}{_ZIPCITY}"
    rf"|\b(?:ul|al|pl|os)\.\s+(?:{_LINK}\s+)?{_NAME}\s*(?:,\s*)?{_HOUSE}{_UNIT}{_FLOOR}{_ZIPCITY}"
    # 2. the number first, then a street word of another language: 12 rue de Rivoli, 5 Calle Mayor, 3 boulevard Haussmann
    rf"|\b{_NOT_IN_NUMBER}\d{{1,4}}[A-Za-z]?(?:\s?(?:bis|ter))?,?\s+(?:rue|avenue|boulevard|bd|chemin|impasse|all[ée]e|quai|calle|avenida|paseo|plaza|via|viale|piazza|rua|(?-i:cours|route|passage|place|square|villa))\s+{_NOT_APP}(?:{_LINK}\s*)?{_NAME}{_FLOOR}{_ZIPCITY}"
    # 3. German: a street name with a preposition (Unter den Linden 5, Am Markt 3), or a name and a street word (Breite Strasse 5, Main St 42). A compound (Kirchstrasse 5) is read by _COMPOUND.
    rf"|(?-i:\b(?:Unter den|Unter der|An der|An den|Auf dem|Auf der|Zum|Zur|Hinter dem|Vor dem|Bei der|Am|In der)\s+{_DAYS_DE}[A-ZÄÖÜ][\wäöüß'’-]{{2,}}(?:\s+[A-ZÄÖÜ][\wäöüß'’-]{{2,}})?\s+\d{{1,3}}[a-z]?\b){_ZIPCITY}"
    rf"|(?-i:\b{_CAPN}(?:\s+{_CAPN}){{0,2}}\s+(?:Straße|Strasse|Str\.|Weg|Platz|Allee|Gasse|Damm|Ufer|Chaussee|St\.?)\s+\d{{1,4}}[A-Za-z]?\b){_ZIPCITY}"
    # 4. the number first, an English street word last: 221B Baker Street, 10 Downing Street, Flat 4, 22 Elm Road, 1600 Pennsylvania Avenue NW, Washington, DC 20500
    rf"|\b{_NOT_IN_NUMBER}(?:\d{{1,5}}[A-Za-z]?\s?[-\u2013/]\s?)?\d{{1,5}}[A-Za-z]?\s+(?:(?-i:[A-Z][\w'.-]{{0,40}})\s+){{1,3}}(?:{_ST_SURE}|{_ST_ALSO})\b\.?{_DIRECTION}{_EN_UNIT}(?:,\s*{_CITY}){{0,2}}(?:\s+{_UKPOST})?{_USTAIL}"
    rf"|\b{_NOT_IN_NUMBER}(?:\d{{1,5}}[A-Za-z]?\s?[-\u2013/]\s?)?\d{{1,5}}[A-Za-z]?\s+(?-i:{_ST_BARE})\b\.?(?![ \t]+[a-zà-ÿ]){_DIRECTION}{_EN_UNIT}(?:,\s*{_CITY}){{0,2}}(?:\s+{_UKPOST})?{_USTAIL}"
    r"|\bP\.?O\.? ?Box\s+\d+\b"
    # 5. postcodes: Canada, UK, the US zip before a state, the Polish form
    r"|\b[A-Z]\d[A-Z] ?\d[A-Z]\d\b"
    rf"|\b{_UKPOST}"
    rf"|\b\d{{5}}(?:-\d{{4}})?(?=,?\s+(?-i:{_STATE_RE})\b)"
    r"|\b\d{2}-\d{3}\s+(?-i:[A-ZÀ-ÖØ-Þ][\w'’-]+)", re.I)

# The endings of compound street names (see _COMPOUND).
_SUFFIX_STIEG = r"|(?<!an)(?<!ab)(?<!auf)(?<!um)(?<!ein)(?<!aus)(?<!ver)(?<!vor)(?<!zu)stieg"                  # Wiesenstieg 5 is a street; Preisanstieg 12 is a rise
_SUFFIX_COMP = _alt("strasse straße str straat gasse laan platz allee weg gracht kade plein steeg ufer damm gatan gata gaten gade vej veien vägen dijk singel dreef pfad boulevard boulevarden".split()) + _SUFFIX_STIEG

# Words that are not part of a street name (so "5 minutes down the street" and "via email 3 times" are left alone), by language. The joining words of names (de, del, della, von ...) are NOT here.
_FUNC = """a an the and or but nor so yet if then than that this these those there here where when while who whom whose which what why how
of to in on at by for from with without within into onto upon over under up down out off near next past per as my your his her its our their me you him them us we they i it is are was were be been am
do does did have has had will would can could should may might must shall not no yes ok okay all any some every each both either neither more most less least much many few little very too just only also even still
already again always never ever now today tonight tomorrow yesterday about around across along behind beside between beyond inside outside above below during before after until since through toward towards against via plus minus
que qué con sin para por una uno unos unas mi tu su es son soy esta está estoy hay si sí pero como mas más muy ya tambien también solo sólo ahora hoy aqui aquí alli allí entre hasta desde sobre bajo ante tras segun según nos se te lo
per non sono ma anche ora oggi qui li tra fra dopo prima sul sulla nel nella dal dalla poi
pour avec sans dans sur sous chez vers mais ou donc car ni je il elle nous vous ils elles mon ton son ma ta sa mes tes ses est suis ai as avons avez ont tres très plus moins aussi encore toujours jamais et à
nie tak ale lub oraz jest są sa jestem mam masz ma bardzo juz już jeszcze tylko teraz dzis dziś jutro wczoraj tu tam dla od po za przy pod nad z ze we w u
und oder aber nicht ich du er sie wir ihr ist sind bin habe hat sehr auch noch nur jetzt heute morgen gestern hier dort mit ohne für fur von aus bei nach vor zu auf im am um
e é em na nos nas um uma uns umas com sem mas eu voce você ele ela eles elas meu teu seu sou tenho tem muito ja já agora hoje amanha amanhã ontem ali o y""".split()
_JOIN = "de del della dello delle degli dei di da do dos das des du la le les el los las von van der den zur zum".split()
_UNITW = """times time x days day hours hour hrs hr h minutes minute mins min seconds second secs sec weeks week months month years year yrs yr
miles mile mi km kms kilometers kilometres kilometer kilometre meters metres meter metre cm mm ft feet foot inches inch kg kgs g lbs lb oz pounds pound
dollars dollar bucks euros euro eur usd gbp pln zl zł zloty zlotych złotych pesos peso cents cent percent pct people persons person guys men women kids children items item pieces piece pcs units unit things thing more extra others other
am pm gb mb kb tb mbps kbps hz mhz ghz rpm kcal cal bpm points point pts stars star likes views followers messages message texts calls emails steps floors storeys stories rooms room bedrooms bedroom beds bed baths bath seats seat cars car houses house
homes apartments flats blocks block streets doors windows lanes of out children niños hijos habitaciones crianças quartos enfants chambres étages kinder zimmer bambini camere dzieci ludzi ludzie sztuk szt pokoi pokoje pięter piętra
veces vez dias días dia día horas hora minutos minuto segundos semanas semana meses mes años año personas persona dólares dolares kilómetros kilometros metros grados puntos
vezes reais mês anos pessoas volte volta giorni giorno ore ora minuti settimane mesi anni anno persone metri gradi punti
fois jours jour heures heure semaines mois ans an personnes mètres degrés
razy raz dni dzień dzien godzin godziny godzinę minut minuty tygodni tygodnie miesięcy miesiące lat lata rok osób osoby metrów stopni punktów procent
mal tage tagen tag stunden stunde minuten wochen woche monate monaten jahre jahren jahr personen meter grad punkte prozent uhr keer maal dagen uur weken maanden jaar jaren graden""".split()
_MONTHS = """enero febrero marzo abril mayo junio julio agosto septiembre setiembre octubre noviembre diciembre janeiro fevereiro março marco maio junho julho setembro outubro dezembro
gennaio febbraio aprile maggio giugno luglio settembre ottobre dicembre stycznia lutego marca kwietnia maja czerwca lipca sierpnia września wrzesnia października pazdziernika listopada grudnia
janvier février fevrier mars avril mai juin juillet août aout décembre""".split()
_FUNC_RE, _JOIN_RE, _UNIT_RE = _alt(_FUNC + _JOIN), _alt(_JOIN), _alt(_UNITW)
_LINK_WORDS_NOT = frozenset(_FUNC + _JOIN + "good bad big new old nice great last next first second third one".split())              # "the dot com bubble" is no link
_NW_END = r"(?![\w'’-])"
_NAMEWORD = rf"(?!(?:{_FUNC_RE}){_NW_END})[^\W\d_](?:[\w'’-]*\w)?\.?"                                           # a word of a street name in any case (letters of any alphabet, ' and - inside, a dot after an abbreviation)
_DATENAME = rf"\d{{1,2}}\s+(?:de\s+)?(?:{_alt(_MONTHS)})(?![\w])"                                                # "25 de mayo", "3 maja", "4 novembre"
_NAME_LC = rf"(?:(?:{_JOIN_RE})\s+){{0,2}}(?:{_DATENAME}|{_NAMEWORD})(?:\s+(?:(?:{_JOIN_RE})\s+){{0,2}}{_NAMEWORD}){{0,3}}"          # 1 to 4 words, with joining words between them (a joining word is never a name word, so there is one way to read a name)
_HOUSE_LC = r"(?:(?:n\.?[ºo°]?\.?|nr\.?|no\.?|num\.?|núm\.?|civ\.?)\s*|#)?\d{1,4}[a-z]?(?:\s?/\s?\d{1,4}[a-z]?)?(?:\s?bis(?![\w]))?(?![\w])"
_NOUNIT = rf"(?!\s*(?:{_UNIT_RE})(?![\w'’])|\s*%)"                                                                # the house number is not a quantity ("calle mayor 5 veces", "via roma 3 times")
_ZIP = r"(?:\d{4}\s?(?-i:[A-Z]{2})|\d{4,5}(?:-\d{3,4})?|\d{2}-\d{3})"
_CITYWORD = rf"(?!(?:{_FUNC_RE}){_NW_END})[^\W\d_][\w'’]{{2,30}}"                                          # a city word: no "-" inside (the dash joins two words), so there is one way to read "Stratford-upon-Avon"
_ZIPCITY_LC = rf"(?:,?\s*{_ZIP}\s+{_CITYWORD}(?:[ -]{_CITYWORD})?)?"                                              # ", 28013 madrid", ", 00-950 warszawa": a zip and a city in any case
_UKPOST_ANY = r"[a-z]{1,2}\d[a-z\d]?\s?\d(?!gb|tb|hz)[abd-hjlnp-uw-z]{2}\b"
_EN_TAIL = (r"(?:\s+(?:NE|NW|SE|SW|N|S|E|W)(?![\w'’])\.?)?"
            r"(?:,?\s+(?:suite|ste|unit|apt|apartment|flat|floor|fl|#)\.?\s*\w+)?"
            rf"(?:,?\s*(?:{_CITYWORD}(?:[ -]{_CITYWORD}){{0,2}},?\s*)?(?P<post>\[address\]|{_UKPOST_ANY}|(?:(?:on|qc|bc|ab|mb|sk|ns|nb|nl|pe|nt|nu|yt)\s+)?[a-z]\d[a-z]\s?\d[a-z]\d(?![\w])|(?:nsw|vic|qld|wa|sa|tas|act|nt)\s+\d{{4}}(?![\w-])|(?:{_STATE_RE})\s+{_ZIP5}(?![\w-])))?")                 # ", leeds ls1 4ap", ", springfield, il 62704", ", fitzroy vic 3065", ", toronto, on m5g 1z4"

# Compound street names: Kirchstrasse 5, Kalverstraat 12, hauptstr 12a, Prinsengracht 263, Storgatan 12 (a word, a street ending, a number); they start at the start of a word, so a long word is read once
_COMPOUND = re.compile(rf"(?<![\w'’-])[^\W\d_][\w'’-]{{2,40}}?(?:{_SUFFIX_COMP})\.?\s*(?:,\s*)?\d{{1,4}}[a-z]?(?![\w]){_NOUNIT}{_ZIPCITY_LC}", re.I)
_COMPOUND_SC = re.compile(rf"(?<![\w'’-])[^\W\d_][\w'’-]{{1,40}}?(?:gade|gaden|vej|vejen|gatan|gata|veien|vägen)\.?\s*(?:,\s*)?\d{{1,3}}[a-z]?(?![\w]){_NOUNIT}", re.I)       # Nygade 8, Ryvej 5: a Scandinavian street ending after a name of 2 letters or more (_COMPOUND wants 3)

# More compound endings that are everyday words in English ("bring", "notepad"): only a word that starts with a capital letter and has 3 letters or more in front (Birkenring 5, Rosenhof 12, Kerkpad 7)
_COMPOUND_CAP = re.compile(rf"(?<![\w'’-])(?-i:[A-ZÄÖÜ][a-zäöüß]{{2,30}}(?:ring|hof|pad))\s*(?:,\s*)?\d{{1,3}}[a-z]?(?![\w]){_NOUNIT}{_ZIPCITY_LC}", re.I)
_NOT_RING = re.compile(r"(?:[aeiou]ring|(?:note|key|touch|launch|mouse|scratch|i|game|drawing|ink|sketch|lily|knee|shoulder|heating|brake)pad)$", re.I)                                                    # Engineering, Hearing, Offering, Boring; Notepad, Keypad: a word, not a street (Kennedyring, Stadtring, Kerkpad stay)


def _compound_cap(m: re.Match) -> str:
    word = re.match(r"[^\W\d_]+", m.group(0)).group(0)
    return m.group(0) if _NOT_RING.search(word) else "[address]"


_TR_STREET = re.compile(r"(?-i:\b[A-ZÇĞİÖŞÜ][\wçğıöşü'’]+(?:\s+[A-ZÇĞİÖŞÜ][\wçğıöşü'’]+)?\s+(?:Caddesi|Cadde|Sokak|Sokağı|Bulvarı|Mahallesi))(?:\s*(?:No|no|Numara)\s*[:.]?\s*\d{1,4}[A-Za-z]?|\s+\d{1,4}[A-Za-z]?(?![\w]))")      # Atatürk Caddesi No: 25

# L1. the street word first, a name, a house number: calle mayor 5, via roma 3, ul. dluga 5/12, ulicy Dlugiej 5, rue de la paix 12, carrer de balmes 20
_SW_FIRST = _alt("""calle carrer avenida avda pza plaza paseo camino carretera ctra travesia travesía glorieta pasaje rua travessa alameda largo praça praca estrada via viale piazza piazzale corso vicolo strada rue chemin impasse quai
carrera calzada bulevar ronda avinguda passeig plaça rambla lungomare borgo salita contrada allée allee
ulica ulicy ulicę ulicą ulice ul plac placu placem aleja alei aleję aleją aleje osiedle osiedlu rondo bulwar skwer
callejón callejon urbanización urbanizacion cuesta ruelle sentier hameau lotissement vico traversa lungotevere circonvallazione rodovia beco caminho rynek rynku szosa trakt nabrzeże promenada ulici""".split())
_SW_FIRST_J = _alt("avenue boulevard place square route passage cours".split())                               # English words too: only with "de la", "du", "des" after them ("avenue de la gare 5")
_SW_ABBR = _alt("cl av r al pl os bd".split())                                                                   # these only with a full stop: "av. de la Constitucion 12"
_STREET_FIRST = rf"(?P<sw>(?:{_SW_FIRST})(?![\w])\.?|(?:{_SW_ABBR})\.|c/)\s*"
_AMBIGUOUS_FIRST = frozenset("via plaza corso largo camino paseo alameda".split())                              # also everyday words in English: a year (2019) after them is not a house number
_LC_FIRST = re.compile(rf"(?<![\w@/.-])(?<!\bet\s)(?:{_STREET_FIRST}{_NOT_APP}{_NAME_LC}|(?P<sw2>{_SW_FIRST_J})(?![\w'’])\s+(?:(?:{_JOIN_RE})\s+){{1,2}}{_NAMEWORD}(?:\s+{_NAMEWORD}){{0,3}})\s*(?:,\s*)?(?P<house>{_HOUSE_LC}|s/n(?![\w])){_NOUNIT}{_UNIT}{_FLOOR}{_ZIPCITY_LC}", re.I)

# L2. the number first, a name, an English street word: 42 oak lane, 221b baker street, 305 w 42nd st, 10-12 high street, 22 elm road, leeds ls1 4ap
_SW_SURE = _alt("street st avenue ave road rd boulevard blvd lane ln highway hwy parkway pkwy wynd gdns grn embankment".split())
_SW_ALSO = _alt("drive dr court ct way place pl square sq terrace ter crescent cres close row trail circle cir gardens grove mews alley".split())     # ordinary words too: only after a cue like "at", "to", "live" ("come to 5 elm close")
_ALSO_SET = frozenset("drive dr court ct way place pl square sq terrace ter crescent cres close row trail circle cir gardens grove mews alley".split())
# More English street words (Heights, Loop, Park, Hill, View, Walk ...). They are NOT in the lists above because those also say which words cannot START a street name (Park Lane, Hill Road, Green Lane are streets).
_MORE_SURE = "heights hts quay wharf esplanade promenade turnpike byway xing trl expy fwy".split()                    # hardly anything else: "17 cedar heights" is an address with or without a cue
_MORE_ALSO = ("loop plaza ridge hollow vale causeway parade broadway bend rise crossing arcade park hill hills view green walk path pass run point lake bridge garden center centre station port key mill mount landing "
              "field fields glen cove meadow meadows orchard vista village woods manor estate estates spring springs trace track junction gateway gate approach passage villas mansions buildings cottages lodge chase dene croft brow yard pt bank pike").split()      # ordinary words too: a cue ("at", "to", "live") or a postcode first
_SW_MORE = _alt(_MORE_SURE + _MORE_ALSO)
_ALSO_SET = _ALSO_SET | frozenset(_MORE_ALSO)
_STREET_NOUN = _alt("""food art lights light lamp lamps signs sign bike bikes trip trips cred smart smarts wise fighter fighters fighting sweeper sweepers vendor vendors performer performers performance fair market markets party parties
race races racing level style dance culture name names closure closures sale works work repair repairs car cars safety crossing crossings side scene scenes crime gang gangs fight fights noise parking tree trees corner rage rash rule rules map
maps view views test tests tax taxes shoe shoes wear bump bumps rail kid kids life cat cats dog dogs people folks workers worker trade hustle photography photographer photographers artist artists musician musicians band bands show shows
tyres tires tyre tire cones cone markings marking atlas warrior warriors accident accidents hog bully shop shops store stores""".split())
_ORD = r"\d{1,3}(?:st|nd|rd|th)"
_DIRW = r"(?:north|south|east|west|ne|nw|se|sw|n|s|e|w)\.?"
_ENW1 = rf"(?!(?:{_FUNC_RE}|{_UNIT_RE}|{_SW_SURE}|{_SW_ALSO}){_NW_END})[^\W\d_](?:[\w'’-]*\w)?\.?"                  # the first word of a name is not a function word, a unit or a street word ("3 lane road", "5 minutes down the street")
_ENAME = rf"(?:{_DIRW}\s+)?(?:(?:st|saint)\.?\s+{_NAMEWORD}|{_ORD}|{_ENW1})(?:\s+(?:{_ORD}|{_NAMEWORD})){{0,2}}"
_LC_NUMFIRST = re.compile(rf"(?<![\w/.,-]){_NOT_IN_NUMBER}(?:\d{{1,5}}[a-z]?\s?[-\u2013/]\s?)?\d{{1,5}}[a-z]?\s+{_ENAME}\s+(?P<sw>{_SW_SURE}|{_SW_ALSO}|{_SW_MORE})(?![\w'’])\.?(?!\s+(?:{_STREET_NOUN}){_NW_END}){_EN_TAIL}", re.I)
_ALSO_CUE = re.compile(r"\b(?:at|to|on|in|from|near|by|outside|opposite|beside|behind|towards?|address|live[sd]?|living|stay(?:s|ed|ing)?|home|house|moved?|moving|ship(?:ped)?|send|sent|deliver(?:y|ed)?|meet(?:ing)?|come|coming|go(?:ing)?|is|are|was|it'?s|its|place|flat|apartment|apt|location|office|pick-?up|drop-?off|visit(?:ing)?|arriv(?:e|ing)|parcel|package|lives|residing|resides?|based|located)\s*[:,]?\s*$", re.I)

# L3. a name, a street word, the number after it: main street 42, berliner straße 7, breite strasse 5, oxford street 12b
_SW_NAMENUM = _alt("straße strasse str platz allee gasse damm ufer chaussee street st avenue ave road rd lane ln boulevard blvd utca ulici vägen gatan".split())
_LC_NAMENUM = re.compile(rf"(?<![\w'’-]){_NAMEWORD}(?:\s+{_NAMEWORD}){{0,2}}\s+(?P<sw>{_SW_NAMENUM})(?![\w'’])\.?\s*(?P<house>{_HOUSE_LC}){_NOUNIT}{_UNIT}{_ZIPCITY_LC}", re.I)
_NAMENUM_HINT = re.compile(rf"\s(?:{_SW_NAMENUM})(?![\w'’])\.?\s*\d", re.I)                                 # a street word and a digit: only then is the name rule above worth running (it starts at every word)

# L4. the number first, a street word of another language, a name: 14 rue victor hugo, 3 boulevard saint-michel, 12 rue de la paix, 5 calle mayor, 1 place de la concorde
_SW_FOR = _alt("rue chemin impasse allée allee quai calle avenida carrer rua travessa viale piazza vicolo strada avenue boulevard bd sentier ruelle résidence residence cité hameau lotissement".split())
_SW_FOR_J = _alt("place square route passage cours plaza paseo corso largo via camino".split())                  # these are English words too: only with "de la", "du", "des" after them
_LC_NUMFOR = re.compile(
    rf"(?<![\w/.,-]){_NOT_IN_NUMBER}\d{{1,4}}[a-z]?(?:\s?(?:bis|ter))?,?\s+"
    rf"(?:(?P<sw>{_SW_FOR})(?![\w'’])\.?\s+{_NOT_APP}(?!(?:{_STREET_NOUN}){_NW_END})(?:(?:{_JOIN_RE})\s+){{0,2}}{_NAMEWORD}(?:\s+{_NAMEWORD}){{0,2}}"
    rf"|(?P<sw2>{_SW_FOR_J})(?![\w'’])\s+(?:(?:{_JOIN_RE})\s+){{1,2}}{_NAMEWORD}(?:\s+{_NAMEWORD}){{0,2}}){_ZIPCITY_LC}", re.I)

# L5. Polish, no street word: "na Długiej 5/12", "przy Marszałkowskiej 10" (a name with a capital and the ending -ej, a house number)
_LC_PL_LOC = re.compile(rf"(?<![\w'’-])(?P<prep>na|przy|nad|pod|w)\s+(?-i:[A-ZŁŚŻŹĆŃÓĄĘ][a-ząćęłńóśźż]{{3,30}}(?:ej|iej))\s+(?P<house>\d{{1,4}}[a-z]?(?:\s?/\s?\d{{1,4}}[a-z]?)?)(?![\w]){_NOUNIT}{_UNIT}{_ZIPCITY_LC}", re.I)

_LC_NUMBERED = re.compile(r"(?<![\w@/.-])(?:calle|carrera|cra|cr|kr|avenida|av|transversal|diagonal|tv|dg|autopista)\.?\s*\d{1,3}[a-z]?(?:\s*(?:bis|sur|norte|este|oeste))?\s*(?:#|no\.?|n\u00ba|n\u00b0)\s*\d{1,3}[a-z]?\s*[-\u2013]\s*\d{1,3}(?![\w])", re.I)     # calle 80 #12-34 (Colombia)

# US state and zip: ", DC 20500", "Brooklyn NY 11201" (a state in capitals after a city, a state in any case after a comma, or after a word of three letters when it is not an everyday word: "chicago il 60601"; "OK 12345" or "ME 54321" is left alone)
_STATE_SET = frozenset(_STATES)
_STATE_WORDS = frozenset("IN OR ME HI OK OH ID AL LA MA PA CO AS DE MI VA NE".split())                                    # states that are also everyday words ("in", "or", "me", "ok", "de", "mi", "va")
_US_STATEZIP = re.compile(rf"(?<![\w'’-])([A-Za-z]{{2}})\s+{_ZIP5}(?![\w-])")
_AFTER_COMMA = re.compile(r",\s?$"); _AFTER_LOWER = re.compile(r"[a-z]\s$"); _AFTER_WORD = re.compile(r"[A-Za-z]{3}\s$")


def _us_statezip(m: re.Match) -> str:
    """"Washington, DC 20500", "Brooklyn NY 11201", "chicago il 60601": a state and a zip. After a comma the state may be in any case; in capitals it needs a lower-case word before it (a city); in any case after a word of
    three letters when it is not an everyday word. "OK 12345" and "in 20500 steps" are left alone."""
    st = m.group(1); up = st.upper(); before = m.string[max(0, m.start() - 4):m.start()]
    if up not in _STATE_SET: return m.group(0)
    if _AFTER_COMMA.search(before) or (st == up and _AFTER_LOWER.search(before)) or (up not in _STATE_WORDS and _AFTER_WORD.search(before)): return "[address]"
    return m.group(0)


_W3W = re.compile(r"///[a-z]{2,20}\.[a-z]{2,20}\.[a-z]{2,20}(?![\w.])|\bwhat3words\s*(?:[:=]\s*)?/{0,3}[a-z]{2,20}\.[a-z]{2,20}\.[a-z]{2,20}(?![\w.])", re.I)                    # ///filled.count.soap
# Coordinates in the layouts people paste: two numbers with 4 or more decimals (a place to within 11 metres).
#   "52.2297, 21.0122" (no label: both numbers then need two digits before the point), "gps: 52.2297; 21.0122", "lat 52.2297, lon 21.0122", "latitude: 48.8584 longitude: 2.2945", "lat=40.7580 lng=-73.9855",
#   "N 41.9028 E 12.4964", "41.9028° N, 12.4964° E", "40.7128N 74.0060W", "52,2297° N, 21,0122° E", "gps coordinates are 34.0522 -118.2437",
#   and degrees, minutes and seconds with N S E W: 52°13'47"N 21°00'44"E, N 52° 13' 47", E 21° 0' 44", 52° 13.783' N, 21° 0.739' E. A single number, or two numbers with no label and no letter, stay.
_LAT = r"[-−]?(?:[0-8]?\d|90)\.\d{4,}"
_LON = r"[-−]?(?:1[0-7]\d|0\d{2}|\d{1,2}|180)\.\d{4,}"
_LATC = r"(?:[0-8]?\d|90)[.,]\d{4,}"                                                                                  # no sign; a decimal comma too (52,2297° N)
_LONC = r"(?:1[0-7]\d|0\d{2}|\d{1,2}|180)[.,]\d{4,}"
_COORD = re.compile(rf"(?<![\w.]){_LAT}\s*[,;/]\s*{_LON}(?![\w.])")
_LAT_WORD = r"(?:lat(?:itud(?:e|ine)?)?|breite|breitengrad|szer(?:okość|okosc)?)\.?"
_LON_WORD = r"(?:lon(?:g(?:itud(?:e|ine)?)?)?|lng|länge|laenge|längengrad|laengengrad|dł(?:ugość|ugosc)?|dl)\.?"
_COORD_LAB = re.compile(rf"(?<![\w.]){_LAT_WORD}\s{{0,3}}[:=]?\s{{0,3}}{_LAT}[\s°]{{0,6}}[,;/]?\s{{0,3}}{_LON_WORD}\s{{0,3}}[:=]?\s{{0,3}}{_LON}\s{{0,3}}°?(?![\w.])", re.I)       # lat 52.2297, lon 21.0122
_COORD_HEM = re.compile(rf"(?<![\w.])(?:([NS])\s?)?{_LATC}\s?°?\s?([NS])?[\s,;/]+(?:([EW])\s?)?{_LONC}\s?°?\s?([EW])?(?![\w.])", re.I)                 # N 41.9028 E 12.4964, 41.9028° N, 12.4964° E (a letter for each: north or south, east or west)
_COORD_WORD = r"(?:gps|coords?|coordinates|coordenadas|coordonn[ée]es|koordinaten|współrzędne|wspolrzedne|location|ubicaci[oó]n|standort|lokalizacja|position|posici[oó]n|posizione|pin|map)"
_COORD_AFTER_WORD = re.compile(rf"\b{_COORD_WORD}\s*(?:(?:is|are|at|[:=-])\s*){{0,2}}({_LAT}[\s,;/]+{_LON})(?![\w.])", re.I)                                     # gps coordinates are 34.0522 -118.2437
_COORD_LABEL = re.compile(r"\b(?:gps|coords?|coordinates|location|lat|lng|lon|latitude|longitude|pin|map|maps|standort|ubicaci[oó]n|lokalizacja|wsp[oó][lł]rz[eę]dne)\s*[:=]?\s*$", re.I)
_POST_CUE = re.compile(r"\b(?:post\s?code|postal\s+code|zip(?:\s+code)?|plz|eircode|code\s+postal|c[o\u00f3]digo\s+postal|kod\s+pocztowy|postnummer|postleitzahl)\b\s*(?:is|:|=|-)?\s*(?:is\s+)?"
                       r"((?:[A-Za-z]{1,2}\d[A-Za-z\d]?\s?\d[A-Za-z]{2}|[A-Za-z]\d{2}\s?[A-Za-z0-9]{4}))(?![\w-])", re.I)     # "my postcode is ls6 2ab", "Eircode D02 X285": a UK or Irish postcode with its own word (it names a few houses). A zip code of digits stays: it names a district ("my zip is 90210")
_PO_BOX = re.compile(r"(?<![\w@/.-])(?:postfach|postbus|apartado(?:\s+de\s+correos)?|apdo\.?|bo[iî]te\s+postale|skrytka\s+pocztowa|casella\s+postale|caixa\s+postal|cx\.?\s*postal)\s*(?:n\.?[ºo°]?\.?\s*)?\d{1,7}(?![\w])" + _ZIPCITY_LC, re.I)     # Postfach 1234, Apartado de correos 123, Skrytka pocztowa 12 (with the zip and the city after it)
_DMS_PART = r"\d{1,3}\s?°\s?\d{1,2}(?:[.,]\d+)?\s?['′’]\s?(?:\d{1,2}(?:[.,]\d+)?\s?(?:\"|″|''|’’|”)\s?)?"                               # 52°13'47" and 52° 13.783'
_DMS = re.compile(rf"(?<![\w.])(?:([NS])\s?)?{_DMS_PART}([NS])?[\s,;/]+(?:([EW])\s?)?{_DMS_PART}([EW])?(?![\w])")        # 52°13'47"N 21°00'44"E, N 52° 13' 47", E 21° 0' 44"
_MAPAT = re.compile(r"(?<![\w@])@[-−]?\d{1,3}\.\d{4,},[-−]?\d{1,3}\.\d{4,}(?:,\d+(?:\.\d+)?[zmaZMA])?")                   # @52.2297,21.0122,17z: the position in a map link
_DIGIT = re.compile(r"\d")
_ADJACENT = re.compile(r"\[address\](?:,\s*\[address\])+")


def _coord(m: re.Match) -> str:
    a, b = (re.match(r"[-−]?(\d+)\.", x.strip()).group(1) for x in re.split(r"\s*[,;/]\s*", m.group(0)))
    labelled = _COORD_LABEL.search(m.string, max(0, m.start() - 20), m.start())
    if not labelled and len(a) >= 2 and len(b) == 1: return "[address]"                          # 51.5074, -0.1278 (London, Paris, Madrid): a latitude of two digits and a longitude of one; 3.1415, 2.7182 (one digit each) stays
    return "[address]" if labelled or (len(a) >= 2 and len(b) >= 2) else m.group(0)             # two numbers with 4 decimals are not always a place (3.1415, 2.7182): a label, or two numbers of two digits


def _coord_hem(m: re.Match) -> str:
    return "[address]" if (m.group(1) or m.group(2)) and (m.group(3) or m.group(4)) else m.group(0)       # a letter for north or south AND one for east or west


def _coord_after_word(m: re.Match) -> str:
    return m.group(0)[:m.start(1) - m.start()] + "[address]"


def _addr_first(m: re.Match) -> str:
    h = m.group("house")
    if (m.group("sw") or "").lower() in _AMBIGUOUS_FIRST and re.fullmatch(r"(?:19|20)\d\d", h): return m.group(0)       # via facebook 2018
    return "[address]"


def _addr_en(m: re.Match) -> str:
    if m.group("sw").lower() in _ALSO_SET and not m.group("post") and not _ALSO_CUE.search(m.string, max(0, m.start() - 30), m.start()): return m.group(0)     # "3 big drive": only after "at", "to", "live" ... or with a postcode
    return "[address]"


def _addresses(t: str) -> str:
    t = ADDRESS.sub("[address]", t)
    t = _COMPOUND.sub("[address]", t)
    if _DIGIT.search(t):                                                                        # every rule below needs a house number or a zip
        t = _COMPOUND_CAP.sub(_compound_cap, t)
        t = _COMPOUND_SC.sub("[address]", t)
        t = _TR_STREET.sub("[address]", t)
        t = _LC_FIRST.sub(_addr_first, t)
        t = _LC_NUMFIRST.sub(_addr_en, t)
        if _NAMENUM_HINT.search(t): t = _LC_NAMENUM.sub("[address]", t)
        t = _LC_NUMFOR.sub("[address]", t)
        t = _LC_PL_LOC.sub(lambda m: m.group("prep") + " [address]", t)
        t = _LC_NUMBERED.sub("[address]", t)
        t = _US_STATEZIP.sub(_us_statezip, t)
        t = _MAPAT.sub("[address]", t)
        t = _COORD_LAB.sub("[address]", t)
        t = _COORD_AFTER_WORD.sub(_coord_after_word, t)
        t = _COORD_HEM.sub(_coord_hem, t)
        t = _COORD.sub(_coord, t)
        t = _DMS.sub(_coord_hem, t)
        t = _PO_BOX.sub("[address]", t)
        t = _POST_CUE.sub(lambda m: m.group(0)[:m.start(1) - m.start()] + "[address]", t)
    t = _W3W.sub("[address]", t)
    return _ADJACENT.sub("[address]", t)                                                         # a street and its zip code and city, read by two rules: one placeholder


PLACEHOLDERS = ("[email]", "[phone]", "[link]", "[address]", "[handle]")
_BACK = {"[email]": "an email address", "[phone]": "a phone number", "[link]": "a link", "[address]": "an address", "[handle]": "a handle"}
_TOKEN = re.compile(r"\[(email|phone|link|address|handle)\]")


def mask_text(text: str) -> str:
    """The text with emails, links, IP addresses, handles, street addresses and phone, card and account numbers replaced by placeholders. Order matters: emails first (they contain a domain), then links, handles, addresses, numbers
    (a card number or an IBAN is shown to a model as [phone]: it is a number that identifies someone, and the model has no use for it)."""
    if not text: return text
    t = _clean(text)
    if "[" in t or "(" in t or "{" in t: t = _DEFANG.sub(".", t)
    t = EMAIL_BR.sub("[email]", t)
    t = EMAIL_WORDS.sub("[email]", t)
    t = EMAIL.sub("[email]", t)
    t = _EMAIL_AT.sub(_email_at, t)
    t = _EMAIL_NODOT.sub("[email]", t)
    t = _LINK_WORDS.sub(_link_words, t)
    t = URL.sub("[link]", t)
    t = _EXT_LINK.sub(_ext_link, t)
    t = IPV6.sub(_ipv6, t)
    t = IPV4.sub(_ipv4, t)
    t = _LOCALHOST.sub("[link]", t)
    t = _LOCAL_HOST.sub("[link]", t)
    t = _LABELLED.sub(_labelled, t)
    t = _LABELLED_STRICT.sub(_labelled_strict, t)
    t = _LABELLED_USER.sub(_labelled_user, t)
    t = _TRAIL_LABEL.sub(_trail_label, t)
    t = _FOLLOW.sub(_follow, t)
    t = _TAG1234.sub(_tag1234, t)
    t = _NAME_BEFORE.sub(_name_before, t)
    t = _REDDIT.sub("[handle]", t)
    t = _AT.sub(_at_handle, t)
    t = _addresses(t)
    t = _id_numbers(t)
    t = IBAN.sub(_iban, t)
    t = _ACCOUNT_PL.sub("[phone]", t)
    t = _SORTCODE.sub(lambda m: m.group(0)[:m.start(1) - m.start()] + "[phone]", t)
    if "," in t or "\u00b7" in t or "\u2022" in t: t = _COMMA_NUM.sub(_comma_num, t)
    t = PHONE_SLASH.sub(_phone_slash, t)
    t = _phones(t)
    t = _SAID_NUMBER.sub(_said_number, t)
    if "\u20e3" in t: t = _KEYCAP_RUN.sub("[phone]", t)
    return t


def has_placeholder(text: str) -> bool:
    return bool(_TOKEN.search(text or ""))


def cut_masked(text: str, limit: int) -> str:
    """The text MASKED first and cut to `limit` characters after it, for a caller that has to shorten a message before a model sees it. Cutting first would leave the front of a number ("call 600 100" of "600 100 200":
    6 digits, too few for the rules to see) in the prompt. The cut falls at the end of a word and never inside a [placeholder]; a text that fits is returned whole."""
    t = mask_text(text or "")
    if limit <= 0: return ""
    if len(t) <= limit: return t
    cut = t[:limit]
    k = cut.rfind("[")
    if k != -1 and "]" not in cut[k:]: cut = cut[:k]                                           # half a placeholder: drop it
    elif t[limit:limit + 1].strip() and " " in cut[-30:]: cut = cut[:cut.rindex(" ")]          # in the middle of a word: back to the end of the word before
    return cut.rstrip()


def unmask_words(text: str) -> str:
    """A placeholder a model repeated, as plain words, so no bracket token reaches the page."""
    return _TOKEN.sub(lambda m: _BACK["[" + m.group(1) + "]"], text or "")
