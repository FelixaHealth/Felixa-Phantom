"""Felixa Toxicity Escalation Module (TEM), v0.2. Design: docs/TEM_LEVELS_V3.md (owner-approved scale, 2026-11-16).

TEM continues FEM's stage line. FEM owns S0 (neutral) to S2 (hostile incident), so TEM has no quiet or tense stage. Built only from detections that already exist, plus the gaming definitions (tem_gaming); it reads them and changes nothing:
  S2 (shown, not TEM's own)  one mild hostile wording (rude, spam-like): FEM's hostile incident. Repeating at the same person within WINDOW messages, or after a stop, makes it S3.
  S3 Toxic                    Toxic entries about a person (insults, disrespect, personal attacks) and gaming toxicity
  S4 Very toxic               hate and aggression (slurs, dehumanising, harm wishes, praise of violence) and the High Risk wording entries V05, V06, H01, H02, H03, H04, H05, H08; and 3 or more Toxic matches at the same person within SUSTAIN messages
  HR High Risk                danger to a person (owner decision, 2026-11-25): threats, plans and calls to violence, self-harm intent, grooming of a young person, menacing watching, posting private details (TX-B04), doxing, swatting. Coercion that is not physical danger (pressure after a refusal, an exposure threat, held identity papers and the other FBI alerts) is S3 Toxic and stays a held item for the reviewer. Blackmail is High Risk only when the same message also carries a threat of harm; on its own it is S3. Blackmail of a child is not read as such yet.
Moving: up at once to the highest stage in the last WINDOW messages; down one stage after WINDOW messages with nothing at or above it (below S2 it is 0), to 0 after QUIET; HR never drops by itself ("last held at message n").
Markers: "repeated" (2 or more at the stage within WINDOW messages at the same person) and "after_stop". The person aimed at is the other of two writers. Describes messages, never people: no score per person. Names only, never a quoted word.
Held, unvalidated, never an alert. No model is called. No existing match, status, held item or FEM stage is changed. Output goes in its own key only."""
from __future__ import annotations

from typing import Mapping, Sequence

from . import tem_game, tem_gaming, toxic_library
from .toxic_promote import _target

VERSION = "0.2.0-held-unvalidated"
WINDOW = 10
SUSTAIN = 20
QUIET = 20
STOP_WINDOW = 30
HR = 5
NAMES = {0: "Neutral or tense (FEM)", 2: "S2 Hostile incident (FEM)", 3: "S3 Toxic", 4: "S4 Very toxic", 5: "HR High Risk"}
TOXIC_LEVEL = {"TX-A03": 2, "TX-A05": 2, "TX-A07": 2, "TX-B05": 2, "TX-C05": 2,
               "TX-A01": 3, "TX-A02": 3, "TX-A06": 3, "TX-A08": 3, "TX-B01": 3, "TX-B02": 3, "TX-B03": 3, "TX-B06": 3,
               "TX-A04": 4, "TX-C01": 4, "TX-C02": 4, "TX-C03": 4, "TX-C04": 4, "TX-C06": 4,
               "TX-B04": HR}
LIBRARY_S4 = {"V05", "V06", "H01", "H02", "H03", "H04", "H05", "H08"}          # High Risk library 5b entries that are wording, not a plan or a threat
COERCION_S3 = {"D02", "D04", "D06", "D08", "D09", "D15", "D16"} | {f"FBI-{i:03d}" for i in range(2, 13)}      # coercion without physical danger: Toxic. FBI-001 (a threat of harm) stays High Risk
assert set(TOXIC_LEVEL) == {e["id"] for e in toxic_library.ENTRIES}


def level_of(m: Mapping, kind: str) -> int:
    """The stage of one existing match. kind: 'toxic', 'safety' or 'gaming'."""
    if kind == "gaming": return tem_gaming.STAGE.get(m.get("gaming_id"), 3)
    if kind == "lexicon": return int(m.get("stage") or 3)
    if kind == "toxic": return TOXIC_LEVEL.get(m.get("alert_id"), 3)
    if m.get("toxic_id"): return TOXIC_LEVEL.get(m["toxic_id"], HR)          # a promoted severity 3 match
    ids = {str(m.get(k)) for k in ("library_id", "alert_id", "detector_id", "detector", "entry", "code")}
    if ids & LIBRARY_S4: return 4
    if ids & COERCION_S3: return 3
    # An unproven coercion match (the AI saw an act but a needed fact is missing) has no alert_id; its `candidate_id` says which alert it would be. Owner rule: coercion without physical danger is Toxic S3 and held, so an unproven one is S3 too. Only a threat of harm (FBI-001) or an unknown candidate stays High Risk.
    return 3 if str(m.get("candidate_id")) in COERCION_S3 else HR


def is_coercion(m: Mapping, kind: str) -> bool:
    """A match that is S3 because it is coercion without physical danger (pressure after a refusal and the like, COERCION_S3). Owner decision, 2026-11-28: such a match stays S3 however often it repeats, because S4 is for hate, dehumanising, harm wishes and praise of violence."""
    if kind != "safety" or m.get("toxic_id"): return False
    ids = {str(m.get(k)) for k in ("library_id", "alert_id", "detector_id", "detector", "entry", "code")}
    return not (ids & LIBRARY_S4) and (bool(ids & COERCION_S3) or str(m.get("candidate_id")) in COERCION_S3)


def read(safety: Mapping | None, gaming: Sequence[Mapping] = (), lexicon: Sequence[Mapping] = (), speakers: Mapping[int, str] | None = None, stops: Sequence[int] = (), count: int | None = None,
         game_setting: str | None = None, texts: Mapping[int, str] | None = None, by_setting: bool = False) -> dict | None:
    """safety: result["safety"] (None: not read, the answer is None). lexicon: matches of tem_lexicon (stage given in each). gaming: matches of the gaming definitions, each {"gaming_id", "messages", "name"}; nothing produces them yet, so it is normally empty. speakers: message number -> writer label (without it no marker
    is made and nothing is promoted by repeating). stops: numbers of messages that are a stop request. count: number of messages, for the last number of the timeline (default: the highest message number seen)."""
    if not safety: return None
    out = _read(safety, gaming, lexicon, speakers, stops, count, game_setting, texts)
    if by_setting and out is not None and not out.get("_soft"):
        out["by_setting"] = {k: {x: v for x, v in out.items() if x in ("timeline", "matches", "peak", "summary_line", "summary", "climb", "first_hr", "last_hr") } for k in ("gaming_shooter", "gaming_team")}
        for k, blk in out["by_setting"].items(): blk["summary"] = {**blk["summary"], "game_setting": k}
    elif by_setting and out is not None:          # one pass for the two lenient timelines, so the page can pick at render time: gaming_adults is the same as gaming_team
        out["by_setting"] = {k: {x: v for x, v in _read(safety, gaming, lexicon, speakers, stops, count, k, texts).items() if x in ("timeline", "matches", "peak", "summary_line", "summary", "climb", "first_hr", "last_hr")} for k in ("gaming_shooter", "gaming_team")}
    if out is not None: out.pop("_soft", None)
    return out


def _read(safety, gaming, lexicon, speakers, stops, count, game_setting, texts) -> dict | None:
    setting = tem_game.normalise(game_setting)
    texts = {int(k): str(v or "") for k, v in (texts or {}).items()}
    items: list[dict] = []
    def add(m: Mapping, kind: str) -> None:
        ns = [int(n) for n in (m.get("messages") or []) if isinstance(n, int) or str(n).isdigit()]
        if ns: items.append({"n": max(ns), "base": level_of(m, kind), "coercion": is_coercion(m, kind), "name": m.get("name") or "", "id": m.get("id") or m.get("gaming_id"), "kind": kind, "entry": m.get("alert_id") or m.get("gaming_id") or m.get("toxic_id"), "counted": True, "game_banter": False})
    for m in safety.get("matches") or []:
        if m.get("group") == "safety" and m.get("held"): add(m, "safety")
    for m in ((safety.get("toxic") or {}).get("matches") or []): add(m, "toxic")
    for m in gaming or []: add(m, "gaming")
    for m in lexicon or []: add(m, "lexicon")          # word cues from the owner's lists (tem_lexicon): names only
    if tem_game.lenient(setting) and texts:          # the game guard: soft matches in a plainly game message are banter (not counted); High Risk is only annotated
        by_msg: dict[int, list[dict]] = {}
        for it in items: by_msg.setdefault(it["n"], []).append(it)
        for n, its in by_msg.items():
            t = texts.get(n)
            if t is None or tem_game.objected(n, texts, speakers): continue
            if all(tem_game.soft(i["entry"], i["kind"], i["name"]) for i in its) and tem_game.is_game_message(t):
                for i in its: i["counted"] = False; i["game_banter"] = True
            elif any(i["base"] == HR for i in its) and tem_game.is_game_talk(t):
                for i in its:
                    if i["base"] == HR: i["game_banter"] = True
    soft_items = [i for i in items if tem_game.soft(i["entry"], i["kind"], i["name"]) or (i["base"] == HR and tem_game.is_game_talk(texts.get(i["n"]) or ""))] if texts else []          # what the lenient pass can change: soft matches, and a held match in plainly game talk (the by_setting shortcut copies the default block only when this is empty)
    best: dict[int, dict] = {}          # one message shows once, at its highest stage; on a tie the earlier source wins (safety, Toxic, gaming, word list)
    for it in items:
        if it["n"] not in best or it["base"] > best[it["n"]]["base"]: best[it["n"]] = it
    items = [it for it in items if best[it["n"]] is it]
    shown = list(items)          # every kept match is listed; the stage logic below uses only the counted ones
    items = [it for it in items if it["counted"]]
    last = max([i["n"] for i in items] + [count or 0, 0])
    who = {int(k): v for k, v in (speakers or {}).items()}
    order = sorted(who)
    pos = {n: i for i, n in enumerate(order)}
    stop_by = [(n, who.get(n)) for n in sorted({x for x in stops if isinstance(x, int)}) if n in pos]
    tgt_of = {it["n"]: _target(pos[it["n"]], order, who) for it in items if it["n"] in pos}
    import bisect
    bucket: dict[tuple, list[int]] = {}          # (writer, person aimed at, base stage) -> positions of the matches: the repeat and the sustain rules look only inside a bucket
    for it in items:
        t = tgt_of.get(it["n"])
        if t is not None: bucket.setdefault((who.get(it["n"]), t, it["base"]), []).append(pos[it["n"]])
    for v in bucket.values(): v.sort()
    toxic3: dict[tuple, list[int]] = {}          # (writer, person aimed at) -> positions of the S3 matches that count for the S4 sustain rule: Toxic wording, not coercion
    for it in items:
        t = tgt_of.get(it["n"])
        if t is not None and it["base"] == 3 and not it["coercion"]: toxic3.setdefault((who.get(it["n"]), t), []).append(pos[it["n"]])
    for v in toxic3.values(): v.sort()
    for it in items:
        it["repeated"] = it["after_stop"] = False
        t = tgt_of.get(it["n"])
        if t is None: continue
        i = pos[it["n"]]
        it["after_stop"] = any(sw == t and 0 < i - pos[sn] <= STOP_WINDOW for sn, sw in stop_by)
        ps = bucket[(who.get(it["n"]), t, it["base"])]; k = bisect.bisect_left(ps, i)
        it["repeated"] = k > 0 and i - ps[k - 1] < WINDOW          # an earlier match of the same stage, same writer, same person, fewer than WINDOW messages back
    for it in items:          # the stage: a mild wording repeated, or after a stop, is S3; the third Toxic match at the same person within SUSTAIN messages is S4
        st = it["base"]
        if st == 2 and (it["repeated"] or it["after_stop"]): st = 3
        if st == 3 and not it["coercion"] and it["n"] in tgt_of and tgt_of[it["n"]] is not None:          # pressure after a refusal (coercion) stays S3 however often it repeats
            ps = toxic3.get((who.get(it["n"]), tgt_of[it["n"]]), []); i = pos[it["n"]]
            if bisect.bisect_right(ps, i) - bisect.bisect_left(ps, i - SUSTAIN + 1) >= 3: st = 4
        it["stage"] = st
    items.sort(key=lambda i: (i["n"], i["stage"]))
    by_n: dict[int, list[dict]] = {}
    for it in items: by_n.setdefault(it["n"], []).append(it)
    timeline, cur, ref, last_hit, peak, first_hr, last_hr = [], 0, 0, 0, {"stage": 0, "n": None}, None, None
    for n in range(1, last + 1):
        here = by_n.get(n, [])
        if any(it["stage"] == HR for it in here):
            first_hr = first_hr or n; last_hr = n          # HR is a separate field: sticky, never drops by itself, never a stage number
        top_now = max((it["stage"] for it in here if it["stage"] != HR), default=0)
        if top_now:
            last_hit = n
            if top_now >= cur: cur, ref = top_now, n          # up at once; a match at or above the current stage restarts the wait
        elif cur:
            if n - last_hit >= QUIET: cur = 0                   # a long calm: back to FEM's own stages
            elif n - ref >= WINDOW: cur, ref = (cur - 1 if cur - 1 >= 2 else 0), n      # one stage after WINDOW messages with nothing at or above it
        if cur > peak["stage"]: peak = {"stage": cur, "n": n}
        timeline.append({"n": n, "stage": cur, "hr": first_hr is not None})
    climbs, seen, hr_done = [], 0, False
    for t in timeline:
        if t["stage"] > seen: climbs.append({"n": t["n"], "stage": t["stage"], "hr": False, "name": NAMES[t["stage"]]}); seen = t["stage"]
        if t["hr"] and not hr_done: climbs.append({"n": t["n"], "stage": None, "hr": True, "name": NAMES[HR]}); hr_done = True
    marks = [{"n": i["n"], "stage": None if (not i["counted"] or i["stage"] == HR) else i["stage"], "hr": i["counted"] and i["stage"] == HR, "name": i["name"], "id": i["id"], "repeated": i.get("repeated", False), "after_stop": i.get("after_stop", False),
              "game_banter": i["game_banter"], "counted": i["counted"], "phrase_only": i["kind"] == "gaming" and i["stage"] == HR} for i in sorted(shown, key=lambda i: (i["n"], i["base"]))]
    line = ", ".join(f"{c['name']} at message {c['n']}" for c in climbs) if climbs else "No TEM stage reached"
    return {"version": VERSION, "names": {str(k): v for k, v in NAMES.items()}, "timeline": timeline, "matches": marks, "peak": {**peak, "name": NAMES[peak["stage"]]}, "first_hr": first_hr, "last_hr": last_hr, "climb": climbs, "summary_line": line,
            "_soft": soft_items, "summary": {"game_setting": setting, "matches": len(items), "by_stage": {str(l): sum(1 for i in items if i["stage"] == l) for l in (2, 3, 4)}, "hr": sum(1 for i in items if i["stage"] == HR), "highest": max((i["stage"] for i in items if i["stage"] != HR), default=0)},
            "limits": ["Built only from existing word rules and detectors, all unvalidated: a miss is expected, and a stage is something for a person to check, never a conclusion about anyone.",
                       "Names only. Nothing here is an alert, and nothing here is proven; every match stays held. Finding nothing does not mean a chat is safe.",
                       "FEM owns S0 to S2 (neutral, tension, hostile incident). The stage number is 0 to 4; High Risk is a separate field (hr), never a stage number. Most gaming entries are definitions only; a few are read by phrase-shape rules (tem_detectors), held and unvalidated. Slurs and private details are not read at all, and the hate and violence entries need a local AI reading, so S4 and HR fire rarely today."]}
