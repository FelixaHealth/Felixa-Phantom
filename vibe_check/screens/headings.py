"""Names that are headings, not people. No engine, no network, nothing kept, and never a word of the file in an answer.

Why this exists: a recipe, a changelog, meeting minutes, a shopping list, a CV, a log or a piece of code is made of "Label: text" lines, and the chat reader took every label for a person ("Recipe", "Serves",
"Method", "INFO", "def f(x)" ...). `verdict` looks at the NAMES and at the SHAPE of such a file, and at whether anybody in it is talking to somebody:

  a conversation has a few people who each write several times, or a few lines in which the names are real names and the texts are said to someone (questions, greetings, thanks, "ok");
  a document has names that are words of a document ("Ingredients", "Clause 1", "Verse 1"), of code ("def main(x)") or of a log ("INFO"), or many different "names" that each write once, and texts that are
  values, steps or sentences about a thing, not said to anyone.

It answers "yes" (clearly a document: the upload is refused), "maybe" (it could be: the upload is read and the page says so) or "" (nothing speaks against a chat). Everything here counts words and shapes.
A line "Name: text" in a chat that has dates and times is a person, so for such a chat (`dated=True`) only the one thing no person is called is looked for: the levels of a log (INFO, WARN, ERROR ...).

Every rule stands on more than one sign, so a real chat is not refused for one odd name: people called "Mom", "Coach", "Note" or "Tip" are too few, or write too often, or talk to each other, to be flagged. A file
in which people are talking to each other (many questions, greetings, thanks and the like) is at most a "maybe", whatever the names are. Nothing here holds a word of the file."""
from __future__ import annotations
import re
from collections import Counter
from typing import Iterable, Sequence

MIN_NAMES = 4                 # the shape of a document needs this many different names
CLEAR_NAMES = 5               # this many names that each write once, with nobody talking, is clearly a list
FEW = 2                       # "writes once or twice"
NEARLY_ALL = 0.75             # the share of the names that write once or twice
TOP_MAX = 3                   # and nobody who is not a heading writes more often than this
NAMES_STRONG, NAMES_SOME = 0.7, 0.4          # the share of the names that are words of a document, of code or of a log
VALUES_ALMOST = 0.9           # the share of the texts that are values
ONCE_NEARLY_ALL = 0.8         # the share of the names that write exactly once
DATA_SOME = 0.3               # the share of the texts that are only a number or an amount
DATA_MOST = 0.8               # "nearly all texts are bare values": the share of the texts that are only a number or an amount
FIELDS_MAX = 8                # a list of records with this many fields or fewer is judged by the order of its names
ROUND_SHARE = 0.6             # a round of fields holds at least this share of the fields (a record may skip a field)
TEXT_LOOK = 400               # only the first characters of a text are looked at (a text can be a whole line of megabytes)
TALK_FEW, TALK_SOME, TALK_MOST = 0.25, 0.3, 0.5     # the share of the texts that are said to someone: "almost nobody", "a good part" and "most of it"

LABELS = frozenset("""
recipe recipes serves serving servings yield prep preparation cook cooking bake baking time total ingredients ingredient method methods directions instructions steps step tip tips hint hints note notes
warning warnings caution todo fixme summary overview description details detail difficulty calories nutrition oven temperature marinade topping filling dressing sauce garnish
name first last surname title subject from to cc bcc date day week month year email mail phone tel telephone mobile cell fax address street city state country zip postcode website web url link links
skills skill experience education languages language hobbies hobby interests references objective profile certifications awards publications projects employment history qualifications availability linkedin github
added fixed changed removed deprecated security improved updated update breaking features feature bugs bug version build release status new feat fix docs chore refactor style test tests perf revert
priority owner assignee reporter due agenda attendees attendee present absent apologies decision decisions action actions item items minutes meeting topic topics discussion chair secretary business next
result results conclusion introduction background purpose scope goal goals problem solution cause effect example examples source sources reference category categories tags tag type size price cost quantity qty
amount tax vat discount balance account id number code location venue place remarks remark comment comments
question questions answer answers verse chorus bridge intro outro refrain hook interlude solo stanza poem lyrics artist album composer
clause article section paragraph schedule appendix annex exhibit party parties term terms definitions definition
table seat row column line page chapter figure fig round brand model author editor publisher isbn doi pages volume edition journal sku
flight airline departure arrival gate terminal booking confirmation hotel destination origin passenger checkin check-in checkout check-out
invoice customer-id unit subtotal payment
cpu ram memory storage display battery weight dimensions color colour material warranty ports connectivity processor screen resolution capacity power voltage
age gender sex dob allergies medication diagnosis symptoms blood pressure pulse height
port path key value env enabled debug level timestamp pid thread message msg
user-agent accept content-type content-length connection cookie referer authorization server license licence keywords homepage repository main scripts dependencies
breakfast lunch dinner snack dessert
what when where who why how which
re fwd ps nb fyi eta tldr edit important reminder remember also
guild channel category exported participants export
improvements fixes issues known changes enhancements
option options plan phase stage tier task tasks milestone sprint ticket issue born died occupation spouse children home away score referee
work personal contact information additional professional technical
pass fail skip passed failed skipped success failure
done pending open closed doing blocked wip
mon tue tues wed thu thur thurs fri sat sun monday tuesday wednesday thursday friday saturday sunday
jan feb mar apr jun jul aug sep sept oct nov dec
january february march april may june july august september october november december
fecha nombre asunto nota notas ingredientes preparación preparacion tiempo porciones
datum betreff zutaten zubereitung anmerkung hinweis uhrzeit ort thema
objet remarque remarques nom lieu résumé conseil ingrédients préparation
""".split())

# More words of the same kind (wave 3): the fields of an invite, a trip, a list of pros and cons, a record, a form, in the languages most used here. They only decide that a "name" is a heading; one of them alone never
# refuses a chat (see `verdict`), and a person called like one of them is still a person when she writes often.
LABELS = LABELS | frozenset("""
q event events rsvp bring dresscode dress-code theme gift gifts prize prizes entry admission doors begins ends finish kickoff duration fee fees
depart departs departing arrive arrives arriving seat seats train bus platform route stops pickup pick-up dropoff drop-off return deposit insurance luggage baggage boarding
parking wifi wi-fi password ssid pros cons verdict rating exit rules menu drinks starter main side dessert
make mileage engine gearbox fuel habitat diet planet moons radius genre runtime department salary grade dose frequency sets reps
distance elevation length region vintage grape ticker close high low population capital currency continent area founded width depth room rooms floor
producto precio cantidad descripción descripcion nombre dirección direccion teléfono telefono evento cuando cuándo donde dónde lugar hora trae confirma consejos entrada plato postre
produkt preis menge beschreibung adresse telefon dauer portionen treffpunkt abfahrt ankunft rückkehr rueckkehr mitbringen zeit vorspeise hauptgang nachtisch tipp tipps
produit prix quantité quantite description adresse téléphone durée duree portions cuisson conseils heure
prodotto prezzo quantità quantita descrizione indirizzo telefono durata porzioni ingredienti preparazione procedimento consigli dove quando
cena ilość ilosc opis adres czas miejsce godzina wstęp wstep składniki skladniki przygotowanie uwagi
produto preço preco quantidade descrição descricao modo preparo dicas local
prijs aantal beschrijving telefoon duur ingrediënten ingredienten bereiding plaats
ingredienser tillagning pris tid plats beskrivning
množství popis datum čas místo suroviny postup
""".split())

PERSON_MONTHS = frozenset("jan jun may mar april june july august".split())          # of those, the ones people are really called ("Jan" in Poland, Germany, the Netherlands and the Czech Republic; "Mar" in Spain; "Jun" in Korea): a person when the name stands alone at the start of a line

NAME_WORDS = frozenset("jan mar may jun jul aug sep sept oct nov dec apr april june july august".split())          # months that are also first names ("Jan", "Jun", "Mar", "May", "June"): a heading in a calendar, but one person in a group does not make a file a list

LEVELS = frozenset("info warn warning error err debug trace fatal critical crit notice severe verbose alert emerg emergency panic".split())       # the levels of a log: no person is called that

_FILLER = frozenset("of and the for to in on at a an by per with or".split())       # words that may sit inside a heading ("Date of birth", "Next meeting and notes")
_PARTICLES = frozenset("de del della di da dos das do du la le el los las des zu zur van von der den ten ter bin ibn al y e of the and jr sr ii iii".split())      # lower-case parts of family names
_WORD = re.compile(r"[^\W\d_]+(?:[-'’][^\W\d_]+)*")
_VERSION = re.compile(r"(?i)v?\d{1,6}(?:\.\d{1,6}){1,3}(?:[-+][\w.]{1,40})?")

# a text that is said to someone: a question or an exclamation, a picture symbol, or a word of talking ("hi", "thanks", "ok", "lol", "can you")
_SIGNS = re.compile(r"[?!…¡¿]|\.\.|[☀-➿⬀-⯿\U0001F000-\U0001FAFF]")
_TALK = re.compile(r"(?i)\b(?:hi|hello|hey|hiya|hola|ciao|salut|hallo|thanks|thank you|thank|thx|please|pls|plz|ok|okay|yeah|yep|yup|nope|sorry|lol|lmao|haha|hehe|omg|gg|wp|brb|btw|bye|goodbye|cheers|congrats|dear|"
                   r"gracias|vale|danke|bitte|merci|grazie|good (?:morning|night|luck|evening)|me too|i'm|i'll|i've|i'd|let's|(?:can|could|will|would|do|did|are) you|see you)\b")
# the small words of a person's talk: "I", "you", "we", "my" ... (they also stand in song lyrics and minutes, so they do not count as talking, but a text with one is not a bare value)
_PRONOUN = re.compile(r"(?i)\b(?:i|you|you're|your|we|me|my|us|our|im)\b")
_UNITS = frozenset("""minutes minute mins min hours hour hrs hr h seconds sec secs days day weeks week months month years year kg g mg lb lbs oz ml l cl dl cm mm m km mi pcs pc x cups cup tsp tbsp pm am
usd eur gbp cad""".split())
_CODE_FIRST = frozenset("def class if elif for while except with switch case catch function func fn async lambda return import public private protected static void struct enum interface namespace package using".split())
_CODE_ALONE = frozenset("else try finally default do begin end".split())
_CODE_CHARS = re.compile(r"==|=>|->|<-|::|&&|\|\||\+=|-=|\$\(|\$\{|[{};]")
_CODE_CALL = re.compile(r"[^\W_]\(.*\)\s*$")                       # main(argv), f(x): a name directly followed by a bracket (a person's name has a space before it: "Agent (Sarah)")
_CODE_START = ("$", "#", "//", "/*", "--", "*/")


_UNIT_N = re.compile(r"(?i)unit\s+(?:\d+|[a-z])")


def label_like(name: str) -> bool:
    """A name that is made of words of a document: "Ingredients", "Next meeting", "Prep time", "Verse 1", "Clause 3", "v1.4.0". A number or a word like "of" does not count against it. A contact called "Dan plumber"
    or "Speaker 1" is a name."""
    n = name.strip()
    if _VERSION.fullmatch(n): return True
    if _UNIT_N.fullmatch(n): return False          # "Unit 4" and "Unit B" are names in a dispatch channel; the bare word "Unit" (a field of a price list) is still a heading
    core = [w for w in (x.casefold() for x in _WORD.findall(n)) if w not in _FILLER]
    big = [w for w in core if len(w) > 1]          # a single letter after a word of a document is like a number ("Option B", "Plan C"); a single letter alone is a name unless it is "Q"
    return bool(core) and all(w in LABELS for w in (big or core))


def level_like(name: str) -> bool:
    """The level of a log line: INFO, WARN, WARNING, ERROR, DEBUG, TRACE, FATAL ..."""
    return name.strip().casefold() in LEVELS


def code_like(name: str) -> bool:
    """A name that is a line of code: "def main(argv)", "class Greeter", "else", "if x == 1", "main(x)", "$ ls". A contact called "Agent (Sarah)" is not."""
    n = name.strip()
    if not n: return False
    words = n.split(); first = words[0].casefold().rstrip("(")
    if len(words) == 1 and first in _CODE_ALONE: return True
    if first in _CODE_FIRST and len(words) >= 2: return True
    if n.startswith(_CODE_START) or _CODE_CHARS.search(n) or _CODE_CALL.search(n): return True
    return False


LEAD_INS = frozenset("ps p.s. nb n.b. fyi btw eta tldr edit re fwd also important remember".split())          # words that open a line of a message ("PS: bring a coat"), never the name of a person who writes a few lines
LEAD_IN_LINES = 8                                                                                                      # a person called "PS" would write a lot; a note that opens a line comes a few times


def lead_in(name: str) -> bool:
    """A word that opens a note inside a message, or a word of code or of a log: such a name has to come at least LEAD_IN_LINES times to be a person (a "PS:" line that comes a few times is lines of messages)."""
    n = name.strip()
    return n.casefold() in LEAD_INS or kind(n) in ("code", "level")


def kind(name: str) -> str:
    """"level", "code", "label" or "" (an ordinary name)."""
    return "level" if level_like(name) else "code" if code_like(name) else "label" if label_like(name) else ""


def talking(text: str) -> bool:
    """Said to someone: a question, an exclamation, a picture symbol, a greeting, thanks, "ok", "lol", "can you" ..."""
    return bool(_SIGNS.search(text) or _TALK.search(text))


def hard_sign(text: str) -> bool:
    """A question, an exclamation, an ellipsis or a picture symbol: nobody writes one into a list of values."""
    return bool(_SIGNS.search(text))


def value_like(text: str) -> bool:
    """A text that is a value, not something said to someone: short, no question or exclamation, no picture symbol, no word of talking ("hi", "thanks", "ok", "lol") and none of the small words of a person's
    talk ("I", "you", "we", "my"). Whether it ends with a full stop does not matter: a document is made of sentences too."""
    t = text.strip(); words = t.split()
    return bool(t) and len(words) <= 12 and not talking(t) and not _PRONOUN.search(t)


def data_like(text: str) -> bool:
    """Only a number or an amount: "2", "$3.50", "10 minutes", "12 March", "555 0100"."""
    t = text.strip()
    if len(t) > 30 or not re.search(r"\d", t): return False
    return sum(1 for w in _WORD.findall(t) if w.casefold() not in _UNITS) <= 1


def person_like(name: str, lower_style: bool = False, label_cast: bool = False) -> bool:
    """Could this name, used only once in a file, be a person? One to three words (up to five with a part like "van" or "de"), every word starting with a capital letter (or a letter without capitals, or a digit or picture; "van", "de" and the like may be
    small), none a word of a document, of code or of a log, and not the end of a sentence. With `lower_style` (the people who write often are all written in small letters, like the nicknames of a game or
    an IRC channel) a single word in small letters is a person too. With `label_cast` (some of the people who write often are themselves called by a word of a document, "Note" and "Tip") a word of a
    document is a person too; a word of code or of a log never is. Up to five words with a part like "van" or "de" ("Jan van der Berg", "Maria de los Angeles Garcia"), and initials with full stops ("J.R.", "T.J.") are names."""
    n = name.strip()
    if not n or n[-1] in "!?,;" or n.casefold() in LEAD_INS or kind(n) in ("code", "level") or (kind(n) and not label_cast and n.casefold() not in PERSON_MONTHS): return False
    if n[-1] == "." and not _ends_like_initials(n): return False          # the end of a sentence, but not "J.R." or "Anna K."
    words = n.split()
    if len(words) > 5 or (len(words) > 3 and not any(w.casefold() in _PARTICLES for w in words[1:])): return False          # three words, or up to five with a small part of a family name in them ("Jan van der Berg"); a longer title-cased line is a heading, and `could_be_person` still counts it
    if words[0].casefold() in _ODD_FIRST and not (label_cast and words[0].casefold() in LABELS): return False
    for w in words:
        if w[0] in "([" or w.casefold() in _PARTICLES: continue                         # "Ann (work)", "[Team] Rogue", "van", "de"
        if w == w.lower() and w != w.upper() and not (lower_style and len(words) == 1): return False          # a word in small letters ("gym", "with"); "xX_Rosa_Xx" and "iPhone" are handles, and a name in a script without capitals ("李雷") is a name
    return True


# a word that opens a line of talk, not a person's name: "Dear Ann: ...", "Hi all: ...", "See below: ..."
_NOT_A_NAME = frozenset("dear hi hello hey thanks thank regards cheers sincerely see please sorry ok okay yes no maybe and but so or if then because here there this that these those the a an as".split())
# and the words that open a note ("Note: ...", "Tip: ...", "PS: ..."): not a name either, unless the people of the chat are called like that (see `person_like`)
_ODD_FIRST = _NOT_A_NAME | frozenset("re fwd also btw ps nb note notes tip tips edit update reminder remember".split())


def opens_a_line(name: str) -> bool:
    """Does the name start with a word that opens a line of talk or a note ("Dear", "Thanks", "Note", "PS")? Then it is no name unless the people of the chat are called like that."""
    words = name.split()
    return bool(words) and words[0].casefold() in _ODD_FIRST


_INITIALS = re.compile(r"(?:[^\W\d_]\.){1,4}")          # "J.R.", "T.J.", "K."
_TITLES = frozenset("dr mr mrs ms mx prof jr sr st".split())


def _ends_like_initials(name: str) -> bool:
    """A name that ends with a full stop because its last word is initials ("J.R.", "Anna K.", "Smith, J.") or a title after another word ("Mr Jones Jr.")."""
    words = name.split()
    return bool(words) and name.endswith(".") and (bool(_INITIALS.fullmatch(words[-1])) or (len(words) > 1 and words[-1].casefold().rstrip(".") in _TITLES))


def _code_marks(name: str) -> bool:
    """The marks of a line of code ("==", "{", "main(x)", "$ ls", "// note"), not just a first word that code also uses ("If Lee", "Class Rep", "For Sale")."""
    return name.startswith(_CODE_START) or bool(_CODE_CHARS.search(name)) or bool(_CODE_CALL.search(name))


def _cap(word: str) -> bool:
    """A word that starts with a capital letter, or has no capitals at all (a script without them, a digit, a bracket tag), or is a small part of a family name ("van", "de")."""
    if word[:1] in ("(", "[") or word.casefold() in _PARTICLES: return True
    c = next((ch for ch in word if ch.isalpha()), "")
    return not c or not c.islower()


def could_be_person(name: str) -> bool:
    """Might a line that starts with this name, kept inside the message before it, have been a person? Not the end of a sentence (but "J.R." and "Anna K." are names), not code. One or two words are enough;
    three to five words must each start with a capital letter ("Maria de los Angeles Garcia"). A word that opens a line of talk or a note ("The", "An", "So", "Hi", "Yes") only counts when every word after it is
    capitalised too ("The Boss", "An Nguyen", "Hi Jun"; not "The plan", "As you said", "Here is the plan"). The level of a log ("Info", "Trace") counts too: it can be a nick. It decides what is counted and said."""
    n = name.strip(); words = n.split()
    if not n or len(words) > 5 or _code_marks(n) or n[-1] in "!?,;": return False
    if n[-1] == "." and not _ends_like_initials(n): return False
    if words[0].casefold() in _NOT_A_NAME: return len(words) >= 2 and all(_cap(w) for w in words[1:])
    return len(words) <= 2 or all(_cap(w) for w in words)


# the "names" of the lines of a list that ONE person posted inside a message ("Event: ...", "When: ...", "Bring: ..."): words of a document, of code or of a log
LIST_SHARE = 0.6              # at least this share of a run of lines must have such a "name" ...
LIST_SHARE_LONG = 0.6         # ... or the same share for a run of this length (four lines or more; wave 3 took half, which swallowed an ordinary name that stood between two list words: 7 in 100 people lost where one name in five is a list word, 3 in 100 with 0.6)
LIST_LONG = 4


# common words that head a line of a list (shopping, a camping kit, a budget, the care of a pet, directions): only used to tell a list posted inside a message from people who answer one after the other. They are
# first names, as far as that could be kept apart; a word that is also a common first name ("Rose", "Ginger", "Basil", "Sugar", "Pepper") is left out. A run needs most of its names to be such words.
LIST_WORDS = frozenset("""
eggs egg butter bread milk flour salt rice pasta cheese ham bacon apples apple bananas banana oranges lemons tomatoes potatoes onions carrots beans chicken beef pork fish tuna cereal yogurt cream coffee tea juice
wine beer soda snacks chips fruit vegetables meat oil vinegar sauce soup salad cake pie
tent stove torch lantern blanket towel towels soap shampoo toothbrush charger cable battery keys boxes van truck elevator lift stairs ladder tools paint bucket bags bag
food walk walks meds vet dairy gluten nuts allergies
rent bills transport fuel fun savings groceries utilities phone internet
start end begin turn park left right straight dress code time place
host hosts guest guests cast studio publisher employee student teacher director occasion items prices hours dial-in dialin breed available pets condition reason band helpers game players dish heat trail meet boots passport photo photos interview destination chores cleaning
ceremony reception resort lodging lift pass rental cakes cookies shots light book books chapters week day days weekend morning evening night afternoon noon
who's whos what's whats invite invitation guests plus-one plusone parking transport train flight hotel booking reservation tickets ticket seat table tables
item list lists plan plans idea ideas goal goals task tasks need needs want wants buy got have bought sold sell price offer offers deal deals
horario cuando donde costo coste contacto tema aula curso profesor asunto destino salida llegada vuelo equipaje reserva habitación habitacion desayuno comida
ort kosten anmeldung kontakt thema uhrzeit preis ziel gepäck gepaeck zimmer frühstück fruehstueck bitte wann wo
tarif sujet départ depart arrivée arrivee bagages chambre petit-déjeuner apporter quand où
quando dove partenza arrivo bagaglio camera colazione portare
temat wyjazd przyjazd bagaż bagaz pokój pokoj śniadanie sniadanie zabrać zabrac kiedy gdzie
partida chegada bagagem quarto levar quando onde
cake candles music photos cleanup decorations decor drinks snacks dress games playlist gifts catering budget invitations
route stops tolls driver passengers luggage bags seats departure arrival return ticket booking booked reservation reservations checkout lodging camping camp sleeping
allergies allergy medication meds doctor nurse ward bed visiting bedtime meals diet symptoms dosage appointment appointments clinic pharmacy insurance
course courses teacher teachers room credits assignment assignments due exam exams lecture lectures lab sample samples result results tech supervisor meeting meetings agenda minutes deadline deadlines
rent bills quiet guests laundry bins cleaning chores keys deposit landlord tenant lease utilities wifi internet electricity gas water heating
order orders item items issue issues wanted needed price prices stock card cash sells selling stall opens closes hours open closed delivery shipping pickup returns refund
carrier tracking weight sender receiver parcel package postcode zip
server mode rules voice team teams role roles map maps level rank ranked clan guild raid loot
match matches kickoff venue referee score pitch kit fixture fixtures league
dish makes serves oven bake heat ingredients garnish topping portions
sofa chairs furniture books clothes toys tools bikes bike bikes
route pace distance meet ride halfway coffee helmets lights
show season episode episodes streaming tv movie film cinema screen
topic topics level length spots entry fee prizes medals distance start finish water
proof reference references source sources link links notes note summary details info information contact contacts email phone mobile address
subject send audience draft publish review approve approved pending
fuel mileage insurance tax tyres tires service warranty
ceremony reception banquet bride groom bridesmaids best-man vows rings flowers photographer dj
sender recipient attachment attachments cc bcc
hotel flight flights train trains bus buses taxi uber
paint brush brushes ladder
network remote format dogs cats plants garden soil reward lost found leaves
""".split())


def _core(name: str) -> list[str]:
    return [w for w in (x.casefold() for x in _WORD.findall(name)) if w not in _FILLER]


# People in a role ("Driver: En route", "Nurse: Patient stable", "Security: Gate closed", "Host: Mina"). Their names are words of lists too, but a line "Driver: ..." under "Dispatcher: ..." is far more often a person who answers
# than a line of a list, and a speaker lost inside the message above is worse than a heading that stays a person (wave 3 lost 26 speakers in 40 role chats). So these words never count as the headings of a list (`fieldish`).
# The plural is a field ("Guests: 12", "Teams: eight"), the singular is a person.
ROLE_WORDS = frozenset("""driver nurse doctor host guest owner tenant landlord security supervisor referee team teacher student director employee tech sender receiver recipient carrier pilot captain coach photographer dj
chef waiter cashier patient pharmacist porter medic dispatcher engineer mechanic agent customer client manager""".split())


_ENUM = frozenset("option options choice day week month step plan phase stage round part point rule line section table row item question clause article verse chapter page room slide exercise task".split())


def is_role(name: str) -> bool:
    """A person in a role: every word of the name is one of `ROLE_WORDS`."""
    core = _core(name.strip())
    return bool(core) and all(w in ROLE_WORDS for w in core)


def fieldish(name: str) -> bool:
    """Is this "name" the heading of a field? A word of a document, of code or of a log (`kind`), or only common words of a list ("Eggs", "Dress code"). A word with a number or a letter after it ("Unit 4",
    "Guard 2", "Ward B", "Team A") is a heading only when the word counts things in a list ("Option B", "Day 2", "Step 3", "Room 1"): "Unit 4" is a name in a dispatch channel. A person in a role ("Driver",
    "Nurse", "Security", "Host": `ROLE_WORDS`) is not a heading: the person answers."""
    if is_role(name): return False          # ("Driver", "Nurse", "Host": a person in a role answers, see ROLE_WORDS)
    return listish(name)


def listish(name: str) -> bool:
    """The same as `fieldish`, and a person in a role ("Owner" in "Project: Atlas / Owner: Dana / Status: open") counts too: such a name never POSTS a list, it is a line of a record."""
    n = name.strip(); words = n.split()
    if n.casefold() in NAME_WORDS: return False          # ("Jan" is a person as often as a month)
    if len(words) == 2 and (words[1].isdigit() or len(words[1]) == 1) and words[0].casefold() not in _ENUM: return False
    core = _core(n)
    return bool(kind(n)) or (bool(core) and all(w in LABELS or w in LIST_WORDS or len(w) == 1 for w in core) and any(len(w) > 1 for w in core))


def list_text(text: str) -> bool:
    """A text that can be a line of a list: short, and not said to anyone (no question, no exclamation, no greeting, no thanks, no "ok")."""
    return len(text.split()) <= 12 and not talking(text)


_REPLIES = frozenset("""in out maybe noted yes yep yeah yup no nope nah ok okay k sure same fine great done here late agreed absolutely definitely perhaps depends thanks thx cool nice good""".split())


def reply_like(text: str) -> bool:
    """One of the small words that answer an invite or a question ("In", "Maybe", "Noted", "Yes", "OK")."""
    return re.sub(r"[^\w\s]", "", text.strip()).casefold().strip() in _REPLIES


def field_value(text: str) -> bool:
    """Could this text be the value of a field of a list ("Pine Gate", "14 km", "grey scarf", "Hall-Guest"), and not the answer of a person who replies ("In", "Maybe", "Noted", "I am in", "Count me in too")? A value is
    short and not said to anyone (`value_like`: no pronoun, no greeting) and is not one of the small words that answer an invite."""
    return value_like(text) and not reply_like(text)


def conversation(text: str) -> bool:
    """Is somebody talking to somebody here: a question, an exclamation, a greeting, thanks, a pronoun ("I am in", "Count me in") or a small word that answers ("In", "Maybe", "Noted")? A file of names and plain values has none."""
    return talking(text) or bool(_PRONOUN.search(text)) or reply_like(text)


def list_run(names: Sequence[str]) -> bool:
    """Do these "names", on lines directly one under the other, read as the lines of ONE list posted inside a message (an invite, a wifi note, a list of pros and cons) and not as different people? Two lines or more,
    and most of the names are headings ("When", "Where", "Password", "Pros"; half of four or more). Different people who answer one after the other ("Ben: Chips", "Cara: Drinks"; "Alex: 2", "Bo: 3") are not a list: nobody could tell a
    name from a heading there but by the word, and a poll of numbers in a group chat has to be read."""
    n = len(names); flags = [fieldish(x) for x in names]; hits = sum(flags)
    hits += sum(1 for i in range(1, n - 1) if not flags[i] and is_role(names[i]) and flags[i - 1] and flags[i + 1])          # a role between two headings is a field of the list too ("Teacher" in "Subject / Teacher / Room")
    return n >= 2 and hits >= (LIST_SHARE_LONG if n >= LIST_LONG else LIST_SHARE) * n


def prompt_and_answers(texts: Sequence[str]) -> bool:
    """One longer text (a question or an instruction) and many one-word or two-word answers that repeat: a poll in a group chat ("Pick a day" / "Saturday" / "Sunday" / "Saturday" ...)."""
    if len(texts) < 4: return False
    words = [len(t.split()) for t in texts]
    top = max(range(len(texts)), key=words.__getitem__)
    if words[top] < 4: return False
    others = [t.strip().casefold() for i, t in enumerate(texts) if i != top]
    return sum(1 for t in others if len(t.split()) <= 2) >= 0.8 * len(others) and len(set(others)) <= 0.6 * len(others)


_PAIRS = frozenset(frozenset(p.split()) for p in ("q a", "question answer", "frage antwort", "pregunta respuesta", "pytanie odpowiedź", "domanda risposta", "term definition", "word meaning", "key value"))          # the two headings of flashcards


def fixed_order(names: Sequence[str]) -> bool:
    """Do the names come in one fixed order, round after round (Product, Price, Stock, Product, Price, Stock ...)? That is a list of records, not a talk. At least three different names and two rounds; a round
    may skip a field (ROUND_SHARE of the fields is enough), the last round may be cut short."""
    k = len(set(names))
    if k < 3 or len(names) < 2 * k - 1: return False
    pos: dict[str, int] = {}
    for n in names: pos.setdefault(n, len(pos))
    rounds: list[list[str]] = []; cur: list[str] = []
    for n in names:
        if cur and pos[n] <= pos[cur[-1]]: rounds.append(cur); cur = []
        cur.append(n)
    rounds.append(cur)
    return len(rounds) >= 2 and all(len(r) >= ROUND_SHARE * k for r in rounds[:-1])


CODED_SHARE = 0.6             # at least this share of the names are codes or plain words ("Rule 3", "BA117", "GK", "gato")


_CODE_NAME = re.compile(r"[^\W\d_]{1,20} \d{1,4}[A-Za-z]?|[A-Z]{2,3} ?\d{2,4}")          # "Rule 3", "Track 12", "Match 4", "BA117", "SK 431"


def _coded_name(name: str) -> bool:
    """A name that no person is called: a word and a number ("Rule 3", "Track 2"), a flight or part code ("BA117"), or two to four capitals ("GK", "RB", "LHR"). (A nickname with digits, "ann22", or in small letters,
    "ann", is a person: measured, a group of such nicknames is refused 300 of 300 times if they count.)"""
    n = name.strip()
    return bool(_CODE_NAME.fullmatch(n)) or (2 <= len(n) <= 4 and n.isalpha() and n.isupper())


def verdict(entries: Iterable[tuple[str, "str | Sequence[str]"]], *, dated: bool = False) -> str:
    """`entries` holds one (name, text) for every line or block that starts with a name (the text may be a list: the lines under a name on its own line, which are NOT joined). Returns "yes", "maybe" or "".
    `dated`: every line has a date and a time, so a name is a person unless it is the level of a log.
    Names alone: every name is the level of a log (INFO, WARN ...): "yes". Three or more different names of which 70 percent or more are words of a document, of code or of a log: "yes", however often one
      comes back and whatever the texts are (a changelog has many "Fixed:" lines; minutes have four "Action:" lines) - unless most of the texts are said to someone: then "maybe", and nothing when one of the
      names writes three times or more. Two such names (or one that comes three times or more), nobody talking: "yes". "Q" and "A", "Question" and "Answer" ... are the two headings of flashcards: "maybe" at least.
    Shape (4 names or more; a name that is a heading and comes back counts as one name; nobody who is not a heading writes more than TOP_MAX times; nearly all names write once or twice):
      names that each write once (at most twice), nobody talking, 5 names or more (or 4 when there is not one question, greeting or thanks in the file): "yes" ONLY when at least one name is a word of a
      document, of code or of a log, or nearly all texts are only numbers or amounts; else "maybe" (real groups of short, plain facts - an incident channel, notices of a building - look like this, and a
      warning costs less than a refusal); a question or an exclamation anywhere, or more than a quarter of the texts said to someone, makes it "maybe" at most; one longer text with many short answers that
      repeat, from names that are not headings, is a poll in a group chat (8 people who answer "7", "7:30", "8"): nothing speaks against it; a good part of the texts (30 percent) said to someone: nothing
      speaks against a chat; names that are headings in part, or texts that are all values or all numbers, or nearly all names write once: "maybe".
    Few names (3 to 8), nobody talking, and each comes once (3 or 4 names: a short README, a recipe with three headings) or they come in one fixed order, round after round (the fields of a list of
      records: Make, Mileage, Engine, Make, Mileage, Engine ...): "maybe", whatever the names are."""
    rows: list[tuple[str, list[str]]] = []
    for n, t in entries:
        n = n.strip()
        if n: rows.append((n, [t[:TEXT_LOOK]] if isinstance(t, str) else [x[:TEXT_LOOK] for x in t]))
    if not rows: return ""
    counts: Counter = Counter(n.casefold() for n, _ in rows)
    k = len(counts)
    first: dict[str, str] = {}
    for n, _ in rows: first.setdefault(n.casefold(), n)
    kinds = {key: kind(first[key]) for key in counts}
    if "q" in kinds and "a" in kinds: kinds["q"] = kinds["a"] = "label"          # flashcards: "Q: ..." and "A: ..."
    levels = sum(1 for v in kinds.values() if v == "level")
    if levels == k and (k >= 2 or len(rows) >= 3): return "yes"          # no person is called INFO, WARN and ERROR (and a file of three lines or more that all say INFO is a log too)
    if dated: return ""                                     # a name on a line with a date and a time is a person
    texts = [x for _, ts in rows for x in ts if x.strip()]
    if not texts: return ""
    docish = {key for key, v in kinds.items() if v}
    w = len(docish) / k
    talk = sum(1 for x in texts if talking(x)) / len(texts)
    hard = any(hard_sign(x) for x in texts)
    data = sum(1 for x in texts if data_like(x)) / len(texts)
    if k >= 3 and w >= NAMES_STRONG:
        if talk < TALK_MOST: return "yes"
        return "" if max(counts.values()) >= 3 else "maybe"          # most of it is talk: somebody who writes often is a person, whatever she is called
    if k == 1 and w == 1.0 and len(rows) >= 3 and talk < TALK_FEW and not hard: return "yes"          # one heading that comes again and again ("Name: Ann", "Name: Ben", "Name: Cara")
    if k == 2 and frozenset(counts) in _PAIRS and len(rows) >= 4: return "maybe"          # flashcards and a Q and A transcript: read with the warning, as the old reader did (this has to come before the rule below, which would refuse them)
    if k == 2 and w == 1.0 and talk < TALK_FEW and not hard: return "yes"
    if w == 0 and prompt_and_answers(texts): return ""                        # nobody is called like a heading, one asks and many answer in a word: a poll in a group chat
    nobody = talk < TALK_FEW and not hard
    eff = {key: (1 if key in docish else c) for key, c in counts.items()}          # a heading that comes back counts as one name
    shape = k >= MIN_NAMES and max(eff.values()) <= TOP_MAX and sum(1 for c in eff.values() if c <= FEW) >= NEARLY_ALL * k
    if shape:
        once = sum(1 for c in eff.values() if c <= 1) / k
        if nobody and max(eff.values()) <= FEW and ((k >= CLEAR_NAMES and once >= ONCE_NEARLY_ALL) or (k == MIN_NAMES and once == 1.0 and talk == 0)) and not prompt_and_answers(texts):
            coded = sum(1 for key in counts if _coded_name(first[key])) >= CODED_SHARE * k
            return "yes" if (docish - NAME_WORDS or data >= DATA_MOST or coded) else "maybe"          # clearly a list only when a name is a heading (not a month that is also a first name) or the texts are bare values; else it may be a group of people who each write once
        if talk < TALK_SOME:                                  # (a good part of it said to someone: nothing speaks against a chat)
            values = sum(1 for x in texts if value_like(x)) / len(texts)
            if w >= NAMES_SOME or data >= DATA_SOME or values >= VALUES_ALMOST or once >= ONCE_NEARLY_ALL: return "maybe"
    if 3 <= k <= FIELDS_MAX and nobody and ((k <= MIN_NAMES and all(c == 1 for c in counts.values())) or fixed_order([n.casefold() for n, _ in rows])): return "maybe"
    return ""
