"""What the words on a chat screenshot look like. Pure Python, no geometry, no Vision: the layout step (`ocr_layout.py`) asks these functions what a line IS.

  times           "5:58 PM", "17:58", "5.58 pm", "17h58", and a time at the end of a line ("Ok 10:42 vv": the time and the two ticks that WhatsApp draws)
  date labels     "Today", "Yesterday 9:12 PM", "Mon 12 Mar", "Tue, Feb 20 at 6:51 PM", "12 March 2024", "12/03/2024", "Heute", "Wczoraj", "Hier", "Ayer", "Вчера" ... in English, Polish, Spanish, French, German,
                  Russian, Ukrainian, Portuguese and Italian. A label is only taken when EVERY word of the line is a part of a date (day, month, year, weekday, time, "at"): a message is never a label.
  chrome          status bar text ("9:41", "5G", "87%"), the box you type in ("iMessage", "Type a message"), "Delivered", "Read 10:42", "Seen", "Typing...", the keys of a keyboard, the lines under a header
  names           what a name above a message looks like ("Anna", "Marek Nowak", "~ Sam", "+48 600 123 456") and a header line ("Marek Nowak  10:42 AM")

Nothing here keeps or logs a word of the text."""
from __future__ import annotations
import difflib, re, unicodedata
from contextvars import ContextVar
from datetime import date, timedelta

# How long a text is that these functions read. A line of a picture is short, but a function must not depend on that: a text of 235,000 blanks or brackets (an edited message, a hostile file) has to cost about as much as one
# of 4,000. So each function that reads a line cuts it to the longest line it can mean BEFORE any pattern runs (a time, a header or a box you type in is far shorter than LINE_MAX; a message is at most TEXT_MAX, the
# longest message the layout makes, ocr_layout.MAX_MESSAGE_CHARS), and every pattern is written so that a run of blanks, brackets or digits is read once (no two neighbouring parts that can both take the same blanks).
LINE_MAX = 200                    # a time stamp, a header ("Marek Nowak  10:42 AM"), a status bar, the box you type in, a key: nothing of these is longer
TEXT_MAX = 4000                   # a whole message

# ---- folding -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------

_MAP = str.maketrans({"ł": "l", "Ł": "l", "ß": "ss", "ø": "o", "đ": "d", "ı": "i", "’": "'", "‘": "'", "`": "'", "´": "'"})


def fold(s: str) -> str:
    """Lower case without accents (Polish "ł" is "l", Russian "й" is "и"), for comparing words."""
    s = unicodedata.normalize("NFKD", s.translate(_MAP))
    return "".join(c for c in s if not unicodedata.combining(c)).casefold()


_ALIKE = str.maketrans("аАВеЕКМНоОрРсСТухХіІ", "aABeEKMHoOpPcCTyxXiI")          # Cyrillic letters that look like Latin ones (the reader, asked for Russian as well, sometimes writes "Туре" for "Type")


def latin_alike(s: str) -> str:
    """The text with Cyrillic look-alikes written as the Latin letters they look like, in the words that are made of such letters only (and so can be read as Latin words)."""
    out = []
    for tok in re.split(r"(\s+)", s):
        cyr = [c for c in tok if "\u0400" <= c <= "\u04ff"]
        out.append(tok.translate(_ALIKE) if cyr and all(c in "аАВеЕКМНоОрРсСТухХіІ" for c in cyr) else tok)
    return "".join(out)


def cyrillic_share(s: str) -> float:
    """The share of the letters of a text that are Cyrillic (0 to 1)."""
    cyr = sum(1 for c in s if "\u0400" <= c <= "\u04ff"); lat = sum(1 for c in s if c.isalpha() and c < "\u0250")
    return cyr / (cyr + lat) if cyr + lat else 0.0


def squash(s: str) -> str:
    """Letters and digits only, folded: what two readings of the same line have in common."""
    return "".join(c for c in fold(s) if c.isalnum())


def words(s: str) -> list[str]:
    return [w for w in re.split(r"\s+", s.strip()) if w]


# ---- times ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------

_AMPM = r"(?:[ap]\.?\s?m\.?)"
_TICKS = r"(?:[✓✔√]{1,3}|[vVwWyYmM]{1,3}[lI1!]?|//|[✗xX]{1,2}|\\\\|\|{1,2})"           # the two ticks of a sent message are read as "vv", "w", "√√", "//" or "vl" (the blanks around them are written where they are used: two neighbouring \s* are a search that grows with the square of a run of blanks)
_TIME_BODY = rf"(?P<h>\d{{1,2}})(?:(?P<sep>[:.h])\s?(?P<m>\d{{2}}))(?::(?P<s>\d{{2}}))?(?:\s?(?P<ap>{_AMPM}))?"
_TICKS_BEFORE = r"(?:(?:[✓✔√]{1,3}|[nvwy]{1,2}/?|/{1,2}|\\{1,2}|\|{1,2})\s?)?"                  # the two ticks drawn in front of the time ("N/ 10:41", "V 10:47", "// 10:43") are read as a letter and a slash
_TIME_ONLY = re.compile(rf"^\s*(?:[•·*~'’`´‘.\-–—]\s*)?{_TICKS_BEFORE}{_TIME_BODY}\s*(?:{_TICKS}\s*)?$", re.I)           # a bullet or a dot before the time is something the reader added
_TIME_TAIL = re.compile(rf"^(?P<body>.*\S)\s+(?P<t>\d{{1,2}}[:.h]\d{{2}}(?::\d{{2}})?(?:\s?{_AMPM})?)\s*(?:(?P<ticks>[✓✔√]{{1,3}}|[vVwWyY]{{1,3}}[lI1!]?|//|[✗xX]{{1,2}}|\\\\|\|{{1,2}})\s*)?$", re.I)


def _hm(h: str, m: str, ap: str | None, sep: str | None) -> tuple[int, int] | None:
    h, m = int(h), int(m)
    if m > 59: return None
    if ap:
        ap = ap.lower().replace(".", "").replace(" ", "")
        if not 1 <= h <= 12: return None
        h = h % 12 + (12 if ap.startswith("p") else 0)
    elif sep == "." : return None                    # "3.14" is a number, not a time, unless am/pm says so
    return (h, m) if h < 24 else None


def time_of(text: str) -> tuple[int, int] | None:
    """(hour, minute) when the WHOLE line is a time (with ticks after it allowed), else None. A time is short: a line of more than LINE_MAX characters (blanks around it do not count) is not read."""
    t = text.strip()
    if len(t) > LINE_MAX: return None
    m = _TIME_ONLY.match(t)
    return _hm(m["h"], m["m"], m["ap"], m["sep"]) if m else None


_BROKEN_TIME = re.compile(r"^\d{1,3}\s?[:.•·]\s?[\dOo/|lI]{1,2}\s?(?:[✓✔√vVwWyYiIlL|]{1,3}|[vVwW][1lI!]|//|\\\\)?$")


def is_broken_time(text: str) -> bool:
    """The time of a bubble in which the reader got a digit wrong ("10:4/vv" for "10:47 vv"): a time stamp of the app, never the words of a person. A time that was read well is `time_of`."""
    t = text.strip()
    return len(t) <= 11 and time_of(t) is None and bool(_BROKEN_TIME.match(t)) and bool(re.search(r"[:.•·]", t)) and (bool(re.search(r"[✓✔√vVwWyY/\\]", t)) or not t.replace(":", "").replace(".", "").replace(" ", "").isdigit())


def split_time_tail(text: str) -> tuple[str, tuple[int, int]] | None:
    """("Ok", (10, 42)) for "Ok 10:42 vv": the words and the time that ends the line. None when the line does not end with a time (or is longer than TEXT_MAX, the longest message)."""
    if len(text) > TEXT_MAX: return None
    m = _TIME_TAIL.match(text)
    if not m: return None
    t = re.match(rf"^{_TIME_BODY}$", m["t"], re.I)
    hm = _hm(t["h"], t["m"], t["ap"], t["sep"]) if t else None
    return (m["body"].rstrip(), hm) if hm else None


def hhmm(t: tuple[int, int]) -> str:
    return f"{t[0]:02d}:{t[1]:02d}"


# ---- date labels ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------

MONTHS = {  # folded first letters of a month name -> month number (the same March in every language)
    "jan": 1, "gen": 1, "ene": 1, "sty": 1, "янв": 1, "січ": 1, "feb": 2, "fev": 2, "lut": 2, "фев": 2, "лют": 2, "mar": 3, "мар": 3, "бер": 3, "apr": 4, "avr": 4, "abr": 4, "kwi": 4, "апр": 4, "кві": 4,
    "may": 5, "mai": 5, "maj": 5, "mag": 5, "мая": 5, "май": 5, "тра": 5, "jun": 6, "juin": 6, "giu": 6, "cze": 6, "июн": 6, "чер": 6, "jul": 7, "juil": 7, "lug": 7, "lip": 7, "июл": 7, "лип": 7,
    "aug": 8, "ago": 8, "aou": 8, "sie": 8, "авг": 8, "сер": 8, "sep": 9, "set": 9, "wrz": 9, "сен": 9, "вер": 9, "oct": 10, "okt": 10, "out": 10, "ott": 10, "paz": 10, "окт": 10, "жов": 10,
    "nov": 11, "lis": 11, "ноя": 11, "лис": 11, "dec": 12, "dic": 12, "dez": 12, "gru": 12, "дек": 12, "гру": 12,
}
WEEKDAY_ABBR = {  # short forms of a weekday -> 0 (Monday) .. 6 (Sunday). Forms that are also a month or an everyday word ("mar", "nie", "son") are left out.
    "mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6, "pon": 0, "wto": 1, "sro": 2, "czw": 3, "pia": 4, "sob": 5, "lun": 0, "mie": 2, "jue": 3, "vie": 4, "sab": 5, "dom": 6,
    "mer": 2, "jeu": 3, "ven": 4, "sam": 5, "dim": 6, "gio": 3, "seg": 0, "ter": 1, "qua": 2, "qui": 3, "sex": 4, "tues": 1, "weds": 2, "thur": 3, "thurs": 3,
}
WEEKDAY_FULL = {fold(w): i for i, names in enumerate([
    "monday lunes lundi montag poniedzialek segunda-feira segunda lunedi понедельник понеділок", "tuesday martes mardi dienstag wtorek terca-feira terca martedi вторник вівторок",
    "wednesday miercoles mercredi mittwoch sroda quarta-feira quarta mercoledi среда середа", "thursday jueves jeudi donnerstag czwartek quinta-feira quinta giovedi четверг четвер",
    "friday viernes vendredi freitag piatek sexta-feira sexta venerdi пятница п'ятниця", "saturday sabado samedi samstag sonnabend sobota sabato суббота субота", "sunday domingo dimanche sonntag niedziela domenica воскресенье неділя"]) for w in names.split()}
RELATIVE = {fold(w): d for d, names in (("today", "today heute dzisiaj dzis hoy aujourd'hui hoje oggi сегодня сьогодні"), ("yesterday", "yesterday gestern wczoraj ayer hier ontem ieri вчера вчора")) for w in names.split()}
_JOIN = {fold(w) for w in "at um o de del a à em alle ore в о у kl godz om la le el на ob w le r г р год року las los às uhr".split()}
_ORDINAL = re.compile(r"^(\d{1,2})(?:st|nd|rd|th|º|ª|er|e|\.|o|ro)?$", re.I)
_NUMDATE = re.compile(r"^(\d{1,4})[/.\-](\d{1,2})[/.\-](\d{1,4})$")


def _is_month(tok: str) -> int | None:
    f = fold(tok.strip("."))
    if not 3 <= len(f) <= 12 or not f[0].isalpha(): return None
    for n in (4, 3):
        if f[:n] in MONTHS and len(f) <= n + 8: return MONTHS[f[:n]]
    return None


def _is_weekday(tok: str, strict: bool) -> int | None:
    f = fold(tok.strip("."))
    if f in WEEKDAY_FULL: return WEEKDAY_FULL[f]
    if strict: return None
    return WEEKDAY_ABBR.get(f)


def parse_label(text: str) -> dict | None:
    """A date label: {"rel": "today"|"yesterday"|None, "wd": 0..6|None, "d": day|None, "mo": month|None, "y": year|None, "num": (a, b, c)|None, "time": (h, m)|None, "strong": bool}, or None when some
    word of the line is not part of a date. `strong` means the label names a day (a month with a day, or a numeric date), so it can be a label wherever it stands; a weak one ("Today", "Monday") must be centred.
    A time on its own is not a label here (see `time_of`)."""
    t = text.strip().strip("-–—·•|[]()").strip()
    if not t or len(t) > 48 or not re.search(r"\d|[^\W\d_]{3}", t): return None
    t = re.sub(r"[,·•|]", " ", t)
    toks = [x for x in t.split() if x]
    if not toks or len(toks) > 8: return None
    out = {"rel": None, "wd": None, "d": None, "mo": None, "y": None, "num": None, "time": None, "strong": False}
    i = 0; days: list[int] = []; ampm: str | None = None
    while i < len(toks):
        tok = toks[i]; f = fold(tok)
        m = re.match(rf"^{_TIME_BODY}$", tok, re.I)
        if m and out["time"] is None:
            ap = m["ap"]
            if ap is None and i + 1 < len(toks) and re.fullmatch(_AMPM, toks[i + 1], re.I): ap = toks[i + 1]; i += 1
            hm = _hm(m["h"], m["m"], ap, m["sep"] if not ap else ":")
            if hm is None: return None
            out["time"] = hm; i += 1; continue
        n = _NUMDATE.match(tok)
        if n and out["num"] is None and out["d"] is None:
            out["num"] = (int(n[1]), int(n[2]), int(n[3]), len(n[1]), len(n[3])); out["strong"] = True; i += 1; continue
        if f in RELATIVE and out["rel"] is None: out["rel"] = RELATIVE[f]; i += 1; continue
        if f in _JOIN or f in ("r", "г", "р"): i += 1; continue
        wd = _is_weekday(tok, strict=False)
        if wd is not None and out["wd"] is None and (f in WEEKDAY_FULL or len(toks) > 1): out["wd"] = wd; i += 1; continue
        mo = _is_month(tok)
        if mo is not None and out["mo"] is None: out["mo"] = mo; i += 1; continue
        if re.fullmatch(r"(?:19|20)\d{2}", tok) and out["y"] is None: out["y"] = int(tok); i += 1; continue
        o = _ORDINAL.match(tok)
        if o and 1 <= int(o[1]) <= 31 and len(days) < 1: days.append(int(o[1])); i += 1; continue
        return None
    if days: out["d"] = days[0]
    if out["mo"] is not None and out["d"] is not None: out["strong"] = True
    elif out["d"] is not None or out["mo"] is not None: return None                       # a lone month or a lone day number is not a date label
    if out["y"] is not None and not out["strong"]: return None
    if out["rel"] is None and out["wd"] is None and not out["strong"]: return None
    return out


def resolve_date(label: dict, today: date, day_first: bool = True) -> date | None:
    """The calendar day a label names, only when it can be told for certain: a full date, or a day and month with a weekday that fixes the year (the latest year, up to 6 years back, in which that day was that weekday)."""
    y, mo, d = label.get("y"), label.get("mo"), label.get("d")
    num = label.get("num")
    if num:
        a, b, c, la, lc = num
        try:
            if la == 4: return date(a, b, c)
            if lc == 4 or lc == 2:
                yy = c + 2000 if lc == 2 else c
                dd, mm = (a, b) if day_first else (b, a)
                if a > 12: dd, mm = a, b
                elif b > 12: dd, mm = b, a
                return date(yy, mm, dd)
        except ValueError: return None
        return None
    if mo and d:
        if y:
            try: return date(y, mo, d)
            except ValueError: return None
        if label.get("wd") is not None:
            for yy in range(today.year, today.year - 7, -1):
                try: cand = date(yy, mo, d)
                except ValueError: continue
                if cand.weekday() == label["wd"] and cand <= today + timedelta(days=1): return cand
    return None


def numdate_is_ambiguous(label: dict) -> bool:
    n = label.get("num")
    return bool(n and n[3] != 4 and n[0] <= 12 and n[1] <= 12 and n[0] != n[1])


# ---- chrome ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------

_STATUS = re.compile(r"^(?:\d{1,3}%|[345]g|lte|wi-?fi|e|edge|vpn|sos|\d{1,3}|[^\w\s]{1,8})(?:\s+(?:\d{1,3}%|[345]g|lte|wi-?fi|\d{1,3}|[^\w\s]{1,6}))*$", re.I)          # (the same words as before, written so that a blank belongs to exactly one part: "5 %" is "5" and "%", a sign never holds a blank, "wifi" is one way. With \s?% beside \W{1,6}, which took blanks too, a line of a few dozen blanks and signs took minutes)
_CARRIER = re.compile(r"^(?:no (?:service|sim)|sos|carrier|vodafone|o2|ee|three|orange|t-mobile|verizon|at&t|plus|play|telekom|movistar|sfr|tim|vivo)$", re.I)


def is_status_text(text: str) -> bool:
    """Text of a phone's status bar: the clock, the network, the battery."""
    t = text.strip()
    if time_of(t) is not None and not re.search(r"[✓✔√]", t): return True
    return bool(_STATUS.match(t) or _CARRIER.match(t))


def _forms(text: str) -> list[str]:
    """The folded text, and the folded text with look-alike Cyrillic letters written as Latin (when that is different)."""
    a = fold(text); b = fold(latin_alike(text))
    return [a] if a == b else [a, b]


_PLACEHOLDER = re.compile(
    r"^(?:[il1]message|message|messages?\.{0,3}|text message|type a (?:new )?message\.{0,3}|type message|type here|write a (?:message|reply|comment)\.{0,3}|send a (?:message|chat)\.{0,3}|enter (?:a )?message|add a comment\.{0,3}|"
    r"signal[- ]?(?:message|nachricht|mensaje|mensagem|messaggio|wiadomosc|message)|aa|reply\.{0,3}|message #?\S{1,30}|message @\S{1,30}|"
    r"escribe un mensaje|escribir mensaje|mensaje|napisz wiadomosc|wiadomosc|napisz wiadomosc\.{0,3}|ecrire un message|ecrivez un message|message\.{0,3}|nachricht(?: schreiben)?|schreib eine nachricht|"
    r"escreva uma mensagem|digite uma mensagem|mensagem|scrivi un messaggio|messaggio|"
    r"сообщение|напишите сообщение|введите сообщение|написати повідомлення|повідомлення|напишіть повідомлення)$", re.I)


PLACEHOLDER_MAX = 120             # the longest placeholder ("message #" and 30 more characters) is 39 characters; this leaves room for marks that fold away
_SURE_PLACEHOLDERS = ("type a message", "type a new message", "write a message", "text message", "send a message", "enter message", "add a comment", "escribe un mensaje", "napisz wiadomosc", "ecrivez un message", "schreib eine nachricht")


def is_input_placeholder(text: str) -> bool:
    """The grey words of the box you type in. A letter the reader got wrong ("lype a message") does not hide them (the long ones are matched with a small difference allowed). The longest of them is under 45 characters:
    a text of more than PLACEHOLDER_MAX characters (blanks around it do not count) is not one, and is not folded or compared at all."""
    if len(text) > PLACEHOLDER_MAX:
        text = text.strip()                                                                  # (blanks round a short text do not make it long; a short text is read exactly as it was)
        if len(text) > PLACEHOLDER_MAX: return False
    if any(bool(_PLACEHOLDER.match(f.strip(" .…")) or _PLACEHOLDER.match(f.strip())) for f in _forms(text)): return True
    f = fold(text).strip(" .…")
    return len(f) >= 12 and any(difflib.SequenceMatcher(None, f, p).ratio() >= 0.88 for p in _SURE_PLACEHOLDERS)


_DELIVERY = re.compile(
    r"^(?:delivered|not delivered|read|seen|sent|sending\.{0,3}|failed|failed to send|delivered to everyone|read by everyone|seen by .{1,30}|sent just now|seen just now|just now|"
    r"(?:read|seen|delivered|sent) (?:today |yesterday |at |on )?\d.{0,24}|(?:read|seen|delivered) (?:just now|today|yesterday).{0,12}|tap and hold to react|"
    r"dostarczono|przeczytano|wyswietlono|wyslano|odczytano|entregado|leido|visto|enviado|distribue|envoye|lu|vu|zugestellt|gelesen|gesehen|gesendet|entregue|lido|visualizado|consegnato|letto|visualizzato|inviato|"
    r"доставлено|прочитано|просмотрено|отправлено|переглянуто|надіслано|прочитане)$", re.I)
_RECEIPT_TIME = re.compile(r"(?:read|seen|sent|delivered)(?: (?:today|yesterday|at|on))? \d{1,2}[:.h]\d{2}(?: ?[ap]\.?m\.?)?", re.I)
_WEAK_DELIVERY = {"read", "seen", "sent", "lu", "vu", "visto", "letto", "lido", "lesen", "failed"}
_TYPING = re.compile(r"^(?:(?:.{1,30} )?is typing\s*(?:\.{0,4}|…)?|(?:typing|pisze|escribiendo|ecrit|schreibt|digitando|scrive|печатает|друкує)\s*(?:\.{1,4}|…))$", re.I)
_SUBTITLE = re.compile(r"^(?:online|offline|active now|active \d+\s?\w+ ago|active (?:today|yesterday)|last seen.{0,40}|was last seen.{0,40}|tap here for (?:contact|group) info|tap for info|ostatnio widziany.{0,40}|en linea|ult\.? vez.{0,40}|"
                       r"en ligne|vu pour la derniere fois.{0,40}|zuletzt online.{0,40}|в сети|был\(а\) в сети.{0,40}|онлайн|у мережі|був\(ла\) у мережі.{0,40}|\d+ (?:members|participants|uczestnik\w*))$", re.I)
_REACTION = re.compile(r"^(?:liked|loved|laughed at|emphasized|disliked|questioned|reacted\b.{0,20})\s*[“\"'‘].*$", re.I)
_PREVIEW = re.compile(r"^(?:tap to load preview|link preview|open link|preview unavailable|tap to view|view in browser|this message was deleted|you deleted this message|waiting for this message)$", re.I)


def is_delivery_note(text: str, small: bool = True) -> bool:
    """"Delivered", "Read 10:42", "Seen by Anna", and the same in other languages. A word that can also start a message ("Read", "Sent") counts only when the line is `small` (the note's letters are smaller than a message's)."""
    for f in _forms(text):
        f = f.strip(" .…")
        if _DELIVERY.match(f): return small or f.split()[0] not in _WEAK_DELIVERY or bool(_RECEIPT_TIME.fullmatch(f))                 # "Read 9:30 AM" is a receipt at any size ("Read 5 pages" is not)
    return False


def is_typing_note(text: str) -> bool:
    return any(bool(_TYPING.match(f.strip())) for f in _forms(text)) and len(text) <= 48


def is_header_subtitle(text: str) -> bool:
    """"online", "last seen today at 10:12", "12 members", and the list of a group ("Anna, Marek, You": the "You" is a capital, so "...for you, you" in a message is not one)."""
    return any(bool(_SUBTITLE.match(f.strip())) for f in _forms(text)) or bool(re.fullmatch(r".{1,40}, You", text.strip()))


_NOTICE = re.compile(
    r"^(?:(?:your )?messages and calls are end[- ]to[- ]end encrypted|messages are end[- ]to[- ]end encrypted|this chat is (?:now )?end[- ]to[- ]end encrypted|end[- ]to[- ]end encrypted|"
    r"(?:you(?:'| a)re|you are) now (?:connected|friends)|your security code(?: with [^.]{1,40})? (?:has )?changed|tap to learn more|(?:missed )?(?:voice|video) call(?: \d.{0,12})?$|"
    r"disappearing messages (?:are|were) |(?:you )?turned (?:on|off) disappearing|waiting for this message|messages and calls are secured|"
    r"wiadomosci i polaczenia sa szyfrowane|utworzono grupe|kod bezpieczenstwa .{0,40}zmienil|creaste el grupo|"
    r"los mensajes y las llamadas estan cifrados|el codigo de seguridad .{0,40}cambio|"
    r"nachrichten und anrufe sind ende-zu-ende-verschlusselt|les messages et les appels sont chiffres de bout en bout|as mensagens e chamadas sao protegidas|i messaggi e le chiamate sono crittografati|"
    r"сообщения и звонки защищены|повідомлення та дзвінки захищені)", re.I)
_Q = r"(?:\s*[\"“«„'‘][^\"”»“'’]{1,60}[\"”»“'’]?)?"                                                      # the name of a group or a subject, in quotes, as a chat app writes it
# "<Name> <what the app says happened>": the name is "You" or a name as a chat app writes it (a capital letter, up to three words), and nothing may follow the verb but what the app writes ("Tom left early" is a message)
_DONE = re.compile(
    rf"^(?:created (?:this |the |a )?group{_Q}|(?:was|were) added|left(?: the (?:group|chat))?|joined (?:the (?:group|chat)|using [^.]{{1,50}}|via [^.]{{1,50}}|telegram|signal|messenger)|"
    rf"changed (?:the |this )?group (?:icon|name|description|photo|picture|subject)(?: to)?{_Q}|changed (?:the )?subject{_Q}( to [^.]{{1,40}})?|changed (?:their|his|her) (?:name|number|phone number)|(?:blocked|unblocked) this contact|"
    rf"utworzyl(?:a|es|as)? grupe{_Q}|dodal(?:a)? (?:cie|ciebie)|opuscil(?:a)? grupe|zmienil(?:a)? (?:temat|nazwe|opis){_Q}|"
    rf"(?:creaste|creo) (?:el|este) grupo{_Q}|te anadio|(?:salio|saliste) del grupo|cambio el asunto{_Q}|"
    rf"hat die gruppe erstellt|hat dich hinzugefugt|a cree le groupe|vous a ajoute|ha creato il gruppo|ti ha aggiunto|criou o grupo|adicionou voce)$", re.I)
_NOT_NAMES = {fold(w) for w in "he she we they it i my his her our their this that there here then so and but or if as at in on of to the a an some all one any no not yes me him us them who what when where how why".split()}


def _names_list(text: str) -> bool:
    """"you", or names written one after the other ("Ola, Piotr and Ewa")."""
    parts = [p.strip() for p in re.split(r",| and | i | y | und | et ", text) if p.strip()]
    return bool(parts) and len(parts) <= 6 and all(fold(p) == "you" or (looks_like_name(p) and fold(p.split()[0]) not in _NOT_NAMES) for p in parts)


def is_notice_start(text: str) -> bool:
    """The first words of a notice that the chat app writes in the middle of the chat ("Messages and calls are end-to-end encrypted", "You created this group", "Ola joined the group", "Missed voice call", "Your security code
    with Ola changed", and the same in Polish, Spanish, German, French, Portuguese, Italian, Russian and Ukrainian). A person does not write these in this form: "Tom left early", "Video call at five?", "She added you to the
    list" and "I created a group for the trip" are messages."""
    t = " ".join(text.split()).strip(" .…")
    if any(bool(_NOTICE.match(f.strip())) for f in _forms(t)): return True
    ws = t.split()
    for k in (1, 2, 3, 4):                                                                    # the name, then what happened
        if len(ws) <= k: break
        name, rest = " ".join(ws[:k]), " ".join(ws[k:])
        if not (name == "You" or (looks_like_name(name) and fold(ws[0]) not in _NOT_NAMES)): continue
        if any(bool(_DONE.match(f.strip())) for f in _forms(rest)): return True
        m = re.match(r"^(?:added|removed) (.{1,60})$", rest, re.I)                              # "Marek added Ola, Piotr", "You removed Ewa"
        if m and _names_list(m.group(1)): return True
    m = re.match(r"^(?:say hi to|wave to|say hello to) (.{1,40})$", t, re.I)                  # Messenger: "Say hi to Anna"
    return bool(m and looks_like_name(m.group(1)))


def is_reaction_or_preview(text: str) -> bool:
    return any(bool(_REACTION.match(f.strip()) or _PREVIEW.match(f.strip())) for f in _forms(text))


_KEY_WORDS = {"123", "abc", "space", "return", "go", "send", "done", "search", "next", "emoji", "shift", "delete", ".?123", "#+=", "espacio", "intro", "leerzeichen", "spacja", "пробел", "пропуск", "ir"}
_KEY_ROWS = ("qwertyuiop", "asdfghjkl", "zxcvbnm", "azertyuiop", "qsdfghjklm", "wxcvbn", "qwertzuiop", "yxcvbnm", "1234567890", "йцукенгшщзхъ", "фывапролджэ", "ячсмитьбю", "ґєіїйцукенгшщзх")


def is_key(text: str) -> bool:
    """One key of a keyboard: a single letter or digit (or two characters), or a word such as "space" or "return"."""
    t = text.strip()
    if fold(t) in _KEY_WORDS: return True
    if len(t) <= 2 and (t.isalnum() or not any(c.isalnum() for c in t)): return True
    return False


def is_key_row_text(text: str) -> bool:
    """A whole row of keys read as one line: "QWERTYUIOP", "A S D F G H J K L"."""
    f = fold(text).replace(" ", "")
    return len(f) >= 5 and any(f in row for row in _KEY_ROWS)


# ---- names and headers -------------------------------------------------------------------------------------------------------------------------------------------------------------------

_STOP = {fold(w) for w in """ok okay yes no hi hello hey thanks thank you sure fine lol haha please sorry yeah yep nope good great cool nice maybe why what when who how where really wow oh ah hmm bye goodnight morning
tak nie dzieki dziekuje dobrze czesc hej prosze przepraszam jasne no gracias hola vale bien si merci oui non salut ja nein danke hallo sim nao obrigado ciao grazie да нет привет спасибо так ні дякую привіт
please stop why now later tomorrow today yesterday never always again done""".split()}
_NAME_WORD = r"[^\W\d_][\w'’.\-]*"
_NAME = re.compile(rf"^~?\s?{_NAME_WORD}(?: {_NAME_WORD}){{0,3}}$")
_PHONE = re.compile(r"^\+?\d[\d ()\-]{6,18}\d$")
_PARTICLES = {"van", "von", "de", "da", "di", "la", "le", "bin", "al", "del", "der", "den", "dos", "du", "el", "ben", "mc"}


def looks_like_name(text: str) -> bool:
    """A name of a person above a message: one to four words that start with a capital letter (or a phone number, or "~ Sam" as WhatsApp writes a person who is not in your contacts), no sentence marks, and not a word
    people send alone ("Ok", "Thanks")."""
    t = text.strip()
    if len(t.lstrip("~ ")) < 2 or len(t) > 32: return False
    if _PHONE.match(t): return True
    if not _NAME.match(t) or t[-1] in ".!?,;:": return False
    ws = t.lstrip("~ ").split()
    if not ws: return False
    if len(ws) == 1 and fold(ws[0]) in _STOP: return False
    for w in ws:
        if w[0].isupper() or w[0].isdigit(): continue
        if fold(w) in _PARTICLES: continue
        return False
    return not all(fold(w) in _STOP for w in ws)


_PIN_W = r"(?:pinned|przypiet\w*|fijad\w*|epingl\w*|angeheftet\w*|fixiert\w*|fixad\w*|fissat\w*|закреплен\w*|закріплен\w*)"
_MSG_W = r"(?:messages?|mensajes?|wiadomosc\w*|nachricht\w*|mensagem|mensagens|messaggio|сообщение|повідомлення)"
_PINNED = re.compile(rf"^(?:{_MSG_W}\s+)?{_PIN_W}\b")
_PINNED_LABEL = re.compile(rf"^(?:{_MSG_W}\s+)?{_PIN_W}(?:\s+{_MSG_W})?\s*:?$")


def is_pinned(text: str) -> bool:
    """The bar of a pinned message under the header of a chat ("Pinned: Meeting at 10", "Pinned message: Dinner at 8", the same in other languages): the app talking about a message, not a message that was sent here."""
    return bool(_PINNED.match(fold(text).strip()))


def is_pinned_label(text: str) -> bool:
    """The label of that bar with no message in it ("Pinned message"): the message itself stands in the next line."""
    return bool(_PINNED_LABEL.match(fold(text).strip()))


GENERIC_TITLES = {fold(w) for w in """messages message back edit info details call video chats chat inbox search whatsapp telegram signal messenger instagram contact contacts group today yesterday online offline typing facetime audio
mute more settings done cancel new""".split()}


def is_generic_title(text: str) -> bool:
    """A word of the app's own header ("Messages", "Back", "Info"), not the name of a person."""
    return fold(text).strip(" .:") in GENERIC_TITLES


def letter_count(text: str) -> int:
    """How many letters of the alphabets this app reads (Latin, Cyrillic, Greek) a text has. An icon that the reader took for a symbol, a number or a Chinese letter has none."""
    return sum(1 for c in text if c.isalpha() and ord(c) < 0x0590)


def is_symbol_junk(text: str) -> bool:
    """A line made of symbols and numbers only that has at least one symbol ("<12", "<四", ":", "+", "•"): what the reader makes of a back arrow with a count, three dots, a plus. Digits alone are not junk (a message can be "42"),
    and "<3" written without a space is a heart that somebody sent."""
    t = text.strip()
    if not t or letter_count(t) or (t == "<3") or time_of(t) is not None: return False
    if sum(1 for c in t if c.isalpha()) >= 2: return False                                       # two letters of another alphabet (Chinese, Arabic) are a word, not an icon
    return any(not c.isalnum() and not c.isspace() for c in t)


_TITLE_END = ".?!…,;:"


def looks_like_title(text: str) -> bool:
    """The name at the top of a chat: a person ("Marcus", "+48 600 123 456"), or a group ("Project team", "Family"): one to four words, the first with a capital letter, no mark of a sentence at the end."""
    t = text.strip(); ws = t.split()
    if not 1 <= len(ws) <= 4 or len(t) > 32 or t[-1] in _TITLE_END: return False
    return looks_like_name(t) or bool(ws[0][:1].isupper() and letter_count(t) >= 2 and not any(w.isdigit() and len(w) > 4 for w in ws))


_NETWORK = re.compile(r"(?:\b[345]G\b|\bLTE\b|wi-?fi|\d{1,3}\s?%)", re.I)


def is_status_junk(text: str) -> bool:
    """The network, the battery and the signal of a phone, written in one line with a sign or two the reader added ("•ll 87%", "5G ıll 100%", "all")."""
    t = text.strip()
    return len(t) <= 16 and bool(_NETWORK.search(t)) and not re.search(r"[^\W\d_]{5,}", t)


# ---- letters that look alike: what the reader gets wrong without knowing it -----------------------------------------------------------------------------------------------------------------------------
# Apple's reader says "1.00" for a line with a small L where a capital I should be ("l've", "lt is") and for an accent that was lost, because in most fonts the two letters are the same sign. These checks do not
# say that a line IS wrong, only that it holds something that a reader of letters cannot be sure about, so the line says "Check this". They look at one line at a time, in any language, and keep nothing.

_GLUED = "am|was|will|would|have|had|can|could|think|know|want|need|forgot|love|miss|said|did|do|just|really|mean|guess|hope|promise|swear|thought|feel|see|saw|get|got|like|may|might|must|should|never|always|also|still|only|even|wish|wonder|agree|believe|understand|remember|hate|don't|didn't|can't|won't|wouldn't|couldn't|shouldn't|haven't|hadn't|wasn't"
_I_FORMS = re.compile(rf"(?<![\w'’])l['’](?:ve|m|ll|d)\b|(?:^|(?<=\s))l[tfsn](?=[\s.,!?'’]|$)|(?<=[A-Za-z])I(?=[a-z])|(?:^|(?<=\s))I(?:{_GLUED})\b")           # the last one: "Iforgot", the space after the I was lost
_I_WORD = re.compile(r"(?:^|(?<=\s))[Il|]{2,3}(?=[\s.,!?]|$)")                 # "Il", "ll", "l|" as a word ("II" and "III" are numbers of a king or a war)
_DIGIT_IN_WORD = re.compile(r"(?<=[A-Za-z])\d+(?=[A-Za-z])")                  # g00d, Th0mas, he11o (but not H2O: capitals on both sides)
_ZERO_FOR_O = re.compile(r"(?:^|(?<=\s))0(?=[A-Za-z]{1,6}(?:\s|[.,!?]|$))")  # 0k, 0kay
_LETTER_IN_NUMBER = re.compile(r"(?<=\d)[OolI](?=\d)")                        # 2O24, 1l:30
_RN_FOR_M = re.compile(r"(?:^|(?<=\s))rn(?=[a-z]{2})")                         # rnessage, rnorning
# The commonest words as the reader garbles them ("h" read as "b" or "li", "m" as "rn", "w" as "vv"): none of these is a word, and "tor" before a pronoun or an article is "for" (the reader said 1.00 for "tor you").
_GARBLES = re.compile(r"(?<![\w'’])(?:tbe|tne|tlie|tliat|tbat|wliat|wbat|wlien|wben|wbich|wliich|tliis|tbis|tliere|tbere|tliey|tbey|yonr|aucl|anrl|rny|rne|sorne|tirne|sarne|corne|rnore|rnuch|rnay|rnake|rnean|norne|horne|narne)(?![\w'’])|(?<![\w'’])tor (?=(?:you|me|him|her|us|them|it|the|a|an|my|your|his|our|this|that|now|all)\b)", re.I)


def _digits_in_word(text: str) -> bool:
    for m in _DIGIT_IN_WORD.finditer(text):
        before, after = text[m.start() - 1], text[m.end()]
        if not (before.isupper() and after.isupper()): return True
    return False


def _unbalanced(text: str) -> bool:
    """A bracket or a quote that was opened and not closed (or the other way round) in a line that is one message: the edge of a bubble, a corner or a cut line read as a sign."""
    t = re.sub(r"[:;=][\-']?[()\[\]]+|(?<![()\[\]])[()\[\]]+[\-']?[:;=]", "", text)     # :) :( ;-) :)) are faces, not brackets (the second part starts at the first bracket of a run only: from every bracket of a run of 80,000 it took half a minute)
    t = re.sub(r"(?:(?<=\s)|^)(?:\d{1,2}|[A-Za-z])\)", "", t)                          # 1) a) at the start of a point of a list
    for o, c in (("(", ")"), ("[", "]"), ("{", "}"), ("“", "”"), ("«", "»")):
        if t.count(o) != t.count(c): return True
    if t.count('"') % 2: return True
    return bool(re.fullmatch(r"\([^()]{3,}\)[.!?]?", t.strip()))                 # the whole line in one pair of brackets: the two rounded ends of a bubble


_CAPITAL_AFTER_I = re.compile(r"(?:^|\s)I [A-Z][a-z]{2,}\b")


def _capital_after_i(text: str) -> bool:
    """"I Will": a word that has a capital after the word "I" in the middle of a sentence (a small l read as a capital letter). Not in a line that is written in Title Case, where every word has one."""
    if not _CAPITAL_AFTER_I.search(text): return False
    return any(w[:1].islower() and len(w) >= 3 for w in text.split())


def _alone_l(text: str) -> bool:
    """A small L standing alone between words is a capital I the reader got wrong (but "5 l" is five litres)."""
    ws = text.split()
    return any(w == "l" and not (i and re.fullmatch(r"[\d.,]+", ws[i - 1])) for i, w in enumerate(ws))


def misread(text: str) -> bool:
    """True when the line holds a sign of a letter that was read as another that looks like it: a small L for a capital I ("l've", "lt", "PIease"), digits or an O among letters ("g00d", "0k", "2O24"), "rn" for "m" at the
    start of a word, or a bracket or a quote that is not closed. Never "True" for a normal line of words. Only the first TEXT_MAX characters are read (a message is never longer)."""
    t = text.strip()[:TEXT_MAX]
    if not t: return False
    if any(any(c in "l|" for c in m.group()) for m in _I_WORD.finditer(t)): return True
    return bool(_I_FORMS.search(t) or _digits_in_word(t) or _ZERO_FOR_O.search(t) or _LETTER_IN_NUMBER.search(t) or _RN_FOR_M.search(t) or _GARBLES.search(t) or _alone_l(t) or _capital_after_i(t) or _unbalanced(t))


def small_first_letter(texts: list[str]) -> list[bool]:
    """For the messages of a chat: True for a message that starts with a small letter when nearly all the others start with a capital (at least five messages, four in five of them with a capital). The word "I" that was
    lost or read as a small l ("forgot" for "I forgot", "lust" for "I just"), or the second half of a bubble that was cut in two, start like that. A chat that is written in small letters is left alone."""
    first = [t.lstrip("~\"“‘'([ ")[:1] for t in texts]
    cased = [c for c in first if c.isalpha() and (c.isupper() or c.islower())]
    if len(cased) < 5 or sum(1 for c in cased if c.isupper()) < 0.8 * len(cased): return [False] * len(texts)
    return [c.islower() for c in first]


_HEADER_DATE = r"(?:(?:today|yesterday|heute|gestern|dzisiaj|wczoraj|hoy|ayer|hier|hoje|ontem|oggi|ieri|сегодня|вчера|сьогодні|вчора)\s+(?:(?:at|um|o|a|à|в|о|о godz\.?|godz\.?)\s*)?)?"
_HEADER = re.compile(rf"^(?P<name>[^\W\d_][^\n]{{0,34}}?)[\s·•|—–\-,(\[]+(?P<when>{_HEADER_DATE}\d{{1,2}}[:.]\d{{2}}(?::\d{{2}})?(?:\s?[ap]\.?m\.?)?)\s*(?:[)\]]\s*)?$", re.I)          # (a blank is taken by exactly one part of the pattern: with \s* beside [\s...]+ beside \s* the search on a run of blanks took the cube of its length)


_ENGLISH_DAYS = {"mon", "tue", "tues", "wed", "weds", "thu", "thur", "thurs", "fri", "sat", "sun"}


def is_stamp(text: str) -> bool:
    """A time, or a day and a time, standing alone ("9:13 AM", "Today at 9:13 AM", "Mon 9:16 AM", "12/03/2024 09:16"): what follows the name of a sender in Slack, Discord, Teams and Google Chat. A short word that is a
    weekday in one language and a name in another ("Sam at 5:30") is not a day here."""
    t = text.strip()
    if time_of(t) is not None: return True
    lab = parse_label(t)
    if not lab or lab.get("time") is None: return False
    if lab.get("rel") or lab.get("strong"): return True
    first = fold(t.split()[0].strip(".,")) if t.split() else ""
    return lab.get("wd") is not None and (first in WEEKDAY_FULL or first in _ENGLISH_DAYS)


SHORT_DAYS: ContextVar["frozenset | None"] = ContextVar("ptb_short_days", default=None)          # the short weekdays that are days on these pages (None: all of them, as outside a picture); any other short weekday after a name is part of the name ("Li Sun", "Phạm Thu"). Set by `ocr_layout.build`


def short_days(texts: list[str]) -> frozenset:
    """The short English weekdays that are days on this set of lines. "Mon" after a name and before a time is a day when three different senders have it there (a Slack page of one day), or when one sender is seen
    with it and also without it or with another day ("Priya 9:16 AM", "Priya Mon 9:20 AM"). When it is always the same word after the same one or two names ("Kim Sun 14:05", "Li Sun 14:05", and "Ewa 14:05" without
    a day), it is the end of a name: the old reader kept it, and a sender called Kim who is also called Kim Sun is two people. Nothing is a day when we cannot tell, and then the name keeps its last word."""
    heads: dict[str, set[str]] = {}; seen: dict[str, set[str]] = {}           # day word -> senders that have it; sender -> the day words (or "") she is seen with
    for t in texts:
        ws = t.strip().split()
        if len(ws) < 2 or len(t) > LINE_MAX: continue
        hit = False
        for k in (2, 3, 4):
            if len(ws) <= k: continue
            first = fold(ws[-k].strip(".,")); head = " ".join(ws[:-k]).strip(" -–—·•|,:([")
            if head and first in _ENGLISH_DAYS and time_of(" ".join(ws[-k + 1:])) is not None and looks_like_name(head):
                heads.setdefault(first, set()).add(fold(head)); seen.setdefault(fold(head), set()).add(first); hit = True; break
        if not hit:
            m = _HEADER.match(t.strip())
            if m and looks_like_name(m["name"].strip(" -–—·•|,:([")): seen.setdefault(fold(m["name"].strip(" -–—·•|,:([")), set()).add("")
    out = set()
    for w, hs in heads.items():
        if len(hs) >= 3 or any(len(seen[h]) >= 2 for h in hs): out.add(w)
    return frozenset(out)


def split_header(text: str) -> tuple[str, str] | None:
    """("Marek Nowak", "10:42 AM") for "Marek Nowak  10:42 AM" or "Marek Nowak, today at 10:42" or "Marek Nowak Mon 10:42 AM"; None when the line is not a name followed by a time."""
    t = text.strip()
    if len(t) > LINE_MAX: return None                                                         # a header is a name (35 characters at most) and a day and a time
    ws = t.split()
    for k in range(min(6, len(ws) - 1), 1, -1):                                               # a day written as a weekday, a month or a number in front of the time: the longest end of the line that is a day and a time
        tail = " ".join(ws[-k:]); head = " ".join(ws[:-k]).strip(" -–—·•|,:([")
        if head and is_stamp(tail) and not time_of(tail) and looks_like_name(head):
            first = fold(ws[-k].strip(".,")); days = SHORT_DAYS.get()
            if first in _ENGLISH_DAYS and days is not None and first not in days: continue          # "Li Sun 10:04 AM": the word is part of her name
            return head, tail
    m = _HEADER.match(t)
    if m:
        name = m["name"].strip(" -–—·•|,:([")
        if looks_like_name(name): return name, m["when"].strip()
    return None


_PREFIX = re.compile(r"^(?P<name>[^\W\d_][\w'’.\-]*(?: [^\W\d_][\w'’.\-]*){0,2}):\s+(?P<text>\S.*)$")


def split_prefix(text: str) -> tuple[str, str] | None:
    """("Ewa", "hello") for "Ewa: hello" (a chat written as a transcript)."""
    m = _PREFIX.match(text.strip())
    if not m or not looks_like_name(m["name"]): return None
    return m["name"].strip(), m["text"].strip()


def suspicious(text: str) -> bool:
    """Text that looks misread: mostly symbols, or a long run of one odd character, or Unicode replacement marks. (Used only to say "check this".)"""
    t = text.strip()
    if not t: return True
    if "�" in t: return True
    letters = sum(1 for c in t if c.isalpha()); digits = sum(1 for c in t if c.isdigit())
    if len(t) >= 4 and letters + digits < 0.45 * len(t.replace(" ", "")): return True
    if re.search(r"(?<![\w|])\|(?=\w)|(?<=\w)\|(?![\w|])", t): return True                 # a bar stuck to a letter is a letter the reader got wrong ("I", "l")
    if re.search(r"\d{1,2}\s?[-:.]\s?\d{2}\s?(?:[vVwWyY]{1,3}|[✓✔√]{1,3}|//|\\\\)$|\d{1,2}:\d{2}\s?[mM]$", t): return True           # the time and the two ticks of the bubble were left in the words ("10:43w", "10-41w")
    return bool(re.search(r"([^\w\s.,!?'\"-])\1{3,}", t))
