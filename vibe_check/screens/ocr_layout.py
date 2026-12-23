"""From boxes of text on screenshots to a chat. Pure Python: it gets the lines the text reader found (`{text, confidence, x, y, w, h}`, fractions of the page, origin at the top left) and rebuilds the messages.
No Vision, no image, no model, no network; tests feed it recorded boxes. No text is logged.

What it does, in order (each step is one function):
  0. a photo of a screen that is turned a few degrees (2 to 12) is put straight first (`tilt_angle`, `deskew`, `frame_screen`: the boxes the reader gives for a turned line are taller and shifted, so edges, gaps and sides
     would all be wrong), and the page is made the size of the screen in the photo; the boxes that go back to the page for the check screen are not changed;
  1. one page at a time, take away what is not the chat: the phone's status bar (also in a photo of a screen that is turned a few degrees, `tilt_slope`, and on a phone held on its side) and the header bar under it
     (looked at row by row from the top, never "the top 13 percent of the picture": a line with a time stamp, a bubble on a side or a sentence is never header, and a short line that may be the name of the chat, or the bar
     of a pinned message, is kept, marked and said), the box you type in ("iMessage", "Type a message") with the icons in it, the keyboard, "Delivered", "Read 10:42", "Seen", "Typing...", a side list of other chats
     on a wide screenshot, icons the reader took for letters, the letter in the avatar of a person;
  2. date labels ("Today 5:58 PM", "12 March 2024", "Mon 12 Mar") and the times inside or next to bubbles are noted and kept for the messages they belong to; a column of names or times at the left of the text
     (a transcript written as a table) labels the rows;
  3. lines are grouped into BUBBLES by the gap between them (small inside a bubble, bigger between two bubbles) and by their left edge; a time or two ticks at the end of a bubble belong to it;
  4. the pictures are read in the order the person gave. When one picture repeats the last lines of the one before (a scrolled screenshot), the repeated lines are removed (fuzzy match, a misread letter is fine),
     and a bubble that goes on across two pictures is one message;
  5. the SIDE of each bubble comes from where it sits (the centre of its text against the middle between the left and right edges of the chat; the edges themselves decide when a bubble is wide). A page in which
     everything is on the left (Slack, Teams, a transcript) has no sides: the names (above the messages, in a column at the left, or in "Marek Nowak  10:42 AM" and "Ewa: hello" lines) say who wrote what, and the first person
     is put on the left and the second on the right. In a group chat the small name above a bubble on the left (inside the bubble, or outside it: `join_names`) is the speaker; a name that is carried over from the bubble
     before, or that two readings of the same name spell in two ways (`merge_close_names`), is a guess and says "check this". A page of columns of text is not a chat: it is said so and its sides stay unknown;
     the short replies on the right ("Ok") are right aligned and do not make columns (`right_aligned`). In a list of names and times (Slack, Discord, Teams) the name and the time of a header may be two boxes on one row:
     they are put together first (`header_pairs`, `join_header_rows`), and a message that has no header of its own goes on with the person before it as a guess ("check this"). Such a list is also known when only
     one header in four or five stands over a run of one person's messages (Slack and Discord as they really look: `grouped_list`), and the letter or the edge of an avatar that the reader joined to a header is taken
     away first (`trim_avatar_letters`). Centred lines of the app ("You created
     this group") are left out only when every line is centred or the words are those of a notice (`drop_notices`), and the notes say how many lines went (`notice_note`);
  6. every message gets a confidence (its worst line) and a flag "check this" when that is low or the text looks misread (`ocr_text.suspicious`), holds a letter that looks like another (`ocr_text.misread`: a small L for a
     capital I, a zero for an O, "rn" for "m", a bracket not closed), or starts with a small letter in a chat of capitals. The reader says 1.00 for such lines, so the confidence alone says nothing about them.
     The line boxes stay with the message (`boxes`) for the check screen.

The answer is a draft: {"messages": [{n, side: left|right|unknown, who: str|None, text, t: None|"YYYY-MM-DDTHH:MM:SS"|"HH:MM", confidence, check, page, boxes}], "summary": {...}, "suggested_names": {left, right}}.
`summary.chat_like` says whether there is any sign of a conversation (see `chat_like`: a report, a table, columns, or one side only with the look of a document is `False`, at any number of messages; so is a short page of
one side with nothing of a chat app in it when its lines stand as the lines of a page of text and not with the room of bubbles round them, `spaced_as_text`; headings that a menu has are not names). The title of the
header is proposed as the name of the left person only when the pictures show a chat app (`chat_evidence`). Then the person names the sides and checks the text; nothing is assessed here."""
from __future__ import annotations
import difflib, math, re, statistics, unicodedata
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime

from . import headings as H, ocr_text as T

CHECK_BELOW = 0.6               # a message whose worst line is under this confidence is flagged "check this"
STATUS_BAND = 0.06              # top of a phone screenshot: the clock, the network, the battery (a share of the height of an ordinary phone picture; see STATUS_W for a taller one)
HEADER_RUN = 0.19               # centred short lines above the first real line, down to here, are a title (a share of the height of an ordinary phone picture; see HEADER_RUN_W)
# A phone screenshot is as wide as a phone, however tall it is: a long scrolled screenshot (750 x 5200) has the same status bar and the same header as one screen (750 x 1600). So the top of a picture is measured in
# widths, never in a share of the height (6 percent of a picture that is 5200 high is 312 pixels, the whole first screen of messages). The numbers below equal the old shares on a normal phone (height = 2.16 widths).
STATUS_W = 0.15                 # the status bar is never taller than this many widths (an iPhone: 0.12, an Android: 0.07)
TILT_MIN = 0.045                # a picture is turned when the left edges of its bubbles drift this much sideways for every step down (2.6 degrees: a picture turned by 1 or 2 degrees is read as it is); the slope is used up to TILT_MAX (11 degrees)
TILT_MAX = 0.2
STATUS_CLOCK_W = 0.10           # a clock alone (no network, no battery read) is a status bar when it is this near the top (an iPhone: 0.07, an Android: 0.06, a picture turned a little: 0.09)
HEADER_ZONE_W = 0.30            # the header bar ends at most this many widths under the status bar (an iPhone: 0.12 to 0.16, an Android: 0.16)
HEADER_RUN_W = 0.41             # centred short lines above the first real line, down to this many widths from the top, are a title
PIN_ZONE_W = 0.62                # the bar of a pinned message stands this many short sides under the status bar at most (under a header that is taller than usual)
HEADER_ROWS = 3                 # the header of a chat is a name, a small line under it and at most one more line: never more rows than this are taken for it
GAP_DEFAULT = 0.6               # a gap between two lines of more than this many line heights starts a new bubble (when the page does not show a better value)
OVERLAP_MAX = 60                # the most lines compared when looking for a repeated stretch between two pictures
SHORT_LINE = 8                  # a line with fewer letters and digits than this proves nothing about which stretch of two pictures is the same ("Ok", "Thanks", "See you" are said again and again)
SIDE_ZONE = 0.06                # a bubble whose centre is closer to the middle than this share of the chat width is "in the middle": its edges decide
MAX_MESSAGE_CHARS = 4000
MIN_BLOCKS_FOR_KIND = 6         # a page with fewer bubbles takes the kind of layout of the other pages
LABELS_MIN = 6                  # this many different "names" or more, nearly all used once, are headings and not people (see labels_not_people)
LABELS_ONCE = 0.8
VERDICT_MIN = 6                 # fewer messages than this are too few to say that the pages are not a chat (see chat_like)


@dataclass(eq=False)
class Ln:
    """One line of text in the units of its page (pixels)."""
    text: str; conf: float; x0: float; x1: float; y0: float; y1: float; page: int; W: int; H: int; nx: float; ny: float; nw: float; nh: float
    role: str = "text"                   # text | time | label | rowlabel | gone
    why: str = ""
    time: tuple | None = None
    label: dict | None = None
    block: "Block | None" = None
    dup: bool = False
    doubt: bool = False                  # kept although it may not be a message (a short line at the top that may be the name of the chat): its message says "check this"

    @property
    def h(self) -> float: return self.y1 - self.y0
    @property
    def cx(self) -> float: return (self.x0 + self.x1) / 2
    @property
    def cy(self) -> float: return (self.y0 + self.y1) / 2


@dataclass(eq=False)
class Block:
    """A bubble (or a message of a list): lines one under the other, and the times that belong to it."""
    page: int; lines: list[Ln]; sats: list[Ln] = field(default_factory=list); side: str = "unknown"; head: Ln | None = None
    parent: "Block | None" = None        # a bubble that goes on from the picture before
    nL: float = 0.0; nR: float = 0.0
    guess: bool = False                  # the side was taken from the block next to it (see adopt_sides)
    slack: float = 1.0                   # 1.25 on a picture that was turned back (`deskew`): the heights of its lines are right to within a fifth, so a name is "smaller than the words" more easily

    @property
    def x0(self) -> float: return statistics.median(l.x0 for l in self.lines)
    @property
    def L(self) -> float: return min(l.x0 for l in self.lines)
    @property
    def R(self) -> float: return max(l.x1 for l in self.lines)
    @property
    def RS(self) -> float: return max([l.x1 for l in self.lines] + [s.x1 for s in self.sats])                  # with the time that sits inside a bubble (WhatsApp): its right edge is where the bubble ends
    @property
    def top(self) -> float: return min(l.y0 for l in self.lines)
    @property
    def bottom(self) -> float: return max(l.y1 for l in self.lines)


@dataclass(eq=False)
class Page:
    n: int; W: int; H: int; lines: list[Ln]; med: float = 0.0; pdf: bool = False                                          # pdf: the page of a PDF, not a picture (the notes say "page" for it)
    status_bar: bool = False; status_floor: float = 0.0; chevron: bool = False; keyboard: bool = False; titles: list[str] = field(default_factory=list); blocks: list[Block] = field(default_factory=list); labels: list[Ln] = field(default_factory=list)
    rowlabels: dict = field(default_factory=dict); kind: str = "bubbles"                 # kind: bubbles | one_column | table | columns
    narrow: bool = False                                                                    # the bubbles end well before the right edge (a phone chat), so a column on the left is one person, not a document
    bubble_time: bool = False                                                               # this page writes a time inside or at the end of most bubbles
    dropped: Counter = field(default_factory=Counter); gap: float = GAP_DEFAULT
    pane_left: float = 0.0                                                                  # where the chat starts (the right edge of a list of other chats at the left of a computer window)
    notes: list[str] = field(default_factory=list)                                          # plain sentences about this page for the person (a line that was kept or left out at the top, ...)
    tilt: float = 0.0                                                                       # degrees by which the picture was turned back (a photo of a screen, see `deskew`); 0.0 for a picture that stands straight
    title_at: list[tuple[str, float]] = field(default_factory=list)                          # the titles of the header and where they stood (the middle of the line, in widths of the page), so that the next pictures of a scrolled chat can find them again (`repeat_headers`)

    @property
    def pw(self) -> float: return max(1.0, self.W - self.pane_left)                          # the width of the chat
    @property
    def mid(self) -> float: return self.pane_left + self.pw / 2                              # the middle of the chat


# ---- 1. one page: what is not the chat ---------------------------------------------------------------------------------------------------------------------------------------------------

def read_page(raw: dict, number: int) -> Page:
    W, H = max(1, int(raw.get("width") or 1000)), max(1, int(raw.get("height") or 1000)); out: list[Ln] = []
    given = [" ".join(str(l.get("text", "")).split()) for l in raw.get("lines") or []]
    fix = 0.0 < T.cyrillic_share(" ".join(given)) <= 0.12                                           # a page of Latin letters with a few Cyrillic look-alikes: the reader was wrong about those words
    for l, t in zip(raw.get("lines") or [], given):
        if not t: continue
        if fix: t = T.latin_alike(t)
        x, y, w, h = (float(l.get(k) or 0.0) for k in ("x", "y", "w", "h"))
        out.append(Ln(t, float(l.get("confidence", 1.0)), x * W, (x + w) * W, y * H, (y + h) * H, number, W, H, x, y, w, h))
    out.sort(key=lambda l: (l.y0, l.x0))
    pg = Page(number, W, H, out, pdf=bool(raw.get("pdf")))
    hs = sorted(l.h for l in out if len(l.text) >= 6) or sorted(l.h for l in out)
    pg.med = hs[len(hs) // 2] if hs else 0.0
    return pg


def _drop(pg: Page, l: Ln, why: str) -> None:
    l.role, l.why = "gone", why; pg.dropped[why] += 1


def _live(pg: Page, *roles: str) -> list[Ln]:
    return [l for l in pg.lines if l.role in (roles or ("text",))]


def _rows(lines: list[Ln], tol: float) -> list[list[Ln]]:
    rows: list[list[Ln]] = []
    for l in sorted(lines, key=lambda l: l.cy):
        if rows and abs(rows[-1][-1].cy - l.cy) <= tol: rows[-1].append(l)
        else: rows.append([l])
    return rows


def _emoji_like(t: str) -> bool:
    return all(unicodedata.category(c) in ("So", "Sk", "Mn", "Cf") or c in " ️‍" for c in t)


def _edge_slope(pts: list[tuple[float, float]], W: int, H: int) -> float:
    """The slope (sideways steps for one step down) of the line along which the most of these edges (y, x) lie, when that is a slanting line and clearly more of them lie on it than on any straight one; else 0.0."""
    pts = sorted(pts)[:60]; tol = 0.012 * W
    if len(pts) < 6: return 0.0
    xs = [x for _y, x in pts]; cs = xs + [(a + b) / 2 for i, a in enumerate(xs) for b in xs[i + 1:] if abs(a - b) <= 2 * tol]
    straight = max(sum(1 for x in xs if abs(x - c) <= tol) for c in cs)                              # the most edges that lie on one straight (upright) line
    best, slope = 0, 0.0
    for i, (y1, x1) in enumerate(pts):
        for y2, x2 in pts[i + 1:]:
            if y2 - y1 < 0.08 * H: continue
            b = (x2 - x1) / (y2 - y1)
            if not TILT_MIN <= abs(b) <= TILT_MAX: continue
            fit = [(y, x) for y, x in pts if abs(x - (x1 + b * (y - y1))) <= tol]
            if len(fit) > best and fit[-1][0] - fit[0][0] >= 0.3 * H: best, slope = len(fit), b
    return slope if best >= 5 and best >= 0.6 * len(pts) and best >= 1.6 * straight else 0.0


def tilt_slope(pg: Page) -> float:
    """How much a picture is turned (a photo of a screen): how far the left edges of the lines at the left drift sideways for every step down, when most of them lie on one slanting line. 0.0 when the edges stand straight, as in a screenshot, or when there are too few lines to tell. The size of the slope is returned, not its sign."""
    W, H = pg.W, pg.H
    return abs(_edge_slope([(l.cy, l.x0) for l in _live(pg) if len(l.text) >= 6 and l.x0 <= 0.3 * W], W, H))      # the lines of the bubbles on the left start at one place (the lines of a bubble on the right do not: they end where the words end)


# ---- a photo of a screen that is turned: put it straight before anything else is decided --------------------------------------------------------------------------------------------------------------
# The reader gives every line as an upright box. For a line that is turned the box holds the line by its corners, so it is taller than the line (by its width times the sine of the angle) and the left edges of the
# bubbles drift sideways as the picture goes down. Everything after this step looks at edges, gaps and sides, so a photo turned by 3 degrees read as columns of text and lost bubbles. The angle is the one at which
# the left edges and the right edges of the lines stand most nearly in the same places (`tilt_angle`); each line is then turned back about the middle of the picture (`deskew`). Only the boxes are turned: the
# boxes that go back to the page for the check screen stay as the reader gave them.

DESKEW_MIN = 2.0                # degrees: a picture that is turned less than this is read as it is (the layout copes with it)
DESKEW_MAX = 12.0               # the most it looks for
DESKEW_GAIN = 1.25              # the lines must stand this much better in line after turning back than before (a straight picture gains 1.0 to 1.2 from noise, a drawn photo turned 3 to 8 degrees 1.35 to 3.3)
DESKEW_LINES = 6                # fewer lines than this cannot tell; with 6 or 7 the gain must be a little larger (1.35 and 1.3)
DESKEW_SAMPLE = 100             # the angle is looked for with at most this many lines (spread over the page), so that a page of thousands of lines is as quick as one of thirty


def _upright(l: Ln, th: float, px: float, py: float) -> tuple[float, float, float, float]:
    """(x of the middle, y of the middle, width, height) of a line of a picture that is turned by `th` radians (counter-clockwise; the pivot is (px, py)), as that line stands in the picture turned back. The box of a
    turned line is W' = w cos + h sin wide and H' = w sin + h cos high, so the line itself is (W' cos - H' sin) / cos 2th wide and (H' cos - W' sin) / cos 2th high; it is never taller than its box."""
    c, s = math.cos(th), math.sin(th); sa = abs(s); den = c * c - sa * sa; wb, hb = l.x1 - l.x0, l.y1 - l.y0
    w = max(0.3 * wb, (wb * c - hb * sa) / den) if den > 0.2 else wb
    h = min(hb, max(0.3 * hb, (hb * c - wb * sa) / den)) if den > 0.2 else hb
    a, b = l.cx - px, l.cy - py
    return px + a * c - b * s, py + a * s + b * c, w, h


def _in_line(vals: list[float], bw: float) -> int:
    """How many pairs of these numbers are at most `bw` apart (a number with itself counts): large when many of them are the same edge."""
    vals = sorted(vals); j = 0; tot = 0
    for i, v in enumerate(vals):
        while v - vals[j] > bw: j += 1
        tot += i - j + 1
    return tot


def tilt_angle(pg: Page) -> float:
    """The angle in degrees (counter-clockwise when positive) by which a picture is turned, from 0.0 when it stands straight or when nothing can be said. The angle is the one at which the left edges and the right
    edges of the lines of the page stand in the most places that are the same (the left edges of the bubbles on the left, the right edges of the times and ticks on the right, the left edges of a list or a document).
    A turned picture lines up much better when it is turned back; a straight one does not. Measured on drawn pictures only: of 276 photos turned 2 to 8 degrees the angle was found to within 1 degree in 272 and never
    wrong (4 gave 0.0); of 715 straight pictures none was turned."""
    lines = [l for l in pg.lines if l.conf >= 0.3 and len(l.text) >= 2]
    if len(lines) < DESKEW_LINES: return 0.0
    if len(lines) > DESKEW_SAMPLE: step = len(lines) / DESKEW_SAMPLE; lines = [lines[int(i * step)] for i in range(DESKEW_SAMPLE)]
    px, py = pg.W / 2, pg.H / 2; bw = max(5.0, 0.004 * pg.W)

    def edges(th: float) -> int:
        ups = [_upright(l, th, px, py) for l in lines]
        return _in_line([x - w / 2 for x, _y, w, _h in ups], bw) + _in_line([x + w / 2 for x, _y, w, _h in ups], bw)
    base = edges(0.0); best, top = 0.0, base
    for k in range(-int(DESKEW_MAX * 2), int(DESKEW_MAX * 2) + 1):
        if k == 0: continue
        n = edges(math.radians(k * 0.5))
        if n > top: best, top = k * 0.5, n
    if best == 0.0 or abs(best) < DESKEW_MIN - 0.5: return 0.0
    for d in range(-5, 6):                                                                           # a finer look around the best
        n = edges(math.radians(best + d * 0.1))
        if n > top: best, top = best + d * 0.1, n
    gain = {6: 1.35, 7: 1.3}.get(len(lines), DESKEW_GAIN)
    return best if abs(best) >= DESKEW_MIN and top >= gain * base else 0.0


def deskew(pg: Page) -> float:
    """Turns the lines of a photo of a screen back by the angle it is turned (see `tilt_angle`): the boxes (`x0`, `x1`, `y0`, `y1`) become those of the picture standing straight; the fractions that the check screen draws
    (`nx`, `ny`, `nw`, `nh`) stay as they were. Returns the angle in degrees (0.0 when the picture stands straight, and then nothing is changed)."""
    ang = tilt_angle(pg)
    if not ang: return 0.0
    th = math.radians(ang); px, py = pg.W / 2, pg.H / 2; ups = [(l,) + _upright(l, th, px, py) for l in pg.lines]
    body = sorted(h for l, _x, _y, _w, h in ups if len(l.text) >= 6); hb = body[len(body) // 2] if body else sorted(h for _l, _x, _y, _w, h in ups)[len(ups) // 2]
    for l, cx, cy, w, h in ups:                                                                      # the width and the middle of a line come out right; its height does not (it is wrong by 15 percent either way): a line of the size of the words is made 0.8 to 1.2 of the height of the words
        if 0.55 * hb <= h <= 1.35 * hb: h = min(1.2 * hb, max(0.8 * hb, 1.05 * h))
        l.x0, l.x1, l.y0, l.y1 = cx - w / 2, cx + w / 2, cy - h / 2, cy + h / 2
    pg.lines.sort(key=lambda l: (l.y0, l.x0)); pg.tilt = ang; frame_screen(pg)
    hs = sorted(l.h for l in pg.lines if len(l.text) >= 6) or sorted(l.h for l in pg.lines); pg.med = hs[len(hs) // 2] if hs else 0.0
    return ang


SCREEN_SHARE = 0.85             # a photo whose text takes less than this share of the width has a desk or a wall at its sides: the page is the screen, not the picture
SCREEN_EDGE = 0.03              # the text of a screen stands this far (a share of the screen's width) from its side edges: a left bubble 0.033, a right bubble 0.036, the clock 0.06 to 0.1
SCREEN_TEXT = 0.94              # ... so the text of a chat screen takes about this share of the width
SCREEN_TOP = 0.035              # the clock of the status bar stands this far under the top edge of the screen (a share of its width: an iPhone 0.04, an Android 0.03)
SCREEN_BOTTOM = 0.10            # the box you type in ends this far above the bottom edge


def frame_screen(pg: Page) -> None:
    """A photo of a screen has the desk around it: the text stands in the middle of a picture that is a good deal wider and taller. Everything that is measured in widths and heights (where a right bubble ends, how far a
    name stands from the edge, where the status bar and the header are, where the middle is) is meant for the screen. So the page is made the size of the screen, as far as the text shows it (the text takes 0.94 of the
    width of a screen), and the lines are moved to its top left corner. Only the boxes are changed; the fractions that go back to the page (`nx` ...) stay. Nothing is done when the text takes most of the picture."""
    lines = [l for l in pg.lines if l.conf >= 0.3]
    if len(lines) < DESKEW_LINES: return
    cl, cr = min(l.x0 for l in lines), max(l.x1 for l in lines); mid = pg.W / 2
    if cr - cl >= SCREEN_SHARE * pg.W or cr - cl < 0.2 * pg.W: return
    edge = 0.02 * (cr - cl); both = sum(1 for l in lines if l.x0 <= cl + edge) >= 3 and sum(1 for l in lines if l.x1 >= cr - edge) >= 3          # at least three lines start at the left edge of the text and three end at its right edge: the text reaches both sides of the screen, so the middle of the screen is the middle of the text (a screen that is not in the middle of the photo: V3-P2)
    if both: mid = (cl + cr) / 2
    w = max(cr - cl, 2 * max(mid - cl, cr - mid)) / SCREEN_TEXT; xl = mid - w / 2; yt = min(l.y0 for l in lines) - SCREEN_TOP * w; yb = max(l.y1 for l in lines) + SCREEN_BOTTOM * w     # the width of the screen (the screen is in the middle of the photo, and its text reaches about to its edges at the side where the text goes farthest), and where its corners are
    width, height = max(1, int(round(w))), max(1, int(round(yb - yt)))
    for l in pg.lines: l.x0 -= xl; l.x1 -= xl; l.y0 -= yt; l.y1 -= yt; l.W = width; l.H = height
    pg.W, pg.H = width, height


def strip_chrome(pg: Page) -> None:
    """Takes the lines that are not the chat out of the page (they stay in `pg.lines` with `role == "gone"` and a reason)."""
    W, H, med = pg.W, pg.H, pg.med or 1.0; tall = H >= 1.35 * W
    for l in pg.lines:                                                                              # icons and avatars the reader took for letters
        t = l.text
        if not any(c.isalnum() for c in t):
            plain = bool(re.fullmatch(r"[?!.…:;)(\-+*#@&/\\<>^~|'\"`]{1,3}", t)) or _emoji_like(t)
            if len(t) <= 3 and (l.conf < 0.6 or l.h > 1.6 * med or not plain): _drop(pg, l, "icon")
        elif len(t) <= 2 and l.h > 1.7 * med and not t.isdigit(): _drop(pg, l, "icon")
    cols = sorted(l.x0 for l in _live(pg) if len(l.text) >= 6 and l.x0 <= 0.35 * W)                       # the avatar of a person who writes in a group: a circle with one or two capitals ("M", "JK") at the left of the bubble, on the row of its words
    if len(cols) >= 3:
        col = cols[len(cols) // 2]
        for l in _live(pg):
            t = l.text.strip()
            if 1 <= len(t) <= 3 and t.isalpha() and t.isupper() and l.x1 <= 0.2 * W and l.x0 <= col - 0.03 * min(W, H) and any(u is not l and len(u.text) >= 2 and T.time_of(u.text) is None and u.x0 >= l.x1 - 0.01 * W and u.y0 - 0.5 * med <= l.cy <= u.y1 + 0.5 * med for u in _live(pg)): _drop(pg, l, "icon")
    keys = [l for l in _live(pg) if l.cy > 0.4 * H and (T.is_key(l.text) or T.is_key_row_text(l.text))]                  # the keyboard: rows of single keys in the lower half
    if keys:
        kh = statistics.median(l.h for l in keys); rows = [r for r in _rows(keys, 0.6 * kh) if len(r) >= 4 or any(T.is_key_row_text(l.text) for l in r)]
        words = any(T.fold(l.text) in ("space", "return", "123", "abc", "spacja") for l in keys)
        if len(rows) >= 2 or (rows and (words or max(len(r) for r in rows) >= 8)):
            cut = min(l.y0 for r in rows for l in r) - 1.6 * kh; pg.keyboard = True
            for l in _live(pg, "text", "time", "label"):
                if l.y0 >= cut: _drop(pg, l, "keyboard")
    slope = tilt_slope(pg)                                                                          # a photo of a screen that is turned a few degrees: what stands at one height on the screen stands higher at one side
    top = (min(STATUS_BAND * H, STATUS_W * W) if tall else max(0.04 * H, 0.06 * min(W, H))) + slope * 0.6 * W      # the status bar of a phone: the clock, the network, the battery (in widths: a long picture has the same one)
    near = [l for l in _live(pg) if l.cy <= top]
    st = [l for l in near if T.is_status_text(l.text) or T.is_status_junk(l.text) or (len(l.text) <= 10 and not re.search(r"[^\W\d_]{4,}", l.text))]
    clock = [l for l in st if T.time_of(l.text) is not None and l.cx <= 0.65 * W]                    # the clock is at the left or in the middle; the time of a bubble on the right is not a clock
    if clock:
        c = clock[0]                                                                                # the status bar is one row: a short message under it is not part of it. A tall box (a back arrow) does not make the row taller
        def same_row(l: Ln) -> bool:
            return abs(l.cy - c.cy) <= 1.2 * max(c.h, min(l.h, 1.5 * c.h)) + 1.3 * slope * abs(l.cx - c.cx)      # the network and the battery stand lower or higher than the clock by the tilt of the picture times the distance
        st = [l for l in st if same_row(l)]
        rest = [l for l in st if l is not c and T.time_of(l.text) is None]
        at_far_side = lambda l: l.x0 > c.x1 and l.x0 >= 0.5 * W                                      # the network, the signal and the battery stand at the far side of the clock
        far = [l for l in rest if T.is_status_text(l.text) or T.is_status_junk(l.text) or at_far_side(l)]
        edge = [l for l in near if l not in st and same_row(l) and at_far_side(l) and len(l.text) <= 12 and T.time_of(l.text) is None]     # the signal that the reader took for a word ("nall"): it has a place of its own
        # A short line next to a time ("Ok" and "10:42") is a message and its time, not a status bar. A clock alone this near the top is the status bar of a tall picture.
        if len(far) == len(rest) and (far or edge or (tall and c.cy <= min(0.045 * H, STATUS_CLOCK_W * W)) or (not tall and c.cx <= 0.2 * W and c.cy <= 0.06 * min(W, H))):
            pg.status_bar = True; pg.status_floor = c.y1
            for l in st + edge: _drop(pg, l, "status")
    header_rows(pg, sure=pg.status_bar)                                                            # the header bar under the status bar: looked at row by row, see header_rows. A picture with no status bar is looked at too (a phone held on its side shows none), but a line that may be a message stays
    run = min(HEADER_RUN * H, HEADER_RUN_W * W) if tall else 0.14 * H                              # a title, centred, above the first real line
    for l in sorted(_live(pg), key=lambda l: l.y0):
        if l.cy > run or T.parse_label(l.text) is not None: break
        if T.is_header_subtitle(l.text) or (len(l.text) <= 32 and abs(l.cx - pg.mid) <= 0.04 * pg.pw and (l.x1 - l.x0) <= 0.6 * pg.pw and T.time_of(l.text) is None and not T.is_delivery_note(l.text)):       # a title is centred (not the first wide line of a bubble on the left)
            if T.looks_like_name(l.text): pg.titles.append(l.text)
            _drop(pg, l, "header"); continue
        break
    for l in _live(pg):                                                                             # notes, the box you type in
        small = l.h < 0.82 * med
        if T.is_input_placeholder(l.text) and l.cy > 0.5 * H: _drop(pg, l, "input")
        elif T.is_delivery_note(l.text, small) or T.is_typing_note(l.text) or T.is_reaction_or_preview(l.text): _drop(pg, l, "note")
        elif T.is_header_subtitle(l.text) and l.cy < (min(0.25 * H, 0.54 * W) if tall else 0.25 * H) and sum(1 for u in pg.lines if u.role == "text" and u.cy < l.cy) <= 2:         # a header is the first thing on the page: at most its name is above it
            _drop(pg, l, "header")
            for u in _live(pg):                                                                         # the name right above "online" or "last seen ..." is the title of the header (a screenshot with no status bar)
                if u.y1 <= l.y0 + 0.3 * med and l.y0 - u.y1 <= 1.2 * med and abs(u.x0 - l.x0) <= max(0.02 * W, med) and len(u.text) <= 40 and T.parse_label(u.text) is None and T.time_of(u.text) is None:
                    if T.looks_like_name(u.text): pg.titles.append(u.text)
                    _drop(pg, u, "header")
        elif (re.fullmatch(r"['’`.]?[✓✔√vVwWyYxX/\\|]{1,3}", l.text) or T.is_broken_time(l.text)) and l.h <= 0.85 * med: _drop(pg, l, "tick")
    for p in [l for l in pg.lines if l.why == "input"]:                                             # what stands in the same box (a plus, a camera, a microphone, a sticker) is not a message either
        for u in _live(pg):
            if abs(u.cy - p.cy) <= 0.9 * max(u.h, p.h): _drop(pg, u, "input")


# ---- the header of a phone screenshot --------------------------------------------------------------------------------------------------------------------------------------------------------------
# What is in the top of a real phone screenshot, under the status bar: a back arrow (often with the number of unread chats), an avatar, the name, perhaps a small line under it ("online", "last seen today at 10:12"), icons
# for a call. The reader gives the name and the small line, and whatever it takes the arrow, the number, the avatar and the icons for ("<12", "<四", "OI", "MA", ":"). Then, right under that bar, the first message
# of the picture can be a short one ("Ok"). So the header is NOT "the top 13 percent of the picture" (that took away the first messages of a tall or a long picture): the rows under the status bar are looked at
# from the top, one by one, and the header ends at the first row that shows it is chat: a time stamp that goes with it, a bubble on a side, a sentence, a date label.

def _centred(pg: Page, l: Ln) -> bool:
    """A title stands in the middle of the chat and is not wide; a bubble does not."""
    return abs(l.cx - pg.mid) <= 0.05 * pg.pw and (l.x1 - l.x0) <= 0.6 * pg.pw and T.time_of(l.text) is None and not T.is_delivery_note(l.text)


def _time_with(pg: Page, l: Ln, tol: float) -> bool:
    """A time stamp goes with this line: it ends with one ("Ok 10:40 vv"), or a time of its own stands at its right on the same row or just under it (WhatsApp, Telegram, Signal: a time inside every bubble)."""
    if T.split_time_tail(l.text) is not None: return True
    med = pg.med or 1.0
    for u in pg.lines:
        if u is l or u.role != "text" or T.time_of(u.text) is None: continue
        if abs(u.cy - l.cy) <= 0.7 * med and u.x0 >= l.x1 - tol: return True
        if 0 <= u.y0 - l.y1 <= 1.3 * med and u.x1 >= l.x0 and u.x0 <= l.x1 + 0.5 * pg.W: return True
    return False


def _sentence_like(l: Ln) -> bool:
    t = l.text.strip(); n = len(t.split())
    return n >= 5 or (n >= 2 and t[-1:] in ".?!…")


def _edge_votes(pg: Page, l: Ln, below: list[Ln], tol: float) -> bool:
    """The line starts where at least two lines under it start (the left edge of the bubbles on the left), or ends where at least two end (the right edge of the bubbles on the right): it is a bubble."""
    left = l.x0 - pg.pane_left <= 0.2 * pg.pw and sum(1 for u in below if abs(u.x0 - l.x0) <= tol) >= 2
    right = l.x1 - pg.pane_left >= 0.8 * pg.pw and sum(1 for u in below if abs(u.x1 - l.x1) <= tol) >= 2
    return left or right


def _prior_side(pg: Page, l: Ln) -> bool:
    """Close to the left edge or to the right edge of the screen, where a bubble of a phone starts or ends (it says little by itself: a back arrow is there too)."""
    return l.x0 - pg.pane_left <= 0.115 * pg.pw or l.x1 - pg.pane_left >= 0.885 * pg.pw


def _indented(pg: Page, l: Ln) -> bool:
    """The name of a chat that stands after an arrow and an avatar: well in from the left edge (as far as an arrow and an avatar take on a phone: a share of its short side) and not near the right edge."""
    return l.x0 - pg.pane_left >= 0.13 * min(pg.pw, pg.H) and l.x1 - pg.pane_left <= 0.8 * pg.pw


def _is_sub(l: Ln) -> bool:
    return T.is_header_subtitle(l.text) or T.is_typing_note(l.text)


_ARROW = re.compile(r"^\s*[<\u2039\u2190\u27f5\u00ab]+\s*(?=\S)")                # a back arrow written before the name ("< Marcus", "\u2190 Marcus")
_DASH = re.compile(r"^\s*[-\u2013\u2014]\s+(?=\S)")                                  # the same arrow, read as a dash ("- Marcus")


def _arrow_title(pg: Page, l: Ln) -> bool:
    """A name with a back arrow in front of it, in one line: the arrow stands at the left edge, the name is a name."""
    if _ARROW.match(l.text): return T.looks_like_title(_ARROW.sub("", l.text, count=1))
    return bool(_DASH.match(l.text)) and l.x0 - pg.pane_left <= 0.115 * pg.pw and len(l.text.split()) <= 4 and T.looks_like_title(_DASH.sub("", l.text, count=1))


def _icon_like(l: Ln) -> bool:
    """What the reader makes of an icon or an avatar: two or three capitals ("OI", "MA"), or letters it was not sure of."""
    return T.letter_count(l.text) <= 3 and (l.text.strip().isupper() or l.conf < 0.6)


_CHEVRON = re.compile(r"\s[>\u203a\u00bb]$")                                                  # "Marcus >": the name of a chat in iMessage, with the sign that opens its details


def _chevron_title(l: Ln) -> bool:
    return bool(_CHEVRON.search(l.text)) and T.looks_like_title(_CHEVRON.sub("", l.text))


def _row_verdict(pg: Page, row: list[Ln], nxt: list[Ln] | None, titled: bool, tol: float, sure: bool = True) -> tuple[str, bool]:
    """(verdict, anchor). The verdict is "chat" (something shows that it is chat), "header" (it is part of the header), "weak" (a bubble could stand there and nothing else is known) or "doubt" (it may be the name of the
    chat or a message, and nothing says which). `anchor` is True for the row that holds the name of the chat or the small line under it: what stands above it is header too. `sure` is False when the picture has no
    status bar: it may start in the middle of the chat, so a name that stands in from the edge is a doubt and not a header."""
    med = pg.med or 1.0
    body = [l for l in row if T.time_of(l.text) is None]                                          # a time on a row is the time of a bubble, or of nothing
    alpha = [l for l in body if T.letter_count(l.text) >= 1]
    if any(T.parse_label(l.text) is not None for l in row) or not body: return "chat", False      # a date label, or nothing but times: the chat begins
    if any(T.is_pinned(l.text) for l in body): return "doubt", False                               # the bar of a pinned message: a message that was sent earlier, shown again under the header
    below = [u for u in _live(pg) if u.cy > max(l.cy for l in row) + 0.5 * med and T.letter_count(u.text) >= 1]
    centred = [l for l in alpha if _centred(pg, l)]
    if len(body) >= 2 and any(T.is_symbol_junk(l.text) and not _emoji_like(l.text) and l.x1 - l.x0 <= 0.12 * pg.pw for l in body) and alpha: return "header", True      # a back arrow (or an arrow with a count) and a name side by side: the name of the chat, whatever its left edge looks like
    for l in body:                                                                                 # the things that only a message has
        if l in centred or _chevron_title(l) or _is_sub(l): continue                               # a small line under the name ("last seen today at 09:40") has a time in it and is not a bubble
        if _time_with(pg, l, tol) or _sentence_like(l) or (T.letter_count(l.text) >= 3 and _edge_votes(pg, l, below, tol)): return "chat", False
    toolbar = len(body) >= 2 and (sure or any(_icon_like(l) or T.is_symbol_junk(l.text) or _arrow_title(pg, l) for l in body))      # two lines side by side on a row are never two bubbles: an arrow, a name, icons
    junk = all(not _emoji_like(l.text) and (T.is_symbol_junk(l.text) or T.is_status_junk(l.text) or (not titled and not any(c.isalpha() for c in l.text))) for l in body)       # an arrow, a count, dots, a plus, the network (an emoji, or a number after the name, may be a message)
    named = bool(alpha) and not titled and len(body) == 1 and _indented(pg, alpha[0]) and T.looks_like_title(_defrag(alpha[0].text))
    generic = sure and not titled and any(T.is_generic_title(l.text) for l in alpha)                # "Messages", "Back", "Info": a word of the app before the name; after the name the same word is a message ("Done"); with no status bar the picture may start in the middle of the chat, and "Call" is a message
    anchor = bool(centred or (named and sure) or generic or any(_arrow_title(pg, l) or _chevron_title(l) for l in alpha) or any(_is_sub(l) for l in row) or (nxt is not None and any(_is_sub(l) for l in nxt)))
    if anchor or toolbar or junk: return "header", anchor
    if named or any(_prior_side(pg, l) for l in body): return ("doubt" if any(T.looks_like_name(l.text) for l in alpha) else "weak"), False
    return ("doubt" if any(T.looks_like_name(l.text) for l in alpha) else "weak"), False


_FRAGMENT = re.compile(r"^[\s)\]}|\u2022\u00b7(\[{]+")                                           # the edge of an avatar, a bracket or a bar stuck to the front of a name by the reader (") Marcus")


def _defrag(text: str) -> str:
    """The text without the pieces of an icon that the reader stuck to its front: ") Marcus" is "Marcus"."""
    return _FRAGMENT.sub("", text).strip()


def repeat_headers(pages: list[Page]) -> int:
    """The header of a chat stands at the top of every picture of a scrolled chat, at the same place. One picture may give it as a name with an arrow (and is read as a header), the next as ") Marcus" or "M Marcus",
    and that was a message of its own ("check this") that also kept the repeated lines of the two pictures from being found (a line above the stretch that repeats). A line in the header zone of a picture that is,
    letter for letter, a title that another picture has as its header, at the height where that one stood, is the header too (a piece of an icon or an avatar letter in front of it does not matter). Returns how many lines went."""
    known = [(T.squash(t), y) for pg in pages for t, y in pg.title_at if T.squash(t)]
    if not known or len(pages) < 2: return 0
    n = 0
    for pg in pages:
        limit = (pg.status_floor if pg.status_bar else 0.0) + HEADER_ZONE_W * min(pg.W, pg.H)
        for l in _live(pg):
            if l.y0 > limit: break
            toks = _defrag(l.text).split()
            while len(toks) > 1 and len(toks[0]) <= 2: toks = toks[1:]
            core = T.squash(" ".join(toks))
            if core and any(core == k and abs(l.cy / max(1, pg.W) - y) <= 0.03 for k, y in known): _drop(pg, l, "header"); n += 1
    return n


def header_rows(pg: Page, sure: bool = True) -> None:
    """The header bar under the status bar of a phone screenshot, taken away row by row from the top (at most HEADER_ROWS rows, none lower than HEADER_ZONE_W short sides under the status bar). A row that cannot be told from
    a message is kept, its message says "check this" and a note says so, so that no message is lost without a word. What stands above the name of the chat is header too (an icon that the reader took for two letters).
    The short side of the picture is the width of the phone, held upright or on its side. With no status bar (`sure` is False) the picture may start in the middle of the chat: only what is surely a header goes."""
    med = pg.med or 1.0; tol = max(0.011 * pg.W, 0.45 * med); unit = min(pg.W, pg.H)
    floor = pg.status_floor if pg.status_bar else 0.0; limit = floor + HEADER_ZONE_W * unit
    every = [sorted(r, key=lambda l: l.x0) for r in _rows([l for l in _live(pg) if floor - 0.2 * med <= l.cy <= floor + PIN_ZONE_W * unit], 0.6 * med)]
    rows = [r for r in every if max(l.cy for l in r) <= limit][:HEADER_ROWS]; tail = every[len(rows):len(rows) + 1]
    got: list[tuple[str, bool]] = []; titled = False
    for k, row in enumerate(rows):                                                                 # first what each row looks like, down to the first row that is chat
        v = _row_verdict(pg, row, rows[k + 1] if k + 1 < len(rows) else None, titled, tol, sure); got.append(v)
        if v[0] == "chat": break
        if v[0] == "header" and any(T.letter_count(l.text) >= 1 and T.time_of(l.text) is None for l in row): titled = True
    anchor = max([k for k, (v, a) in enumerate(got) if v == "header" and a], default=-1)
    if anchor >= 0:                                                                                  # the avatar of the chat with a letter in it ("M"), at the left of the name, a little lower or higher than its row: an icon
        left_of = min(l.x0 for l in rows[anchor])
        for k in range(anchor + 1, len(got)):
            letters = [l for l in rows[k] if T.letter_count(l.text) >= 1]
            if got[k][0] in ("weak", "doubt") and letters and all(_icon_like(l) and l.x1 <= left_of + tol for l in letters): got[k] = ("header", False)
    if tail and len(got) == len(rows) and all(v == "header" for v, _a in got) and any(T.is_pinned(l.text) for l in tail[0]): rows.append(tail[0]); got.append(("doubt", False))      # the bar of a pinned message under a header that was taller than usual
    for k, row in enumerate(rows[:len(got)]):
        v = got[k][0]
        if v == "header" or (k < anchor and v in ("weak", "doubt") and all(_icon_like(l) for l in row if T.letter_count(l.text) >= 1)):
            for l in row:
                name = _defrag(re.sub(r"^[\s<\u2039\u2190\u27f5\u00ab\-\u2013\u2014]+", "", re.sub(r"\s*[>\u203a\u00bb]+\s*$", "", l.text)).strip())       # "Marcus >" and "< Marcus": the arrows are not part of the name
                if T.letter_count(name) >= 3: pg.titles.append(name); pg.title_at.append((name, l.cy / max(1, pg.W)))                              # two letters are an avatar or an icon, not a name
                if _chevron_title(l): pg.chevron = True                                           # "Marcus >": the header of a chat in iMessage
                _drop(pg, l, "header")
            continue
        if v == "doubt":
            for l in row:
                if T.letter_count(l.text) >= 1: l.doubt = True; l.why = "pinned" if T.is_pinned(l.text) else ""      # kept; `assemble` and `build` mark its message and say so (or drop it when the pictures are a list and not bubbles)
            nxt = every.index(row) + 1                                                                  # the label of the bar of a pinned message: the message under it is part of the bar
            if any(T.is_pinned_label(l.text) for l in row) and nxt < len(every):
                for l in every[nxt]:
                    if T.letter_count(l.text) >= 1: l.doubt = True; l.why = "pinned"
        break


def strip_sidebar(pg: Page) -> None:
    """A wide screenshot (a computer window) may show a list of other chats on the left. Its lines are not messages. Only wide pictures are looked at: a phone screenshot has no side list."""
    if pg.W < 1.15 * pg.H: return
    body = _live(pg, "text", "time", "label")
    if len(body) < 12: return
    gap = max(0.03 * pg.W, 1.2 * (pg.med or 1.0)); segs: list[list[float]] = []
    for l in sorted(body, key=lambda l: l.x0):
        if segs and l.x0 <= segs[-1][1] + gap: segs[-1][1] = max(segs[-1][1], l.x1)
        else: segs.append([l.x0, l.x1])
    if len(segs) < 2 or segs[0][1] > 0.36 * pg.W: return
    inside = [l for l in body if l.x1 <= segs[0][1] + 1]
    if len(inside) < 5 or len(body) - len(inside) < 3: return
    for l in inside: _drop(pg, l, "sidebar")
    rest = _live(pg, "text", "time", "label")
    if rest: pg.pane_left = max(segs[0][1], min(l.x0 for l in rest) - (pg.W - max(l.x1 for l in rest)))          # the chat has the same space at both sides, so its middle is the middle of what is in it
    hs = sorted(l.h for l in rest if len(l.text) >= 6) or sorted(l.h for l in rest)
    if hs: pg.med = hs[len(hs) // 2]                                                         # the lines of the list were part of the height of a line


def find_labels(pg: Page) -> None:
    """Date labels ("Today 5:58 PM", "12 March 2024"): centred short lines whose every word is part of a date. A time standing alone becomes a `time` line (a time at the end of a bubble, or a centred time label)."""
    body = _live(pg)
    if not body: return
    strong = [l for l in body if (lab := T.parse_label(l.text)) and lab["strong"]]
    mid = statistics.median(l.cx for l in strong) if strong else pg.mid
    for l in body:
        lab = T.parse_label(l.text)
        if lab and (l.x1 - l.x0) <= 0.75 * pg.W and abs(l.cx - mid) <= 0.2 * pg.W: l.role, l.label = "label", lab; pg.labels.append(l); continue
        hm = T.time_of(l.text)
        if hm is not None: l.role, l.time = "time", hm


def times_as_text(pg: Page) -> None:
    """In a chat that does not write a time in its bubbles, a line that is only a time is a centred time label (Messenger writes "10:42 AM" between groups) or a word of a message ("18:30" as an answer)."""
    med = pg.med or 1.0
    for l in pg.lines:
        if l.role != "time": continue
        if abs(l.cx - pg.mid) <= 0.08 * pg.pw and (l.x1 - l.x0) <= 0.4 * pg.pw: l.role, l.label = "label", {"rel": None, "wd": None, "d": None, "mo": None, "y": None, "num": None, "time": l.time, "strong": False}; pg.labels.append(l)
        elif l.block is not None and l.h < 0.85 * med: continue                                      # a time in small letters that stands by a bubble is the time of the bubble, never a message ("18:30" as an answer is as big as the words)
        else: l.role, l.time = "text", None


def _mode(values: list[float], tol: float) -> tuple[float, int]:
    best, n = 0.0, 0
    for v in values:
        c = sum(1 for u in values if abs(u - v) <= tol)
        if c > n: best, n = v, c
    if n: best = statistics.median([u for u in values if abs(u - best) <= tol])
    return best, n


def find_row_labels(pg: Page) -> None:
    """A transcript written as a table: a column of names (or times) at the left, and the text of each row to the right of it on the same line. The labels stand in one column and the texts in one column, at least three
    rows. The label of a row is not part of the text; the text starts a new message."""
    W = pg.W; lines = _live(pg, "text", "time")
    edges = sorted(l.x0 / W for l in lines if len(l.text) >= 8); cols: list[list[float]] = []
    for v in edges:
        if cols and v - cols[-1][-1] <= 0.02: cols[-1].append(v)
        else: cols.append([v])
    if sum(1 for c in cols if len(c) >= 5) >= 3: return                                         # three or more columns of text: a table or a page of columns, not rows of a transcript
    cands = [l for l in lines if len(l.text.split()) <= 3 and len(l.text) <= 26 and l.x1 <= 0.4 * W and (l.role == "time" or T.parse_label(l.text) is None)]
    pairs = []
    for l in cands:
        best = None
        for p in lines:
            if p is l or p.role != "text": continue
            if abs(p.y0 - l.y0) <= 0.7 * max(l.h, p.h) and p.x0 >= l.x1 + 0.01 * W and p.x0 - l.x0 >= 0.08 * W and (best is None or p.x0 < best.x0): best = p
        if best is not None: pairs.append((l, best))
    if len(pairs) < 3: return
    lm, _ = _mode([l.x0 for l, _p in pairs], 0.012 * W); pm, _ = _mode([p.x0 for _l, p in pairs], 0.012 * W)
    keep = [(l, p) for l, p in pairs if abs(l.x0 - lm) <= 0.012 * W and abs(p.x0 - pm) <= 0.012 * W]
    if len(keep) < 3 or len(keep) < 0.7 * len(pairs): return
    for l, p in keep: l.role = "rowlabel"; pg.rowlabels[id(p)] = l


# ---- 2. bubbles -----------------------------------------------------------------------------------------------------------------------------------------------------------------------------

def choose_gap(pg: Page) -> float:
    """Where "inside one bubble" ends and "the next bubble" starts, in line heights: the emptiest place between 0.40 and 0.85 in the gaps of this page (0.6 when there is too little to see)."""
    lines = sorted(_live(pg), key=lambda l: l.y0); med = pg.med or 1.0; gaps = []
    for a, b in zip(lines, lines[1:]):
        if abs(a.x0 - b.x0) <= max(0.012 * pg.W, 0.45 * med) or (a.x0 < b.x1 and b.x0 < a.x1): gaps.append(max(0.0, (b.y0 - a.y1) / med))
    gaps = [g for g in gaps if g <= 1.6]
    if len(gaps) < 10: return GAP_DEFAULT
    best, best_n = GAP_DEFAULT, 10 ** 9
    for k in range(40, 86, 5):
        t = k / 100; n = sum(1 for g in gaps if abs(g - t) <= 0.08)
        if n < best_n or (n == best_n and abs(t - GAP_DEFAULT) < abs(best - GAP_DEFAULT)): best, best_n = t, n
    return best


def fw(l: Ln) -> float:
    """How wide the first word of a line is (from its share of the characters): a line of a bubble ends where the next word did not fit."""
    words = l.text.split()
    return (l.x1 - l.x0) * len(words[0]) / max(1, len(l.text)) if words else 0.0


def make_blocks(pg: Page, force: set[int] | frozenset = frozenset()) -> list[Block]:
    """Group the lines of a page into bubbles. `force` holds `id(line)` of lines that always start a new bubble (a "Name  10:42" header, the text of a row of a table)."""
    med = pg.med or 1.0; tol = max(0.011 * pg.W, 0.45 * med); limit = pg.gap * med; blocks: list[Block] = []; force = set(force) | set(pg.rowlabels)
    wide = max([l.x1 - l.x0 for l in _live(pg) if len(l.text) >= 16], default=0.0)                  # the widest line of the page: where the words of a bubble wrap
    for l in pg.lines: l.block = None
    for l in sorted(_live(pg), key=lambda l: (l.y0, l.x0)):
        best, bgap = None, 0.0
        if id(l) not in force:
            for b in blocks:
                if b.lines[0].doubt != l.doubt: continue                                                  # a short line at the top that may be the name of the chat stands alone: it is not joined to the bubble under it
                last = max(b.lines, key=lambda x: x.y1); gap = l.y0 - last.y1
                more = wide > 0 and gap <= 0.9 * med and len(l.text) <= 20 and (last.x1 - last.x0) + fw(l) + 0.012 * pg.W >= 0.9 * wide        # a short end of a wrapped line ("was.") has few tall letters, so its box sits low: the gap looks bigger than it is. The line before it is full: its first word did not fit
                near = gap <= 0.35 * med and abs(l.x0 - b.x0) <= 3 * tol and min(l.x1, last.x1) - max(l.x0, last.x0) >= 0.5 * min(l.x1 - l.x0, last.x1 - last.x0)        # lines almost touching and over each other: the box of the reader can be a little off to one side
                if (gap > limit and not more) or l.y0 < last.y0 + 0.5 * min(l.h, last.h) or (abs(l.x0 - b.x0) > tol and not near): continue
                if best is None or gap < bgap: best, bgap = b, gap
        if best is None: b = Block(pg.n, [l], slack=1.25 if pg.tilt else 1.0); blocks.append(b); l.block = b
        else: best.lines.append(l); l.block = best
    for b in blocks: b.head = pg.rowlabels.get(id(min(b.lines, key=lambda x: (x.y0, x.x0))))
    for s in sorted(_live(pg, "time"), key=lambda l: (l.y0, l.x0)):                                 # a time or two ticks belong to the bubble just above it (or beside it)
        best, bd = None, 0.0
        for b in blocks:
            last = max(b.lines, key=lambda x: x.y1); first = min(b.lines, key=lambda x: x.y0)
            small = s.h < 0.85 * med                                                                      # a time in small letters may stand a little further under its bubble, and out to the edge of the bubble (Google Messages writes it below the bubble, from its border: the words start a padding further in)
            if s.cy < first.y0 - 0.4 * med or s.cy > last.y1 + (2.2 if small else 1.3) * med or s.x0 < b.L - (max(tol, 0.04 * pg.W) if small else tol) or s.x0 > b.R + 0.5 * pg.W: continue
            d = max(0.0, s.cy - last.cy) + (0 if s.x0 >= b.L else tol)
            if best is None or d < bd: best, bd = b, d
        s.block = best
        if best is not None: best.sats.append(s)
    return blocks


def bubble_time_style(blocks: list[Block], chrome: bool = False) -> bool:
    """True when this chat writes a time inside (or at the end of) most bubbles (WhatsApp, Telegram): then a time at the end of a bubble is a time and not a word of the message. `chrome` is True when the picture has the
    status bar, the header or the box you type in of a chat app."""
    n = sum(1 for b in blocks if b.sats or T.split_time_tail(max(b.lines, key=lambda l: l.y1).text))
    if len(blocks) == 1: return bool(blocks[0].sats) or (chrome and n == 1)                          # one bubble is enough when its time stands in a line of its own, small, by the words ("Ok" and "10:40"), or ends the line of a picture that shows a chat app
    return (len(blocks) >= 3 and n >= 0.5 * len(blocks)) or (len(blocks) == 2 and n == 2)             # two bubbles are enough when both of them have a time


def first_line(b: Block) -> Ln:
    return min(b.lines, key=lambda l: (l.y0, l.x0))


# ---- a header whose name and time are two boxes ----------------------------------------------------------------------------------------------------------------------------------------------------------------
# Slack, Discord, Teams and Google Chat write "Greta  9:13 AM" above a message: the name in bold, the time small and grey. The reader gives it as one line or as two boxes on one row ("Greta" and "9:13 AM"), and
# with two boxes the line had no header: the message went to the person before it, and the name stayed in the words. The two boxes are put together again before the page is read as a list of names and times.

HEADER_GAP = 4.0                # the time stands at most this many line heights to the right of the name


def header_pairs(pg: Page) -> list[tuple[Ln, Ln]]:
    """(name, time) pairs of this page: a line that looks like a name and, on the same row, close to its right, a line that is a time or a day and a time. Each time goes with one name (the nearest)."""
    med = pg.med or 1.0; names = [l for l in pg.lines if l.role in ("text", "time") and not l.doubt and l.conf >= 0.5 and T.looks_like_name(l.text) and T.time_of(l.text) is None and not T.is_generic_title(l.text)]
    stamps = [l for l in pg.lines if l.role in ("text", "time", "label") and T.is_stamp(l.text)]; out: list[tuple[Ln, Ln]] = []; used: set[int] = set()
    for a in names:
        best = None
        for s in stamps:
            if s is a or id(s) in used: continue
            gap = s.x0 - a.x1; row = min(a.y1, s.y1) - max(a.y0, s.y0)
            if -0.3 * med <= gap <= HEADER_GAP * med and row >= 0.5 * min(a.h, s.h) and (best is None or gap < best.x0 - a.x1): best = s
        if best is not None: out.append((a, best)); used.add(id(best))
    return out


def header_pairs_with_words(pg: Page) -> list[tuple[Ln, Ln]]:
    """`header_pairs` that have the words of their message under them (see `_words_under`)."""
    ps = header_pairs(pg); ids = {id(a) for a, _s in ps}
    return [(a, s) for a, s in ps if _words_under(pg, a, s, ids)]


def _words_under(pg: Page, a: Ln, s: Ln, pair_names: set[int]) -> bool:
    """A header has the words of its message right under it, at its own left edge. A short reply and the time of its own bubble ("Seven" and "10:22 v", WhatsApp and Telegram) are NOT a header: the next line is the other side's bubble, or
    another reply with its time. Without this a page of short capitalised replies was read as a list of names and times (the replies became people)."""
    med = pg.med or 1.0; tol = max(0.011 * pg.W, 0.45 * med)
    below = sorted([u for u in pg.lines if u.role == "text" and u is not a and u is not s and u.y0 > a.y0 + 0.5 * med and not (u.x1 / pg.W <= a.x0 / pg.W - 0.01)], key=lambda u: (u.y0, u.x0))
    nxt = below[0] if below else None
    return nxt is not None and id(nxt) not in pair_names and abs(nxt.x0 - a.x0) <= 3 * tol and nxt.y0 - max(a.y1, s.y1) <= 1.6 * med


def join_header_rows(pg: Page, pairs: list[tuple[Ln, Ln]]) -> int:
    """Puts each (name, time) pair into one line "Greta 9:13 AM" (the box is the two boxes together), so that `ocr_text.split_header` reads it. The two lines it was made of are marked gone (and are not counted as
    chrome that was left out). Returns how many pairs were put together."""
    n = 0
    for a, s in pairs:
        if a.role == "gone" or s.role == "gone": continue
        text = f"{a.text} {s.text}"
        if T.split_header(text) is None: continue
        x0, x1, y0, y1 = min(a.x0, s.x0), max(a.x1, s.x1), min(a.y0, s.y0), max(a.y1, s.y1)
        nx0, ny0 = min(a.nx, s.nx), min(a.ny, s.ny); nx1, ny1 = max(a.nx + a.nw, s.nx + s.nw), max(a.ny + a.nh, s.ny + s.nh)
        j = Ln(text, min(a.conf, s.conf), x0, x1, y0, y1, a.page, a.W, a.H, nx0, ny0, nx1 - nx0, ny1 - ny0)
        for old in (a, s): old.role, old.why = "gone", "joined"
        pg.lines.append(j); n += 1
    if n: pg.lines.sort(key=lambda l: (l.y0, l.x0))
    return n


def under_header(pg: Page, prev: Block, b: Block) -> bool:
    """`b` is the text that stands right under `prev`, a block of one line that holds a name and a time: it starts at the same left edge and is close. (A header and its text can be two blocks: the gap between them is
    wider than the gap inside a bubble.)"""
    med = pg.med or 1.0; tol = max(0.011 * pg.W, 0.45 * med)
    return len(prev.lines) == 1 and 0 <= b.top - prev.bottom <= 1.4 * med and abs(b.L - prev.L) <= 3 * tol


def count_starts(pages: list[Page], head_ids: set[int], time_ids: set[int] = frozenset()) -> int:
    """How many blocks start a message in a list of names and times: all blocks, but not the text that stands right under a header that is a block of its own, and not the time that stands beside a name."""
    n = 0
    for pg in pages:
        prev: Block | None = None
        for b in sorted(pg.blocks, key=lambda x: x.top):
            if len(b.lines) == 1 and id(b.lines[0]) in time_ids: continue
            if prev is not None and id(first_line(prev)) in head_ids and under_header(pg, prev, b): prev = None; continue
            n += 1; prev = b
    return n


# ---- a list in which one person's run of messages shares ONE header (V3-P1) -----------------------------------------------------------------------------------------------------------------------------------
# Slack, Discord, Teams and Google Chat write "Priya Nair  10:04 AM" once, and the next messages of the same person stand under it with no header of their own. So the headers are a third or a quarter of the
# blocks of the page, not half of them. The rule "half of the blocks" read such a page as one column of text with the names and the times left in the words. Here the page is a list when the headers stand in one
# column, at least two different people have a header with a message under it, and nothing stands on the right as a bubble does.

HEADER_SHARE = 0.2              # the headers are at least this share of the starts of the page (a run of five messages is one header and five starts)
GROUP_COLUMN = 0.045            # the headers start in one place (a share of the width), and so do the messages under them (the reader's box of a bold name sticks out a little to the left of the box of the words under it)
GROUP_OUT = 0.7                 # at least this share of the blocks under the first header start in the column of the headers
_DAYS_AS_NAMES = {"mon", "tue", "tues", "wed", "weds", "thu", "thur", "thurs", "fri", "sat", "sun"}


def _sender_name(name: str) -> bool:
    """The name of a header looks like a sender: not a day ("Friday 10:30", "Today 9:00") or a word of the app. A plan of the week is not a list of people."""
    f = T.fold(name.lstrip("~ ").strip())
    return bool(f) and f not in T.WEEKDAY_FULL and f not in T.RELATIVE and f not in _DAYS_AS_NAMES and not T.is_generic_title(name)


def grouped_list(pages: list[Page], heads: list[Ln], time_ids: set[int] = frozenset()) -> bool:
    """True for a list of names and times whose headers are fewer than half of its blocks (see above). `heads` are the LINES that are a header (a header may stand inside a block when the room before it is small).
    Two headers or more, two different senders at least, each of two headers with a line of words right under it, every header in one column, nearly all the lines under the first header in that column too, and not a bubble
    on the right. A time list ("Doors 18:00", "Music 20:00": a header with nothing under it), a page of bubbles and a plan of the week are none of this."""
    if len(heads) < 2: return False
    names: list[str] = []; lefts: list[float] = []
    for l in heads:
        h = T.split_header(l.text); name = h[0] if h else l.text
        if not _sender_name(name) or not T.looks_like_name(name): return False
        names.append(T.fold(name.lstrip("~ ").strip())); lefts.append(l.x0 / l.W)
    if len(set(names)) < 2 or max(lefts) - min(lefts) > GROUP_COLUMN: return False
    col = statistics.median(lefts); ids = {id(l) for l in heads}; texted = inside = outside = right = 0
    for pg in pages:
        mine = [l for l in heads if l.page == pg.n]
        if not mine: continue
        first = min(l.y0 for l in mine); med = pg.med or 1.0
        body = sorted([l for l in pg.lines if l.role == "text" and id(l) not in time_ids], key=lambda l: (l.y0, l.x0))
        for i, l in enumerate(body):
            nL = l.x0 / pg.W
            if id(l) in ids:
                nxt = next((u for u in body[i + 1:] if u.y0 > l.y0 + 0.5 * med and not u.x1 / pg.W <= col - 0.01), None)                         # the next line, not the letter of an avatar (which stands left of the column)
                if nxt is not None and id(nxt) not in ids and abs(nxt.x0 / pg.W - col) <= 1.5 * GROUP_COLUMN and nxt.y0 - l.y1 <= 1.6 * med: texted += 1
                continue
            if l.y0 < first or l.x1 / pg.W <= col - 0.01: continue                                                                           # the title of the channel, a date, the letter of an avatar
            if abs(nL - col) <= 1.5 * GROUP_COLUMN: inside += 1
            else: outside += 1
            if nL > col + 0.12 and l.x1 / pg.W >= 0.7: right += 1                                                                            # a bubble on the right
    if texted < 2 or right >= 2: return False
    return inside + outside == 0 or inside >= GROUP_OUT * (inside + outside)


# ---- the letter of an avatar that the reader joined to the name ---------------------------------------------------------------------------------------------------------------------------------------------------

def _dense_edge(values: list[float], tol: float) -> tuple[float, int]:
    """(the middle, how many) of the largest group of these numbers that lie within `tol` of each other: the place where most of the edges stand. Like `_mode`, but sorted once (a page may have thousands of lines)."""
    vs = sorted(values); best, n, j = 0.0, 0, 0
    for i, v in enumerate(vs):
        while v - vs[j] > tol: j += 1
        if i - j + 1 > n: n = i - j + 1; best = statistics.median(vs[j:i + 1])
    return best, n


def trim_avatar_letters(pg: Page) -> int:
    """The avatar of a sender is a square or a circle with the first letter of the name in it ("A"), standing at the left of the name on the same row. The reader sometimes gives them as one line: "A Amira Haddad
    10:08 AM", or with a sign for the edge of the circle: ", Amira Haddad 10:08 AM". What stands in front is taken away when what is left is a header, and (1) it is a sign and not a letter, or (2) it is the first letter
    of the name (or the two of Teams: "PN"), or (3) it is one capital that stands well to the left of where the text of the page starts (the reader got the letter wrong): nobody is called "A Amira". The box starts
    where the name starts. Returns how many lines were changed."""
    n = 0; col, votes = _dense_edge([l.x0 for l in pg.lines if l.role == "text" and len(l.text) >= 6], max(3.0, 0.012 * pg.W))      # where the text of the page starts
    for l in pg.lines:
        if l.role not in ("text", "time") or " " not in l.text: continue
        head, rest = l.text.split(" ", 1); hdr = T.split_header(rest)
        if not (1 <= len(head) <= 2) or hdr is None or T.split_header(l.text) is not None and head.isalpha() and False: continue
        initials = [w[:1] for w in re.split(r"[\s~]+", hdr[0]) if w]
        sign = not any(c.isalnum() for c in head)
        letter = head.isalpha() and head.isupper() and len(initials) >= len(head) and all(T.fold(a) == T.fold(b) for a, b in zip(head, initials))
        stray = len(head) == 1 and head.isalnum() and head.isupper() and votes >= 3 and l.x0 <= col - 0.04 * pg.W              # a letter that is not the first of the name, at the place of an avatar
        if not (sign or letter or stray): continue
        share = (len(head) + 1) / max(1, len(l.text)); l.text = rest; l.x0 += share * (l.x1 - l.x0); n += 1
        if votes >= 3 and (l.x0 < col <= l.x0 + 0.15 * pg.W or abs(l.x0 - col) <= 0.06 * pg.W): l.x0 = col                  # the name stands where the text under it stands (the gap between an avatar and a name is wider than a space)
    return n


# ---- 3. pictures in order ------------------------------------------------------------------------------------------------------------------------------------------------------------------

def same_line(a: str, b: str) -> bool:
    ta, tb = T.split_time_tail(a), T.split_time_tail(b)                                              # the reader may write "Fine. 9:42" on one picture and "Fine." and "9:42" on the next
    sa, sb = T.squash(ta[0] if ta else a), T.squash(tb[0] if tb else b)
    if not sa or not sb: return False
    if sa == sb: return True
    if min(len(sa), len(sb)) < 8: return False
    return difflib.SequenceMatcher(None, sa, sb).ratio() >= 0.82


def items(pg: Page, repeated: bool = False) -> list[Ln]:
    """The lines of a picture that are chat, in the order they stand. `repeated` also gives the lines that an earlier picture had already (so that a picture that was added twice still has its end)."""
    return sorted([l for l in pg.lines if l.role in ("text", "label") and (repeated or not l.dup)], key=lambda l: (l.y0, l.x0))


def scroll_consistent(pairs: list[tuple[Ln, Ln]]) -> bool:
    """These lines of one picture (x) and of the next (y) are the same lines scrolled: every one of them moved up by the same distance (to within a little more than half a line) and none moved sideways. Two or more
    pairs are needed. Three or more may also stand at distances from each other that are all changed by one factor between 0.8 and 1.25 (the next picture is a little bigger or smaller: another phone, a crop), in
    the same order. Lines that two pictures say again and again ("Ok", "Thanks") are not the same lines unless they stand like that."""
    if len(pairs) < 2: return False
    dys = [y.cy - x.cy for x, y in pairs]; tol = 0.6 * max(1.0, statistics.median(x.h for x, _y in pairs))
    if max(abs(y.x0 / y.W - x.x0 / x.W) for x, y in pairs) > 0.02: return False          # (the places of a picture that was turned back, not the ones the reader gave)
    if len(pairs) >= 3 and max(abs(d) for d in dys) <= tol: return True          # three lines or more, one under the other, at exactly the same places: the same picture twice (an exact copy is as good a proof as a scroll)
    if max(dys) >= 0: return False
    if max(dys) - min(dys) <= tol: return True
    if len(pairs) < 3: return False
    ratios = [(y2.cy - y1.cy) / (x2.cy - x1.cy) for (x1, y1), (x2, y2) in zip(pairs, pairs[1:]) if x2.cy - x1.cy > 0.5 * tol]
    return len(ratios) == len(pairs) - 1 and all(0.8 <= r <= 1.25 for r in ratios) and max(ratios) <= 1.15 * min(ratios)


def find_overlap(a: list[Ln], b: list[Ln]) -> int:
    """How many lines at the start of `b` repeat the lines at the end of `a` (0 when none): the largest stretch that matches, with all lines but one in five. The words must prove it: at least 14 letters in the lines
    of eight letters or more. A stretch of short lines ("Ok", "Thanks", "See you": said again and again in a chat) proves nothing by its words; it counts only when its lines also moved up together by the same distance,
    as the lines of a scrolled picture do (`scroll_consistent`)."""
    for k in range(min(OVERLAP_MAX, len(a), len(b)), 0, -1):
        tail, head = a[-k:], b[:k]; hits = [same_line(x.text, y.text) for x, y in zip(tail, head)]; ok = sum(hits)
        moved = k >= 3 and ok == k - 1 and scroll_consistent([(x, y) for x, y, h in zip(tail, head, hits) if h]) and all(difflib.SequenceMatcher(None, T.squash(x.text), T.squash(y.text)).ratio() >= 0.6 for x, y, h in zip(tail, head, hits) if not h)       # one line of three or more that the reader spelled another way (a time read as "g:45": almost the same letters), the others moved up together; a line that is not there at all is not the same line misread
        if ok == 0 or (ok < k - k // 5 and not moved): continue
        if k > 2 and not hits[0] and not hits[-1]: continue
        sq = [len(T.squash(y.text)) for y in head]; chars = sum(n for n, h in zip(sq, hits) if h); proof = sum(n for n, h in zip(sq, hits) if h and n >= SHORT_LINE)
        if proof >= 14 or (k == 1 and chars >= 10 and proof >= 10): return k
        if k >= 2 and chars >= 4 and scroll_consistent([(x, y) for x, y, h in zip(tail, head, hits) if h]): return k
    if a and b:                                                                                       # one short message at the edge: the same words, in the same place, said once on each picture and nowhere else
        x, y = a[-1], b[0]; sx = T.squash(x.text)
        if x.role == y.role == "text" and len(sx) >= 3 and sx == T.squash(y.text) and abs(x.nx - y.nx) <= 0.012 and sum(T.squash(l.text) == sx for l in a) == 1 and sum(T.squash(l.text) == sx for l in b) == 1: return 1
    return 0


def _word(pages: list[Page], *numbers: int) -> str:
    """"page" when the pages (their numbers in `pages`, counted from 1) come from a PDF, else "picture": the person added pictures or a PDF, and the notes say which."""
    return "page" if all(pages[n - 1].pdf for n in numbers) else "picture"


def remove_overlaps(pages: list[Page]) -> tuple[int, list[str]]:
    removed = 0; notes: list[str] = []
    for i in range(1, len(pages)):
        a, b = items(pages[i - 1], repeated=True), items(pages[i]); k = find_overlap(a, b)
        if k:
            for x, y in zip(a[-k:], b[:k]):
                y.dup = True; removed += 1
                if x.block is not None and y.block is not None and y.block is not x.block and y.block.parent is None: y.block.parent = x.block
        elif a and b and find_overlap(b, a) >= 2: w = _word(pages, i, i + 1); notes.append(f"{w.capitalize()} {i + 1} looks like it comes before {w} {i}. Check the order.")
    notes += order_notes(pages, set(notes))
    return removed, notes


def _keys(pg: Page) -> set[str]:
    """What a picture can share with another: the first ten letters of each of its longer lines (a misread letter later in the line does not matter)."""
    return {k[:10] for k in (T.squash(l.text) for l in items(pg)) if len(k) >= 10}


def order_notes(pages: list[Page], said: set[str]) -> list[str]:
    """Pictures that are not next to each other but share lines are in the wrong order: the picture that is read after another one ends with the lines at which the first one starts ("3, 1, 2": the third
    picture is the first part of the chat), or two pictures that follow each other have other pictures between them. Neighbours that are turned the wrong way are said in `remove_overlaps`. Pictures that share no
    word with another are not compared, so the work stays small, and at most three notes are given."""
    out: list[str] = []
    if len(pages) < 3: return out
    its = [items(pg) for pg in pages]; keys = [_keys(pg) for pg in pages]
    for i in range(len(pages)):
        for j in range(i + 2, len(pages)):
            if len(out) >= 3: return out
            if not (keys[i] & keys[j]) or not its[i] or not its[j]: continue
            back, fwd = find_overlap(its[j], its[i]), find_overlap(its[i], its[j])
            if back >= 2 and fwd >= 2: continue                                                        # the same picture twice (it follows itself): that is not an order
            w = _word(pages, i + 1, j + 1)
            if back >= 2: note = f"{w.capitalize()} {j + 1} looks like it comes before {w} {i + 1}. Check the order."
            elif fwd >= 2: note = f"{w.capitalize()}s {i + 1} and {j + 1} follow each other, but other {w}s are between them. Check the order."
            else: continue
            if note not in said and note not in out: out.append(note)
    return out


def join_split_bubbles(pages: list[Page]) -> None:
    """A bubble cut by the end of one picture and finished at the top of the next (no repeated lines): the last bubble of a picture and the first of the next are one message when the picture ends where the bubble is
    cut, the next starts where it goes on, and the left edges and the sides agree."""
    for i in range(1, len(pages)):
        a, b = pages[i - 1], pages[i]
        if not a.blocks or not b.blocks or a.kind != "bubbles" or b.kind != "bubbles": continue
        last = max(a.blocks, key=lambda x: x.bottom); first = min(b.blocks, key=lambda x: x.top)
        if first.parent is not None or first.side != last.side or first.side == "unknown": continue
        med = max(a.med, b.med) or 1.0; end_gap = a.H - last.bottom; start_gap = first.top
        if end_gap + start_gap > 0.7 * med or a.keyboard or b.status_bar: continue
        if abs(first.L / b.W - last.L / a.W) > 0.02: continue
        prev_end = max(last.lines, key=lambda l: l.y1).text.rstrip(); next_start = min(first.lines, key=lambda l: l.y0).text.lstrip()
        if prev_end[-1:] in ".!?…" and next_start[:1].isupper() and end_gap + start_gap > 0.25 * med: continue
        first.parent = last


# ---- 4. sides -----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------

RIGHT_EDGE = 0.75               # a block that is right aligned ends at least this far to the right (a share of the width)
RIGHT_SPREAD = 0.1              # ... and the blocks that share that right edge start at places that differ by at least this much (right bubbles do: a short reply starts where its words start; a column does not)


def right_aligned(bl: list[Block], tol: float = 0.017) -> set[int]:
    """`id` of the blocks that are right aligned: three or more blocks end at the same place near the right edge and start at different places (the bubbles of the person who owns the phone: "Ok" and a long reply
    end in the same place). They are not a column of text, so their left edges must not be counted as one."""
    edge, n = _mode([b.nR for b in bl if b.nR >= RIGHT_EDGE], tol)
    if n < 3: return set()
    mine = [b for b in bl if b.nR >= RIGHT_EDGE and abs(b.nR - edge) <= tol]
    if max(b.nL for b in mine) - min(b.nL for b in mine) < RIGHT_SPREAD: return set()
    return {id(b) for b in mine}


def right_evidence(bl: list[Block], mode_L: float) -> list[Block]:
    """The blocks that show a right side: they end near the right edge and start well to the right of the common left edge; or (a long reply starts almost where the left bubbles start) they end clearly
    further right than the other blocks do."""
    rights = sorted(b.nR for b in bl); far = statistics.median(rights[:-1]) + 0.12 if len(rights) >= 3 else 2.0
    return [b for b in bl if b.nR >= 0.75 and (b.nL >= mode_L + 0.15 or (b.nR >= 0.85 and b.nL >= mode_L + 0.08 and b.nR >= far))]


def page_kind(pg: Page) -> str | None:
    """"table" (rows with a name or a time at the left), "columns" (columns of text, not a chat), "one_column" (everything starts at the same left edge) or "bubbles" (two sides); None when the page has too few
    bubbles to tell."""
    if sum(1 for b in pg.blocks if b.head is not None) >= 3: return "table"
    bl = [b for b in pg.blocks if b.head is None]
    if len(bl) < MIN_BLOCKS_FOR_KIND: return None
    for b in bl: b.nL, b.nR = b.L / pg.W, b.RS / pg.W
    texts = [l for l in _live(pg) if len(l.text) >= 2]; crowded = 0
    for r in _rows(texts, 0.5 * (pg.med or 1.0)):                                                  # lines side by side on one row: cells of a table or cards of a report, never two bubbles
        r = sorted(r, key=lambda l: l.x0)
        if len(r) >= 2 and any(b2.x0 - a.x1 > 0.015 * pg.W for a, b2 in zip(r, r[1:])): crowded += len(r)
    if texts and crowded >= 0.3 * len(texts): return "columns"
    tol = 0.02; centres: list[tuple[float, int]] = []; right = right_aligned(bl)
    for v in sorted(b.nL for b in bl if id(b) not in right):                                       # the left edges of the blocks that are not right aligned: a short reply on the right ("Ok") starts where its words start
        if centres and abs(v - centres[-1][0]) <= tol: c, n = centres[-1]; centres[-1] = ((c * n + v) / (n + 1), n + 1)
        else: centres.append((v, 1))
    big = [c for c in centres if c[1] >= max(4, 0.12 * len(bl))]
    if len(big) >= 3 and big[-1][0] - big[0][0] >= 0.3 and all(b.nR - b.nL <= 0.45 for b in bl if id(b) not in right and abs(b.nL - big[-1][0]) <= tol): return "columns"
    mode_L, nL = _mode([b.nL for b in bl], 0.017)
    if nL >= 0.8 * len(bl) and not right_evidence(bl, mode_L) and mode_L <= 0.4: return "one_column"
    return "bubbles"


def _edge_places(vals: list[float], tol: float) -> list[float]:
    """The places where these edges stand: the middle of each group of edges that are at most `tol` from the next."""
    vs = sorted(vals); groups: list[list[float]] = []
    for v in vs:
        if groups and v - groups[-1][-1] <= tol: groups[-1].append(v)
        else: groups.append([v])
    return [statistics.median(g) for g in groups]


def classify_sides(pages: list[Page]) -> None:
    """Sets `kind` of every page and `side` of every bubble."""
    for pg in pages:
        for b in pg.blocks: b.nL, b.nR = b.L / pg.W, b.RS / pg.W
    kinds = [k for k in (page_kind(pg) for pg in pages) if k]
    common = Counter(k for k in kinds if k != "table").most_common(1)[0][0] if any(k != "table" for k in kinds) else None
    for pg in pages:
        pg.kind = page_kind(pg) or common or ("one_column" if (not pg.blocks) else "bubbles")
    if not common and pages:
        allb = [b for pg in pages for b in pg.blocks if b.head is None]
        if len(allb) >= 4:
            m, n = _mode([b.nL for b in allb], 0.017)
            if n >= 0.8 * len(allb) and m <= 0.4 and not right_evidence(allb, m):
                for pg in pages: pg.kind = "one_column"
    for pg in pages:
        pg.narrow = bool(pg.blocks) and statistics.median(b.R / pg.W for b in pg.blocks) <= 0.75
        if pg.kind in ("one_column", "table"):
            for b in pg.blocks: b.side = "left"
        elif pg.kind == "columns":
            for b in pg.blocks: b.side = "unknown"
    bub = [pg for pg in pages if pg.kind == "bubbles"]
    pane: dict[int, tuple[float, float]] = {}; trusted = []
    for pg in bub:
        if len(pg.blocks) >= 4:
            lo, hi = min(b.nL for b in pg.blocks), max(b.nR for b in pg.blocks)
            if hi - lo >= 0.6: pane[pg.n] = (lo, hi); trusted.append((lo, hi))
    glo, ghi = (statistics.median(t[0] for t in trusted), statistics.median(t[1] for t in trusted)) if trusted else (0.0, 1.0)
    cl: list[float] = []; cr: list[float] = []; pending: list[Block] = []; tol = 0.017
    for pg in bub:
        lo, hi = pane.get(pg.n, (glo, ghi)); mid, zone = (lo + hi) / 2, SIDE_ZONE * (hi - lo)
        for b in pg.blocks:
            c = (b.nL + b.nR) / 2
            if c < mid - zone: b.side = "left"; cl.append(b.nL)
            elif c > mid + zone: b.side = "right"; cr.append(b.nR)
            else: pending.append(b)
    lcl = _edge_places(cl, tol); rcl = _edge_places(cr, tol)                                            # the places where the left edges of the bubbles on the left stand (a name above a bubble, outside it, starts a little to the left of the bubble: two places), and the right edges of those on the right
    for b in pending:
        el = any(abs(b.nL - c) <= tol * 1.5 for c in lcl); er = any(abs(b.nR - c) <= tol * 1.5 for c in rcl)
        if el and not er: b.side = "left"
        elif er and not el: b.side = "right"
        elif not lcl and rcl and not er: b.side = "left" if b.nL <= glo + 0.1 else "unknown"
        elif not rcl and lcl and not el: b.side = "right" if b.nR >= ghi - 0.1 else "unknown"
        else: b.side = "unknown"


NOTICE_CENTRE = 0.025           # a line of a notice is in the middle of the chat to within this share of its width (the text of a notice is centred in its box; a message that has a bubble of its own is not)


def drop_notices(pages: list[Page]) -> None:
    """A bubble in the middle with the same space on both sides, that fits neither side ("You created this group", "Messages are end-to-end encrypted"), is the app talking, not a person. It goes only when EVERY line of it is
    centred (a wide message of a person on the left, with an avatar, has a middle that is near the middle of the chat, but its lines start in one place and end in many), or when it starts like a notice of the app
    (`ocr_text.is_notice_start`). A notice that goes over several lines has centred lines, so each line is a block of its own: a short last line right under a line that was dropped goes too. A bubble that stands in the
    middle, has no side and is NOT taken for a notice stays and says "check this". The lines that went are counted for the note (`notice_note`)."""
    for pg in pages:
        if pg.kind != "bubbles": continue
        gone: Block | None = None; med = pg.med or 1.0; tol = max(NOTICE_CENTRE * pg.pw, 0.5 * med)
        for b in sorted(pg.blocks, key=lambda x: x.top):
            width = b.R - b.L; middle = abs((b.L + b.R) / 2 - pg.mid) <= 0.04 * pg.pw and b.L - pg.pane_left >= 0.1 * pg.pw and pg.W - b.R >= 0.1 * pg.pw
            rest = gone is not None and 0 <= b.top - gone.bottom <= 1.6 * med and width <= gone.R - gone.L + 1
            lone = b.side == "unknown" and middle and not b.sats and b.parent is None
            if lone and (width >= 0.2 * pg.pw or rest) and (all(abs(l.cx - pg.mid) <= tol for l in b.lines) or _notice_block(b)):
                for l in b.lines: _drop(pg, l, "notice")
                pg.blocks.remove(b); gone = b
            else:
                gone = None
                if lone: b.guess = True                                                                     # in the middle, no side and not a notice: kept, and the message says "check this"


def _notice_block(b: Block) -> bool:
    """The block starts like a notice of the app: its first line, or its first two lines read as one (a notice that is not centred wraps inside the phrase: "Messages and calls are end-to-end" / "encrypted ...")."""
    ls = [l.text for l in sorted(b.lines, key=lambda l: (l.y0, l.x0))]
    return T.is_notice_start(ls[0]) or (len(ls) >= 2 and (T.is_notice_start(" ".join(ls[:2])) or T.is_notice_start(" ".join(ls[:3]))))


def notice_note(pages: list[Page]) -> str | None:
    """One plain sentence for the person when lines were left out as notices of the app, with how many and where; None when none were."""
    got = [(pg.n, pg.dropped.get("notice", 0)) for pg in pages if pg.dropped.get("notice", 0)]
    if not got: return None
    n = sum(c for _p, c in got); where = _where(pages, [p for p, _c in got])
    return f"Felixa left out {n} {'line' if n == 1 else 'lines'} in the middle of {where}. {'It looks like a notice from the app, not a message.' if n == 1 else 'They look like notices from the app, not messages.'}"


def _where(pages: list[Page], ns: list[int]) -> str:
    """"picture 2", "pictures 1, 2 and 3", "page 4", or "some pictures" when there are many."""
    w = _word(pages, *ns); return f"{w} {ns[0]}" if len(ns) == 1 else (f"{w}s " + ", ".join(str(n) for n in ns[:-1]) + f" and {ns[-1]}" if len(ns) <= 6 else f"some {w}s")


def adopt_sides(pages: list[Page]) -> None:
    """A block that no edge can place (the reply under a quote, inside one bubble that the quote made wide) takes the side of the block just above or just below it when it starts at about the same left edge (the text of one
    bubble is left aligned) and is not wider than that block. The lines of a notice in the middle do not start there, so they are not taken. It is a guess, so the message says "check this"."""
    for pg in pages:
        if pg.kind != "bubbles": continue
        med = pg.med or 1.0; tol = max(0.011 * pg.W, 0.45 * med); known = [b for b in pg.blocks if b.side in ("left", "right")]
        for b in pg.blocks:
            if b.side != "unknown" or b.parent is not None: continue
            best, near = None, 0.0
            for o in known:
                gap = b.top - o.bottom if b.top >= o.bottom else o.top - b.bottom if o.top >= b.bottom else -1.0
                if gap < 0 or gap > 1.3 * med or abs(b.L - o.L) > 5 * tol or b.R > o.R + tol: continue
                if best is None or gap < near: best, near = o, gap
            if best is not None: b.side = best.side; b.guess = True


# ---- 5. names ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------

NAME_GAP = 1.4                  # the name of a group chat stands this far above the words of its bubble at most (in line heights): 1.3 or less on 338 of 339 names in pictures of 14 apps; a word that stands alone on the left is 1.6 or more from the next bubble on the left
NAME_SHIFT = 0.04               # and starts at most this far (a share of the width) from where the words start: at the edge of the bubble, or at the same place
NAME_SMALLER = 0.92             # the letters of a name are smaller than the letters of the words under it (the height of its box against the first line of the words)
NAME_SMALLER_MAX = 1.25         # a name that is read many times may be as big as the words (a box with a tail letter is taller)
NAME_SAME = 1.1                 # names of one style: not bigger than the words (a name with a tail letter has a box as tall as the words); at least two of them are smaller


def _inside_name(b: Block) -> bool:
    """A bubble whose first line is a name that is smaller than the words under it (the name inside the bubble, as WhatsApp and Telegram draw it)."""
    if len(b.lines) < 2 or b.side != "left" or b.parent is not None or b.head is not None: return False
    a, c = sorted(b.lines, key=lambda l: (l.y0, l.x0))[:2]
    return T.looks_like_name(a.text) and a.h <= NAME_SMALLER * b.slack * c.h


def _looks_like_document(pages: list[Page]) -> bool:
    """The strong signs of a document (see `document_score`: lines to the right margin, lists, labels, prices, headings with a block under each, short lines of all sizes) on the blocks of the one-column pages, before any name is
    joined. Three or more bubbles that start with a name in SMALLER letters than their words are the names of a group chat, not the headings of a page (a heading is as big as its text or bigger): those names do not count as headings."""
    small = lambda b: len(b.lines) >= 2 and b.parent is None and b.head is None and T.looks_like_name(sorted(b.lines, key=lambda l: (l.y0, l.x0))[0].text) and sorted(b.lines, key=lambda l: (l.y0, l.x0))[0].h <= 0.85 * sorted(b.lines, key=lambda l: (l.y0, l.x0))[1].h
    blocks = [b for pg in pages if pg.kind in ("bubbles", "one_column") for b in sorted(pg.blocks, key=lambda b: b.top)]
    named = sum(1 for b in blocks if small(b)) >= 3
    msgs = []
    for b in blocks:
        ls = sorted(b.lines, key=lambda l: (l.y0, l.x0)); who = None
        if named and small(b): who, ls = ls[0].text, ls[1:]
        msgs.append({"lines": ls, "who": who, "text": " ".join(l.text for l in ls), "page": b.page, "side": "left", "time": None})
    return bool(msgs) and document_score(pages, msgs, weak=False) >= DOC_SCORE


def join_names(pages: list[Page]) -> set[int]:
    """A name above a bubble that the layout kept as a message of its own: the name of a group chat that stands OUTSIDE the bubble (iMessage, Messenger, Google Messages), or inside it with a gap a little too wide
    (a name without a tail letter, "Omar", has a low box, so the gap to the words looks bigger than that of "Maya"). It is joined to the bubble under it, as its first line, when it is one short line that looks like a
    name with no time of its own, the bubble under it is on the left, starts where the name starts and is at most NAME_GAP lines away, and the letters of the name are not bigger than the words under it; and when
    there is a reason to believe it is a name and not a word somebody said: the same name is read at least twice (above a bubble, or as the first line of one), or three or more names of the pictures
    stand in one style (the same place, the same distance above their bubble, the same size), or the pictures already show three names above bubbles and this one is smaller than its words; and at least two
    different names are seen, or one name three times (one word that comes again twice is somebody who says it twice). A word that is said once on a page with no names is a message, as it was. Returns `id` of the bubbles that now start with a name."""
    cands: list[tuple[Page, Block, Block, float]] = []
    for pg in pages:
        if pg.kind not in ("bubbles", "one_column"): continue                                       # a page of bubbles of one person only has names above them too
        med = pg.med or 1.0; bl = sorted(pg.blocks, key=lambda b: b.top)
        for i, n in enumerate(bl):
            if len(n.lines) != 1 or n.sats or n.parent is not None or n.head is not None or n.side != "left": continue
            l = n.lines[0]
            if l.doubt or l.conf < 0.5 or not T.looks_like_name(l.text): continue
            nxt = next((b for b in bl[i + 1:] if b.top >= n.bottom - 0.2 * med), None)
            if nxt is None or nxt.side != "left" or nxt.parent is not None or nxt.head is not None or any(u.doubt for u in nxt.lines): continue
            below = nxt.top - n.bottom
            above = (n.top - max(b.bottom for b in bl[:i])) if i else 10 * med
            if below > NAME_GAP * med or above < 0.8 * below or abs(n.L - nxt.L) > NAME_SHIFT * pg.W: continue
            ratio = l.h / max(1.0, first_line(nxt).h)
            if ratio <= NAME_SMALLER_MAX: cands.append((pg, n, nxt, ratio))
    if not cands: return set()
    key = lambda c: T.fold(c[1].lines[0].text.lstrip("~ "))
    smaller = lambda c: c[3] <= NAME_SMALLER * (1.25 if c[0].tilt else 1.0); kinds = {pg.n: pg.kind for pg in pages}
    seen = Counter(key(c) for c in cands if smaller(c)); inside = [b for pg in pages for b in pg.blocks if _inside_name(b)]
    for b in inside: seen[T.fold(sorted(b.lines, key=lambda l: (l.y0, l.x0))[0].text.lstrip("~ "))] += 1
    take = [c for c in cands if seen[key(c)] >= 2]
    for pg in pages:                                                                                # a page whose bubbles carry names in one style (three or more of about the same size, at the same place, at the same distance above their bubble): a name that is said once is one too
        mine = [c for c in cands if c[0] is pg and c[3] <= NAME_SAME]
        if len(mine) < 3: continue
        med = pg.med or 1.0; feat = [((c[2].top - c[1].bottom) / med, (c[1].L - c[2].L) / pg.W, c[1].lines[0].h) for c in mine]
        g0, o0, h0 = (statistics.median(f[k] for f in feat) for k in range(3))
        like = [c for c, f in zip(mine, feat) if abs(f[0] - g0) <= 0.3 and abs(f[1] - o0) <= 0.012 and abs(f[2] - h0) <= 0.35 * h0]
        if len(like) >= 3 and sum(1 for c in like if smaller(c)) >= 2: take += [c for c in like if c not in take]
    strict = [c for c in cands if smaller(c)]
    if len(inside) + len(take) + sum(1 for c in strict if c not in take) >= 3:                       # names above bubbles are all over these pictures (some inside their bubble, some outside it): one more that is smaller than its words is a name too
        take += [c for c in strict if c not in take]
    people = Counter(key(c) for c in take) + Counter(T.fold(sorted(b.lines, key=lambda l: (l.y0, l.x0))[0].text.lstrip("~ ")) for b in inside)
    if len(people) < 2 and max(people.values(), default=0) < 3: take = []                           # one word that comes again twice and no other name: somebody who says it twice, not the names of the people of a group
    straight = Counter(key(c) for c in take if c[0].kind == "one_column") + Counter(T.fold(sorted(b.lines, key=lambda l: (l.y0, l.x0))[0].text.lstrip("~ ")) for b in inside if kinds.get(b.page) == "one_column")
    if straight and sum(1 for v in straight.values() if v >= 2) < 2 and not chat_chrome(pages) and _looks_like_document(pages): take = [c for c in take if c[0].kind != "one_column"]       # a page with everything at the left edge that LOOKS like a document: a heading is not a person unless two names come again (a CV, a menu or minutes have a heading each, once). A crop of a group chat in which only others write has the names of its senders once each, and no sign of a document: they stay names (wave 5)
    out: set[int] = set()
    for pg, n, b, _r in take:
        l = n.lines[0]; b.lines.insert(0, l); l.block = b; n.lines = []; pg.blocks.remove(n); out.add(id(b))
    for c in cands:
        if smaller(c) and c[1].lines: c[1].guess = True                                             # a short word above a bubble in smaller letters that nothing else shows to be a name: kept as a message, and the message says "check this"
    return out


def name_lines(pages: list[Page]) -> set[int]:
    """Names written above the text: the first line of a bubble that is a name. Returns `id(block)` of those bubbles. Two ways to be sure: the same name starts at least two bubbles and there are at least three such
    bubbles (a transcript: the name above what the person said), or on one page nearly all the bubbles that have two lines or more start with a name (at least four of them; or at least three when some name comes again in the
    pictures): a group chat, the name above each bubble on the left. Bubbles on the right are the phone's owner and have no name above them."""
    pool = [b for pg in pages for b in pg.blocks if len(b.lines) >= 2 and b.parent is None and b.head is None and b.side != "right" and pg.kind != "columns"]
    cands = [(b, first_line(b).text) for b in pool if T.looks_like_name(first_line(b).text) and first_line(b).conf >= 0.5]
    freq = Counter(T.fold(t) for _b, t in cands); names = {k for k, c in freq.items() if c >= 2}
    if len(names) < 2 and not chat_chrome(pages) and _looks_like_document(pages):                       # on a page where everything starts at the left edge AND that looks like a document, a heading is not a person: the names must come again (two people who each write more than once), as in a transcript. A CV, a menu or minutes have a heading each, once.
        straight = {pg.n for pg in pages if pg.kind == "one_column"}; cands = [c for c in cands if c[0].page not in straight]
        freq = Counter(T.fold(t) for _b, t in cands); names = {k for k, c in freq.items() if c >= 2}
    chosen = {id(b) for b, t in cands if T.fold(t) in names}
    if len(chosen) >= 3 and len(names) <= 8 and len(chosen) >= 0.25 * len(pool):
        for pg in pages:                                                                                # on a page where most bubbles carry a name, a person who writes once has a name above the bubble too
            here = [b for b in pool if b.page == pg.n]; have = [b for b in here if id(b) in chosen]
            if len(have) >= 3 and len(have) >= 0.6 * len(here): chosen |= {id(b) for b, _t in cands if b.page == pg.n}
        return chosen
    out: set[int] = set()
    for pg in pages:
        here = [b for b in pool if b.page == pg.n]; named = [b for b, _t in cands if b.page == pg.n]
        if (len(named) >= 4 and len(named) >= 0.8 * len(here)) or (names and len(named) >= 3 and len(named) >= 0.6 * len(here)): out |= {id(b) for b in named}
    return out


# ---- 6. the messages ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------

def tidy(text: str) -> str:
    """Small clean-ups of what the reader gets wrong all the time: a lone bar between words is a capital I."""
    text = re.sub(r"(?<=\s)\|(?=\s)", "I", text)
    text = re.sub(r"^\|(?=\s)", "I", text)
    text = re.sub(r"(?<![\w|])\|(?=['’]\w)", "I", text)                                            # "|'m" is "I'm"
    return re.sub(r"(?<![\w|])\|(?=[a-zà-ÿ]{2})", "I ", text)                                      # "|just" is "I just" (the space was lost)


def starts_like_name(b: Block, lines: list[Ln], texts: list[str]) -> bool:
    """The bubble starts with a short line that looks like a name: a name above the words that was not taken for one (a name alone in its line, or over a longer line). Such a bubble has a sender of its own."""
    if b.side != "left" or not texts or not T.looks_like_name(texts[0]): return False
    if len(lines) == 1: return True
    return len(texts) >= 2 and len(texts[0].split()) <= 2 and ((lines[0].x1 - lines[0].x0) <= 0.6 * (lines[1].x1 - lines[1].x0) or lines[0].h <= NAME_SMALLER * b.slack * lines[1].h)


def assemble(pages: list[Page], today: date, mode: str, names: set[int]) -> list[dict]:
    """The messages in reading order. `mode` is "bubbles" (sides), "header" (Name  10:42 above each message) or "prefix" (Name: text)."""
    nums = [l.label["num"] for pg in pages for l in pg.labels if l.label and l.label.get("num")]
    day_first = not any(n[1] > 12 and n[0] <= 12 and n[3] != 4 for n in nums)
    cur_date: date | None = None; cur_time: tuple | None = None; out: list[dict] = []; last_who: str | None = None; last_side: str | None = None; by_block: dict[int, dict] = {}
    label_names = {T.fold(first_line(b).text.lstrip("~ ")) for pg in pages for b in pg.blocks if id(b) in names}
    speakers = {T.fold(h[0].lstrip("~ ")) for pg in pages for b in pg.blocks for h in [T.split_header(first_line(b).text)] if h} if mode == "header" else set()       # the names that have a header of their own on these pages
    for pg in pages:
        head_only: Block | None = None; head_time: tuple | None = None; head_bare = False           # the block before this one when it was nothing but a name and a time, that time, and whether it had no time
        events = sorted([(l.y0, 0, l) for l in pg.labels if not l.dup] + [(b.top, 1, b) for b in pg.blocks], key=lambda e: (e[0], e[1]))
        for _y, kind, ev in events:
            if kind == 0:
                lab = ev.label; d = T.resolve_date(lab, today, day_first)
                if d is not None: cur_date = d
                if lab.get("time"): cur_time = lab["time"]
                elif d is not None or lab.get("rel"): cur_time = None
                continue
            b: Block = ev; lines = [l for l in sorted(b.lines, key=lambda l: (l.y0, l.x0)) if not l.dup]
            if not lines: continue
            if mode != "bubbles" and all(l.doubt for l in lines): continue                           # in a list of names and times a lone line at the top is the title of the page, not a message
            texts = [l.text for l in lines]; own = b.sats[-1].time if b.sats else None; who = None; continued = b.parent is not None; lost = False; head = None; carried = False
            if pg.bubble_time and not own and not continued:
                tail = T.split_time_tail(texts[-1])
                if tail: texts[-1], own = tail[0], tail[1]
            if b.head is not None and not continued:                                                  # the label of a row of a table: a name, or a time or a date
                hl = b.head.text; lab = T.parse_label(hl)
                if b.head.time: own = b.head.time
                elif lab: own = lab.get("time") or own; hd = T.resolve_date(lab, today, day_first); cur_date = hd if hd is not None else cur_date
                elif T.looks_like_name(hl): who = hl.lstrip("~ ").strip()
                else: head = hl                                                                       # a heading that is not a name: kept, in case the whole column turns out to be headings (labels_not_people)
            unsure = False                                                                           # a name that nothing in the picture says belongs to this message
            if mode == "header":
                h = T.split_header(texts[0]) if not continued else None
                if h:
                    who = h[0]; texts = texts[1:]; lab = T.parse_label(h[1]); own = (lab["time"] if lab and lab.get("time") else None) or T.time_of(h[1])
                    hd = T.resolve_date(lab, today, day_first) if lab else None
                    if hd is not None: cur_date = hd
                elif who is None and not continued:
                    first = T.fold(texts[0].lstrip("~ ").strip())
                    if len(lines) == 1 and first in speakers and T.looks_like_name(texts[0]): who = texts[0].lstrip("~ ").strip(); texts = []; unsure = True        # the name of a person who has a header elsewhere, alone in its line: the header of what stands under it
                    elif head_only is not None and under_header(pg, head_only, b): who = last_who; own = own or head_time; unsure = head_bare          # the text right under the header of its own: it has the time of the header
                    elif len(lines) >= 2 and first in speakers and T.looks_like_name(texts[0]): who = texts[0].lstrip("~ ").strip(); texts = texts[1:]; unsure = True             # the name of a person who has a header elsewhere, but not here: it is theirs, and says "check this"
                    elif starts_like_name(b, lines, texts): last_who = None; unsure = True                # a name-like first line that nothing explains: never give the message to the person before it
                    else: who = last_who; carried = True                                                 # Slack and Teams write the header once for a run of messages: the person before it goes on. A guess, so "check this"
                elif who is None: who = last_who; carried = True
            elif mode == "prefix":
                sp = T.split_prefix(texts[0]) if not continued else None
                if sp: who, texts[0] = sp
                elif who is None: who = last_who; carried = True                                         # a line with no "Name:" goes on with the person before it: a guess, so "check this"
            elif who is None and b.side != "right" and (names or label_names):
                if id(b) in names and not continued and len(lines) >= 2: who = texts[0].lstrip("~ ").strip(); texts = texts[1:]
                elif len(lines) == 1 and not continued and b.side == "left" and T.looks_like_name(texts[0]) and T.fold(texts[0].lstrip("~ ")) in label_names: who = texts[0].lstrip("~ ").strip(); texts = []; lost = True
                elif last_side != "right" and last_who and not continued:
                    if starts_like_name(b, lines, texts): last_who = None                                  # a bubble that starts with a name that was not recognised is not the one before it: never give it that name
                    else: who = last_who; carried = True                                                  # the name of the bubble before: WhatsApp and Telegram write a name once for a run of bubbles. It is a guess, so the message says "check this"
            maybe = (mode == "bubbles" and who is None and not continued and len(lines) >= 2 and len(texts) >= 2 and len(texts[0].split()) <= 2 and T.looks_like_name(texts[0])
                     and ((lines[0].x1 - lines[0].x0) <= 0.6 * (lines[1].x1 - lines[1].x0) or lines[0].h <= NAME_SMALLER * b.slack * lines[1].h))     # a short name-like first line over a longer one, or in smaller letters than the line under it: a name above the text that was not recognised as one, or the name of the person a reply quotes
            if who: last_who = who
            head_only = b if (mode == "header" and not texts and not continued and len(lines) == 1) else None; head_time = own if head_only is not None else None; head_bare = head_only is not None and own is None and unsure
            if mode == "bubbles" and b.side == "right": last_who = None
            last_side = b.side
            text = re.sub(r"\s+", " ", " ".join(t for t in texts if t)).strip()
            if continued:                                                                            # the bubble goes on from the picture before: its text is added to that message
                owner = b.parent
                while owner.parent is not None: owner = owner.parent
                prev = by_block.get(id(owner))
                if prev is not None:
                    prev["text"] = (prev["text"] + " " + text).strip()[:MAX_MESSAGE_CHARS]; prev["lines"] += lines; prev["conf"] = min(prev["conf"], min(l.conf for l in lines)); by_block[id(b)] = prev; continue
            if not text and not lost: continue
            use = own
            if use is None and cur_time is not None: use, cur_time = cur_time, None                     # "Today 5:58 PM" is the time of the first message under it; the next ones have no time of their own
            m = {"side": b.side, "who": who, "text": tidy(text)[:MAX_MESSAGE_CHARS], "time": use, "date": cur_date, "lines": lines, "conf": 0.0 if lost else min(l.conf for l in lines), "page": b.page, "kind": pg.kind, "narrow": pg.narrow, "guess": b.guess or maybe or carried or unsure or any(l.doubt for l in lines), "head": head}
            out.append(m); by_block[id(b)] = m
    return out


def name_sides(msgs: list[dict], only: set[int] | None = None) -> dict:
    """With names on the messages (a list or a transcript), the first person is "left" and the second "right"; with more people everyone is "left". Messages that have no name stay "unknown". Returns the names."""
    order: list[str] = []
    for m in msgs:
        if only is not None and id(m) not in only: continue
        if m["who"] and m["who"] not in order: order.append(m["who"])
    for m in msgs:
        if only is not None and id(m) not in only: continue
        m["side"] = "unknown" if not m["who"] else ("right" if len(order) == 2 and m["who"] == order[1] else "left")
    return {"left": order[0] if len(order) == 2 else None, "right": order[1] if len(order) == 2 else None}


NAME_EDIT_MIN = 4               # names shorter than this are never merged (one letter is a quarter of them: "Ann" and "Ana" are two people)
NAME_EDIT_RARE = 2              # a name is a misreading of another one only when it is said this often or less, or in 40 percent of the cases of the other or less


def _one_edit(a: str, b: str) -> bool:
    """True when two texts are one edit apart: one letter changed, added or left out."""
    if a == b or abs(len(a) - len(b)) > 1: return False
    if len(a) == len(b): return sum(1 for x, y in zip(a, b) if x != y) == 1
    if len(a) > len(b): a, b = b, a
    i = 0
    while i < len(a) and a[i] == b[i]: i += 1
    return a[i:] == b[i + 1:]


def header_members(pages: list[Page]) -> set[str]:
    """The names a group chat lists under its title ("Maya, Omar, You"), folded: the surest spelling of the people of the chat when the same name was read in two ways."""
    out: set[str] = set()
    for pg in pages:
        for l in pg.lines:
            m = re.fullmatch(r"(.{1,60}), You", l.text.strip()) if l.role == "gone" and l.why == "header" else None
            if m: out |= {T.fold(x.strip()) for x in m.group(1).split(",") if x.strip()}
    return out


def merge_close_names(msgs: list[dict], members: set[str] | None = None) -> int:
    """A name that the reader got wrong by one letter ("Mayar" for "Maya") is not a second person. Names that are one edit apart (at least four letters each), the rarer one said twice at most or in 40 percent of the
    cases of the other, are made the same name: the one of the header's list of members if there is one, else the one that is said more often, else the shorter one. Nothing says which spelling is right, so every
    message of the merged names says "check this". Returns how many messages were changed or marked."""
    count: Counter = Counter(); shown: dict[str, Counter] = {}
    for m in msgs:
        if m["who"] and m["kind"] != "table": f = T.fold(m["who"]); count[f] += 1; shown.setdefault(f, Counter())[m["who"]] += 1
    keys = sorted(k for k in count if len(k) >= NAME_EDIT_MIN); group: dict[str, str] = {k: k for k in keys}
    def root(k: str) -> str:
        while group[k] != k: group[k] = group[group[k]]; k = group[k]
        return k
    for i, a in enumerate(keys):
        for b in keys[i + 1:]:
            lo, hi = sorted((count[a], count[b]))
            if _one_edit(a, b) and (lo <= NAME_EDIT_RARE or lo <= 0.4 * hi): group[root(a)] = root(b)
    clusters: dict[str, list[str]] = {}
    for k in keys: clusters.setdefault(root(k), []).append(k)
    pick: dict[str, tuple[str, bool]] = {}
    for ks in clusters.values():
        if len(ks) < 2: continue
        known = [k for k in ks if k in (members or ())]; best = sorted(known or ks, key=lambda k: (-count[k], len(k), k))[0]
        for k in ks: pick[k] = (shown[best].most_common(1)[0][0], len(known) == 1)                   # True: the list of members of the header says which spelling is right
    n = 0
    for m in msgs:
        got = pick.get(T.fold(m["who"])) if m["who"] and m["kind"] != "table" else None
        if got is None: continue
        if got[1] and m["who"] == got[0]: continue                                                  # spelled as the header spells it: nothing to ask
        m["who"] = got[0]; m["guess"] = True; n += 1
    return n


def mark_foreign_names(msgs: list[dict]) -> int:
    """A line of a message that is, word for word, the name of ANOTHER person of the chat and has more lines after it: the name above the next bubble was read into this one (two bubbles that were joined, or a name
    that did not stand where a name stands). The words of two people may be in one message, so it says "check this". Names are those of the other messages; two people at least. Returns how many were marked."""
    people = {T.fold(m["who"].lstrip("~ ")) for m in msgs if m["who"]}
    if len(people) < 2: return 0
    n = 0
    for m in msgs:
        mine = T.fold(m["who"].lstrip("~ ")) if m["who"] else None; ls = sorted(m["lines"], key=lambda l: (l.y0, l.x0))
        if any(T.fold(l.text.lstrip("~ ").strip()) in people and T.fold(l.text.lstrip("~ ").strip()) != mine and i + 1 < len(ls) for i, l in enumerate(ls)) and not m.get("guess"): m["guess"] = True; n += 1
    return n


def suggest_names(pages: list[Page]) -> dict:
    c = Counter(T.fold(t) for pg in pages for t in set(pg.titles) if T.looks_like_name(t) and not T.is_generic_title(t)); left = None
    if c:
        top = c.most_common(1)[0][0]; left = next((t for pg in pages for t in pg.titles if T.fold(t) == top), None)
    return {"left": left.strip("~ ").strip() if left else None, "right": None}


def _said_to_someone(text: str) -> bool:
    """A text that somebody says to somebody: a question, a greeting, thanks, "ok", a sentence with I, you or we in it, or a word that people send alone ("yes", "fine"). The words of a form or a report are values."""
    t = text.strip()
    return bool(t) and (not H.value_like(t) or T.fold(t.strip(" .!\u2026")) in T._STOP)


def labels_not_people(msgs: list[dict], mode: str) -> bool:
    """True when the "names" that a table or "Label: text" lines gave are headings and not people: three or more different ones of which fewer than two come again (when one of them is a word of a form or a document,
    or when most of the texts are values and not said to anyone: C-05, a transcript of three or four people who say "are we still on for Friday?" to each other is a conversation although only one of them writes twice),
    or six or more of which nearly all are used once (the field names of a report, the headings of a table). A conversation has a few people who each write more than once. Names that a chat app draws (above a
    bubble, "Name  10:42") are not asked."""
    rows = [m for m in msgs if (m["who"] or m["head"]) and (mode == "prefix" or m["kind"] == "table")]; got = Counter(m["who"] or m["head"] for m in rows)
    if len(got) >= 3 and sum(1 for c in got.values() if c >= 2) < 2:                                       # three headings or more and fewer than two of them come again: nobody talks ...
        said = sum(1 for m in rows if _said_to_someone(m.get("text") or "")); values = said < 0.5 * len(rows)
        if any(H.fieldish(n) for n in got) or (values and not (said >= 1 and any(c >= 2 and T.looks_like_name(n) and not H.fieldish(n) for n, c in got.items()))): return True      # ... unless the texts are talk: names of people who each say something to the others stay people. One name that comes again and is no word of a form, with at least one line that is said to somebody (a question, a greeting), is a person who writes twice: the short answers ("Home", "Seven") around it are speech (wave 5). Values only ("Ann: 4", "Ben: low") stay a form
    return len(got) >= LABELS_MIN and sum(1 for c in got.values() if c == 1) >= LABELS_ONCE * len(got)


DOC_RIGHT = 0.88                # a line that ends this far to the right (a share of the width) is a paragraph: a bubble of a phone stops at 0.78 to 0.84
DOC_SCORE = 2                   # a document needs this many points (a strong sign is 2, a weak one is 1)
_LABEL_LINE = re.compile(r"^[^\W\d_][^\n:]{0,30}:(?:\s+\S|\s*$)")                                  # "Serves: 4", "Action: Ann will ...", "Ingredients:"
_LIST_LINE = re.compile(r"^\s*(?:[-\u2022*\u00b7\u2013\u2014\u25aa\u25cf\u25cb]|\(?\d{1,2}[.)]|[A-Za-z][.)])\s+\S")      # "- milk", "1. Mix", "a) first"
_LEADER = re.compile(r"\.{4,}|\u2026{2,}|(?:\.\s){3,}")                                                # "Tea ........ 2.50"
_HEADING_LINE = re.compile(r"^#{1,4}\s+\S")                                                           # "# Install" (a page of notes or of a program)
_PROMPT_LINE = re.compile(r"^\s*(?:[$>]\s+\S|(?:pip|npm|git|cd|ls|sudo|python|node)\s+\S)")                  # "$ ls", "pip install x"
_PRICE_END = re.compile(r"(?:^|\s)[$\u20ac\u00a3]?\s?\d{1,4}[.,]\d{2}\s?[$\u20ac\u00a3]?$")


def _only_figures(text: str) -> bool:
    """A text of figures and signs only ("60.00", "231.00", "12 %", "1,200"): the column of amounts of an invoice, not something somebody wrote."""
    t = text.strip()
    return bool(t) and not any(c.isalpha() for c in t) and any(c.isdigit() for c in t) and len(t) >= 3 and bool(re.fullmatch(r"[\d\s.,:%€$£+\-]+", t))


def chat_chrome(pages: list[Page]) -> bool:
    """True when the pictures have something of a chat app around the messages: times inside the bubbles, a header such as "Marcus >", the box you type in, "Delivered", a keyboard, the ticks of a sent message, a line
    under the header such as "online". (No message is looked at: this is asked before the names are decided.)"""
    if any(pg.bubble_time or pg.chevron or pg.keyboard or any(pg.dropped.get(k) for k in ("input", "note", "keyboard")) for pg in pages) or sum(pg.dropped.get("tick", 0) for pg in pages) >= 2: return True
    return any(l.role == "gone" and l.why == "header" and T.is_header_subtitle(l.text) for pg in pages for l in pg.lines)


def chat_evidence(pages: list[Page], msgs: list[dict], names: bool = True) -> bool:
    """True when something in the pictures shows a chat and not a page: a message on the right, times in the bubbles, the box you type in, a note such as "Delivered", the ticks of a sent message, a line under the
    header such as "online", a header such as "Marcus >", or names that come again. A page of a document has none of these. `names` False leaves out the last sign, the weakest: the headings of a menu or a list
    were taken for names, and a heading that comes twice is a "name that comes again" (see `finish`)."""
    sides = Counter(m["side"] for m in msgs if not (m["side"] == "right" and _only_figures(m["text"])))                  # a column of prices or figures at the right of a page is not a chat
    if sides["right"] >= 2 or (sides["right"] and sides["left"]) or sum(1 for m in msgs if m["time"]) >= 2: return True                  # messages on the right (a lone one says nothing: a page with one paragraph is "on the right" when it stands a little to the right)
    if chat_chrome(pages): return True
    who = Counter(m["who"] for m in msgs if m["who"])
    return names and len(who) >= 2 and max(who.values()) >= 2


def _ragged(lines: list[Ln]) -> bool:
    """Three lines or more one under the other that are short and of all sizes, or that each start with a capital in the middle of a sentence: a list, a timetable, a column of figures. The lines of a paragraph that wraps
    are all as wide as the widest one but the last, and start with a small letter unless the sentence before ended."""
    if len(lines) >= 2 and T.looks_like_name(lines[0].text) and lines[0].x1 - lines[0].x0 < 0.6 * (lines[1].x1 - lines[1].x0): lines = lines[1:]            # the name of the person above the words of a bubble is not a line of the list
    if len(lines) < 3: return False
    ws = [l.x1 - l.x0 for l in lines]; top = max(ws); ended = sum(1 for l in lines[:-1] if l.text.rstrip()[-1:] in ".!?\u2026")       # short lines that each end a sentence are bubbles of one person that stand close together
    if sum(1 for w in ws[:-1] if w < 0.7 * top) >= 0.5 * (len(ws) - 1) and ended < 0.5 * (len(ws) - 1): return True
    starts = sum(1 for a, b in zip(lines, lines[1:]) if b.text[:1].isupper() or b.text[:1].isdigit()) if all(not a.text.rstrip()[-1:] in ".!?:" for a in lines[:-1]) else 0      # every line starts with a capital although the one before did not end a sentence: items of a list, not the lines of a paragraph
    return starts >= max(2, 0.75 * (len(lines) - 1))


def _heading_starts(msgs: list[dict]) -> int:
    """How many different headings stand once at the start of a message that has more lines under it and no name of a person: a short first line of one to three words that looks like a name, shorter or smaller than
    the line under it ("Experience", "Breakfast", "Skills"). The same heading twice is a person who writes twice and is not counted."""
    firsts = []
    for i, m in enumerate(msgs):
        ls = sorted(m["lines"], key=lambda l: (l.y0, l.x0))
        if m["who"]: continue
        if len(ls) >= 2:
            a, b = ls[0], ls[1]
            if T.looks_like_name(a.text) and len(a.text.split()) <= 3 and ((a.x1 - a.x0) <= 0.6 * (b.x1 - b.x0) or a.h <= NAME_SMALLER * b.h): firsts.append(T.fold(a.text))
        elif len(ls) == 1 and i + 1 < len(msgs) and len(msgs[i + 1]["lines"]) >= 2 and T.looks_like_name(ls[0].text) and len(ls[0].text.split()) <= 3:        # a heading that is a block of its own, and a paragraph (two lines or more) right under it at the same left edge
            nxt = sorted(msgs[i + 1]["lines"], key=lambda l: (l.y0, l.x0))
            if msgs[i + 1]["page"] == m["page"] and abs(nxt[0].x0 - ls[0].x0) <= 0.02 * ls[0].W and 0 <= nxt[0].y0 - ls[0].y1 <= 2.0 * max(ls[0].h, 1.0) and (ls[0].x1 - ls[0].x0) <= 0.6 * max(l.x1 - l.x0 for l in nxt): firsts.append(T.fold(ls[0].text))
    return sum(1 for n in Counter(firsts).values() if n == 1)


def document_score(pages: list[Page], msgs: list[dict], weak: bool = True, labels: bool = True) -> int:
    """How much the pictures look like a document (a recipe, a CV, minutes, a list, a menu, a report, an article) and not like the bubbles of one person: 2 points for each strong sign, 1 for each weak one.
    Strong: the lines go to the right margin (a bubble does not); lines that start like "Date: ..." or "Serves: 4"; a list with bullets or numbers; dotted leaders or prices at the end of the lines; a column of
    headings at the left; short lines of all sizes under each other (a list, a poem); headings or commands of a page of notes or of a program. Weak: long paragraphs (four lines or more in a message, or twenty words) and a page that is not shaped like a phone and has no status bar."""
    lines = [l for m in msgs for l in m["lines"]]
    if not lines: return 0
    score = 0; words = sorted(len(m["text"].split()) for m in msgs); n = len(msgs)
    if any(max(l.x1 / l.W for l in m["lines"]) >= DOC_RIGHT for m in msgs): score += 2
    lab = sum(1 for l in lines if _LABEL_LINE.match(l.text)); lst = sum(1 for l in lines if _LIST_LINE.match(l.text))
    if labels and (lab >= 3 or (lab >= 2 and lab >= 0.35 * len(lines))): score += 2
    if lst >= 3 or (lst >= 2 and lst >= 0.35 * len(lines)): score += 2
    lead = sum(1 for l in lines if _LEADER.search(l.text)); price = sum(1 for l in lines if _PRICE_END.search(l.text))
    if lead >= 3 or (price >= 3 and price >= 0.6 * len(lines)): score += 2
    if any(pg.dropped.get("sidebar") for pg in pages): score += 2
    if any(_ragged(m["lines"]) for m in msgs): score += 2
    if sum(1 for l in lines if _HEADING_LINE.match(l.text)) >= 2 or sum(1 for l in lines if _PROMPT_LINE.match(l.text)) >= 3: score += 2
    if _heading_starts(msgs) >= 2: score += 2                                                           # a short heading each time and a different block of lines under it (a CV, a menu, minutes, a recipe): a person does not start every message with a name of a thing that is said once
    if not weak: return score                                                                           # only the strong signs (the weak ones alone are a laptop screenshot of a chat with long messages as well)
    nl = sorted(len(m["lines"]) for m in msgs)
    if nl[n // 2] >= 4 or nl[-1] >= 8 or words[n // 2] >= 20: score += 1
    if all(not pg.status_bar and pg.H < 1.6 * pg.W for pg in pages): score += 1
    if all(pg.pdf for pg in pages): score += 1                                                           # a PDF of pages, with nothing in it of a chat app (see `chat_evidence`)
    return score


TEXT_SMALL = 0.026              # the height of a line against the width of the page: 0.02 on a page of a document (A4), 0.035 to 0.045 for the text of a chat on a phone
BUBBLE_GAP = 0.9                # the room between two bubbles of a chat is wider than this many line heights (1.0 to 1.9 on every design drawn; the lines of a list, a flyer or a poem stand at 0.5 to 0.8)


def _wrapped(lines: list[Ln]) -> bool:
    """The lines of one paragraph that wraps: every line but the last is as wide as the widest (the next word did not fit). The lines of a list or a poem are of all lengths."""
    ws = [l.x1 - l.x0 for l in lines]
    return len(ws) >= 2 and all(w >= 0.85 * max(ws) for w in ws[:-1])


def _document_sign(msgs: list[dict]) -> bool:
    """Lines that go to the right margin (a bubble stops at 0.78 to 0.84 of the width) or a list of short lines of all sizes."""
    return any(max(l.x1 / l.W for l in m["lines"]) >= DOC_RIGHT or _ragged(m["lines"]) for m in msgs if m["lines"])


def spaced_as_text(msgs: list[dict]) -> bool:
    """True when the messages stand one under the other as the lines of a page of text do (the letters are as small as those of a document, TEXT_SMALL; or the middle gap from the last line of one to the first line of
    the next is at most BUBBLE_GAP line heights), and not as bubbles, which have room round their words. One message has no gap to look at: it is "spaced as text" when it is three lines or more that do not wrap (a list, a poem), and not when it is a paragraph that wraps (a bubble
    with a long message). `msgs` are the messages as `assemble` gives them (with their `lines`)."""
    sizes = [l.h / max(1, l.W) for m in msgs for l in m["lines"]]
    small = bool(sizes) and statistics.median(sizes) <= TEXT_SMALL                                                                 # the letters are as small as those of a page of a document (but so are those of a chat on a wide desktop window: the room round the words has the last word)
    gaps = []
    for a, b in zip(msgs, msgs[1:]):
        if a["page"] != b["page"] or not a["lines"] or not b["lines"]: continue
        la = max(a["lines"], key=lambda l: l.y1); fb = min(b["lines"], key=lambda l: l.y0)
        gaps.append((fb.y0 - la.y1) / max(1.0, (la.h + fb.h) / 2))
    if gaps:
        if statistics.median(gaps) <= BUBBLE_GAP: return True
        return small and _document_sign(msgs)          # room of bubbles round the words: a page of text only when small letters and a sign of a document (lines to the right margin, a list) go with it
    if small and _document_sign(msgs): return True
    if len(msgs) == 1:
        ls = sorted(msgs[0]["lines"], key=lambda l: (l.y0, l.x0)); return len(ls) >= 3 and not _wrapped(ls)
    return False


def chat_like(msgs: list[dict], doc: bool = False, evidence: bool = True, tight: bool = True, sheet: bool = False) -> bool | None:
    """Is there a sign of a conversation? True when messages sit on both sides, or on one side only (one person's bubbles), or a few named people each write more than once. False when there is none of that (a report,
    a table, columns of text) or when the pictures have only one side, no sign of a chat app and the look of a document (`doc`, see `document_score`: long paragraphs, lists, headings), at any number of messages.
    None when there are too few messages to say, unless they are all on one side, nothing shows a chat app (`evidence`) and they stand as the lines of a page of text (`tight`, see `spaced_as_text`): then it is False, so
    that a short page of notes, a flyer or a poem is asked about too. A short page of one side whose messages have the room of bubbles round them is the crop of a chat (it was never asked about before): None.
    The page uses it to ask "This may not be a chat" before it shows the text; the person can always go on."""
    if doc: return False
    if len(msgs) < VERDICT_MIN: return False if msgs and not evidence and tight and len({m["side"] for m in msgs} & {"left", "right"}) <= 1 else None
    sides = Counter(m["side"] for m in msgs); placed = sides["left"] + sides["right"]
    if sides["left"] >= 1 and sides["right"] >= 1 and placed >= 4: return True
    who = Counter(m["who"] for m in msgs if m["who"])
    if 2 <= len(who) <= 8 and sum(who.values()) >= 4 and max(who.values()) >= 2: return True
    if placed >= 4 and placed >= 0.5 * len(msgs):
        return not (tight and not evidence and sheet and len({m["side"] for m in msgs} & {"left", "right"}) <= 1)          # one side only, nothing of a chat app, the lines stand one under the other like the lines of a page of text and the pictures are shaped like a sheet, taller than wide (`sheet`: a CV or a letter in larger type; a desktop window is wider than tall): asked, as a short page is (R3C-PIC-1)
    return False


def fold_names_back(msgs: list[dict]) -> int:
    """Puts the "names" that are really headings back into the words of their message (the name line was cut from the text when it was taken for the name of the sender) and takes the name away: nobody is made out of a
    heading. A name that only goes on from the message before (nothing was cut) is taken away. Returns how many messages had a name."""
    n = 0
    for m in msgs:
        if not m["who"]: continue
        first = min(m["lines"], key=lambda l: (l.y0, l.x0)).text.lstrip("~ ").strip() if m["lines"] else ""
        if first and T.fold(first) == T.fold(m["who"].lstrip("~ ").strip()): m["text"] = f"{m['who']} {m['text']}".strip()[:MAX_MESSAGE_CHARS]
        m["who"] = None; n += 1
    return n


def finish(pages: list[Page], msgs: list[dict], layout: str, suggested: dict, lines_total: int, overlaps: int, notes: list[str]) -> dict:
    ev = chat_evidence(pages, msgs)
    doc = (bool(msgs) and not ev and document_score(pages, msgs) >= DOC_SCORE) or (not msgs and lines_total > 0)      # words were read and not one message came out of them (a photo of a page of text, every line in the middle of it): not a chat
    if not doc and msgs and ev and not chat_evidence(pages, msgs, names=False) and layout != "named":                   # names that come again are all that speaks for a chat: a menu or a price list whose headings were taken for names (V3-P3)
        bare = [dict(m, who=None) for m in msgs]
        if document_score(pages, bare, weak=False, labels=False) >= DOC_SCORE: doc = headings = True
    if doc and msgs and layout != "named" and any(m["who"] for m in msgs): fold_names_back(msgs)                                  # a page of bubbles that is a document has no people: the heading goes back into the words (a list or a transcript with names is left as it is: its names are the lines "Name: text")
    out = []; timed = iso_n = low = 0
    small = T.small_first_letter([m["text"] for m in msgs])                                       # a message that starts with a small letter in a chat of capitals: a lost "I", or half a bubble
    for i, m in enumerate(msgs, 1):
        t = None
        if m["time"] and m["date"]: t = datetime(m["date"].year, m["date"].month, m["date"].day, m["time"][0], m["time"][1]).strftime("%Y-%m-%dT%H:%M:%S"); iso_n += 1
        elif m["time"]: t = f"{m['time'][0]:02d}:{m['time'][1]:02d}"
        if t: timed += 1
        conf = round(float(m["conf"]), 2); low += conf < CHECK_BELOW
        boxes = [[l.page, round(l.nx, 4), round(l.ny, 4), round(l.nw, 4), round(l.nh, 4)] for l in m["lines"]]
        out.append({"n": i, "side": m["side"], "who": m["who"], "text": m["text"], "t": t, "confidence": conf, "check": bool(conf < CHECK_BELOW or T.suspicious(m["text"]) or T.misread(m["text"]) or small[i - 1] or m["kind"] == "columns" or m.get("guess")), "page": m["page"], "boxes": boxes})
    kind = "none" if not timed else ("date_and_time" if iso_n == timed else ("time_of_day" if iso_n == 0 else "mixed")); sides = Counter(m["side"] for m in out)
    verdict = chat_like(out, doc, ev, spaced_as_text(msgs), all(pg.H >= 1.2 * pg.W for pg in pages))
    if verdict is False: suggested = {"left": None, "right": None}                                       # nobody is proposed as the name of a person on a page that may not be a chat
    summary = {"pages": len(pages), "lines": lines_total, "messages": len(out), "low_confidence": int(low), "to_check": sum(1 for m in out if m["check"]), "overlaps_removed": overlaps, "times_found": timed, "times": kind,
               "sides": {"left": sides.get("left", 0), "right": sides.get("right", 0), "unknown": sides.get("unknown", 0)}, "layout": layout, "notes": notes, "dropped": dict(sum((p.dropped for p in pages), Counter())), "chat_like": verdict}
    return {"messages": out, "summary": summary, "suggested_names": suggested}


def build(raw_pages: list[dict], today: date | None = None) -> dict:
    """Pages in the order the person gave -> the messages (see `_build`). A short weekday after a name is a day only when two senders have it (see `ocr_text.short_days`)."""
    texts = [str(l.get("text") or "") for p in raw_pages for l in p.get("lines") or []]
    token = T.SHORT_DAYS.set(None)
    try:
        T.SHORT_DAYS.set(T.short_days(texts))
        return _build(raw_pages, today)
    finally: T.SHORT_DAYS.reset(token)


def _build(raw_pages: list[dict], today: date | None = None) -> dict:
    """Pages in the order the person gave -> {"messages": [...], "summary": {...}, "suggested_names": {"left", "right"}}. `raw_pages` is what `ocr.read_all` returns in "pages": [{"n", "width", "height", "lines"}]."""
    today = today or date.today()
    pages = [read_page(p, int(p.get("n") or i)) for i, p in enumerate(raw_pages, 1)]
    lines_total = sum(len(p.lines) for p in pages)
    for pg in pages: deskew(pg); strip_sidebar(pg); strip_chrome(pg); trim_avatar_letters(pg)
    repeat_headers(pages)                                                                            # the header of a scrolled chat that one picture lost and another kept
    for pg in pages: find_labels(pg); pg.gap = choose_gap(pg); find_row_labels(pg); pg.blocks = make_blocks(pg)
    blocks = [b for pg in pages for b in pg.blocks]
    pairs = {pg.n: header_pairs_with_words(pg) for pg in pages}; split_names = {id(a) for ps in pairs.values() for a, _s in ps}; split_times = {id(s) for ps in pairs.values() for _a, s in ps}        # a name and its time in two boxes on one row is a header too
    heads = [b for b in blocks if ((h := T.split_header(first_line(b).text)) is not None and _sender_name(h[0])) or id(first_line(b)) in split_names]; head_ids = {id(first_line(b)) for b in heads}          # (a day is not a sender: "Friday 10:30" is a plan of the week)
    starts = count_starts(pages, head_ids, split_times)
    head_lines = [l for pg in pages for l in pg.lines if l.role == "text" and (id(l) in split_names or ((h := T.split_header(l.text)) is not None and T.is_stamp(h[1])))]; inner = sum(1 for l in head_lines if id(l) not in head_ids)             # (a header with little room before it stands inside the block of the line above: it starts a message too)
    mode = "header" if (len(heads) >= 3 and len(heads) >= 0.5 * starts) or (len(head_lines) >= HEADER_SHARE * (starts + inner) and grouped_list(pages, head_lines, split_times)) else "bubbles"       # a list of names and times: half of its blocks are headers, or (Slack, Discord) a run of messages of one person shares one header
    overall = mode == "bubbles" and bubble_time_style(blocks)
    for pg in pages:                                                                                # every page decides for itself (pictures of two chats may have been mixed); a page with few bubbles follows the rest
        pg.bubble_time = mode == "bubbles" and (bubble_time_style(pg.blocks, bool(pg.dropped.get("input") or pg.dropped.get("header") or pg.status_bar)) if len(pg.blocks) >= 3 or (len(pg.blocks) == 1 and len(pages) == 1) else overall)
        if mode == "header" or not pg.bubble_time:
            if mode == "header": join_header_rows(pg, pairs[pg.n])
            times_as_text(pg)
            force = {id(l) for l in _live(pg) if T.split_header(l.text)} if mode == "header" else set()
            pg.blocks = make_blocks(pg, force)
    blocks = [b for pg in pages for b in pg.blocks]
    if mode == "bubbles":
        hit = [f for f in (T.split_prefix(first_line(b).text) for b in blocks) if f]
        if len(hit) >= 4 and len(hit) >= 0.6 * len(blocks) and len({f[0] for f in hit}) >= 2: mode = "prefix"
    overlaps, notes = remove_overlaps(pages)
    names: set[int] = set()
    if mode == "bubbles":
        classify_sides(pages); adopt_sides(pages); drop_notices(pages); joined = join_names(pages); join_split_bubbles(pages); names = name_lines(pages) | joined
        for pg in pages:
            if pg.kind == "columns": notes.append(f"{_word(pages, pg.n).capitalize()} {pg.n} looks like columns of text, not a chat. Delete what is not a message.")
    else:
        for pg in pages: pg.kind = "one_column"
        for b in blocks: b.side = "left"
    msgs = assemble(pages, today, mode, names)
    where = lambda ns: _where(pages, ns)
    note = notice_note(pages)                                                                       # lines taken for notices of the app: say how many, so that nothing is lost without a word
    if note: notes.append(note)
    kept = [pg.n for pg in pages if any(l.doubt and l.why != "pinned" and l.page == pg.n for m in msgs for l in m["lines"])]       # a line at the top that may be the name of the chat was kept: say so, in one sentence
    if kept: notes.append(f"Felixa kept a short line at the top of {where(kept)}. It may be the name of the chat and not a message. Delete it if it is.")
    pinned = [pg.n for pg in pages if any(l.doubt and l.why == "pinned" and l.page == pg.n for m in msgs for l in m["lines"])]       # the bar of a pinned message: it is a message from before, shown again
    if pinned: notes.append(f"Felixa kept a pinned line at the top of {where(pinned)}. It may be a message that stands somewhere else too. Delete it if it is.")
    if labels_not_people(msgs, mode):                                                               # the left column of a report: its words are part of the text, nobody is called by them
        for m in msgs:
            label = m["who"] or m["head"]
            if label and (mode == "prefix" or m["kind"] == "table"): m["text"] = (f"{label}: {m['text']}" if m["text"] else label)[:MAX_MESSAGE_CHARS]; m["who"] = None
    merge_close_names(msgs, header_members(pages))                                                  # a name read by one letter wrong is not a second person
    mark_foreign_names(msgs)                                                                        # the name of another person inside the words of a message: two bubbles may have been joined
    suggested = suggest_names(pages) if chat_evidence(pages, msgs) else {"left": None, "right": None}; layout = "two_sides"      # a title with no sign of a chat app is the title of a page ("Notes", "Shopping"), not the name of a person
    if mode != "bubbles": suggested = name_sides(msgs); layout = "named" if any(m["who"] for m in msgs) else "one_column"
    else:
        other = [m for m in msgs if m["kind"] in ("one_column", "table")]                          # a transcript: the names give the sides (the first person on the left, the second on the right)
        if other:
            got = name_sides(msgs, {id(m) for m in other})
            if any(m["who"] for m in other): suggested = got
            else:
                for m in other: m["side"] = "left" if m["narrow"] and m["kind"] == "one_column" else "unknown"       # a column of narrow bubbles at the left is one person talking; a column of paragraphs has no side
        bubbles = [m for m in msgs if m["kind"] == "bubbles"]
        if bubbles and len(bubbles) >= 0.5 * len(msgs): layout = "two_sides"
        elif other and sum(1 for m in other if m["who"]) >= 0.3 * len(other): layout = "named"
        elif msgs and all(m["kind"] == "one_column" for m in msgs): layout = "one_column"
        else: layout = "mixed"
        if names and layout == "two_sides": suggested = {"left": None, "right": None}
    return finish(pages, msgs, layout, suggested, lines_total, overlaps, notes)
