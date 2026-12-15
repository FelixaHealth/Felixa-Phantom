"""Ordered facts from the stored acts: a per-episode chronology, a commitment ledger and the follow-ups after a refusal.

Built from evidence rows (pseudonymous speaker key, time, order, act ids). It holds no wording, names or message ids; speakers are numbered per run.
Nothing here is a finding. A commitment with no visible follow-through is NOT evidence of failure or deception: the channel may be incomplete, the task may have been done elsewhere,
or an outside party may have delayed it. A refusal followed by a request is NOT evidence of pressure. The detectors that judge those sequences come later and carry their own rules."""
from __future__ import annotations

LEDGER_VERSION = "1.1.0"
from bisect import bisect_right

def order_rows(rows: list[dict]) -> list[dict]:
    """The order messages happened in. When every message has a time: by time. When any is missing a time: by their stored order (file order), so an untimed message is never moved to the end of the thread."""
    if rows and all(r.get("at") for r in rows): return sorted(rows, key=lambda r: (r["at"], r["id"]))
    return sorted(rows, key=lambda r: r["id"])

_order = order_rows      # kept for callers that used the older name

def gkey(at, ep_start, ep_seq, n):
    """A global position across episodes: real time when known (the message's, else its episode's start), then episode and message number. Never compares episode numbers as if they were time."""
    t = at or ep_start
    return (t is None, t, ep_seq, n)

def ep_start_of(rows: list[dict]):
    ts = [r["at"] for r in rows if r.get("at")]
    return min(ts) if ts else None

def build(episodes: list[dict], rows_by_id: dict[int, dict], numbering: dict[str, int] | None = None) -> dict:
    """episodes: dicts with seq and evidence_ids. rows_by_id: evidence id -> {id, subject, at, features}. Returns episodes with chronology, commitments, refusal follow-ups and a summary.
    Linear in the number of messages (plus a sort): no per-message rescans."""
    num = numbering if numbering is not None else {}
    def who(s):
        if s not in num: num[s] = len(num) + 1
        return f"P{num[s]}"
    prepared = []
    for ep in episodes:
        rows = order_rows([rows_by_id[i] for i in ep["evidence_ids"] if i in rows_by_id]); start = ep_start_of(rows); seq = []
        for n, r in enumerate(rows, 1):
            f = r.get("features") or {}
            seq.append({"n": n, "speaker": who(r["subject"]), "at": r["at"].isoformat() if r.get("at") else None, "acts": list(f.get("acts") or []), "qualifiers": list(f.get("actq") or []),
                        "read_for_acts": "acts" in f, "_k": gkey(r.get("at"), start, ep["seq"], n)})
        prepared.append((ep, seq))
    ft: dict[str, list] = {}                      # per speaker: global positions of follow-through messages, sorted
    for ep, seq in prepared:
        for m in seq:
            if "follow_through" in m["acts"]: ft.setdefault(m["speaker"], []).append((m["_k"], ep["seq"], m["n"]))
    for v in ft.values(): v.sort()
    fkeys = {s: [x[0] for x in v] for s, v in ft.items()}
    out, totals, unread = [], {}, 0
    c_total = c_visible = c_open = 0
    for ep, seq in prepared:
        commitments, follow = [], []
        by_sp: dict[str, list[int]] = {}
        for i, m in enumerate(seq):
            by_sp.setdefault(m["speaker"], []).append(i)
        last_req: dict[str, int] = {}
        for i, m in enumerate(seq):
            if not m["read_for_acts"]: unread += 1
            for a in m["acts"]: totals[a] = totals.get(a, 0) + 1
            if "commitment" in m["acts"]:
                pos = bisect_right(fkeys.get(m["speaker"], []), m["_k"])
                later = ft[m["speaker"]][pos] if pos < len(fkeys.get(m["speaker"], [])) else None
                c_total += 1; c_visible += 1 if later else 0; c_open += 0 if later else 1
                commitments.append({"commitment": f"C-{ep['seq']}.{len(commitments) + 1}", "by": m["speaker"], "at_message": m["n"], "time_limit_mentioned": "dl" in m["qualifiers"],
                                    "status": "follow_through_visible" if later else "no_visible_update", "follow_through_at_message": later[2] if later else None, "follow_through_episode": later[1] if later else None,
                                    "reading": ("A later message from the same person reports it done." if later else
                                                "No update is visible in the analysed messages. This is not evidence that it was not done: the channel may be incomplete or an outside party may have delayed it.")})
            if "refusal" in m["acts"] or "boundary_statement" in m["acts"]:
                cand = [(idx, sp) for sp, idx in last_req.items() if sp != m["speaker"]]
                if cand:
                    _ri, requester = max(cand)
                    idxs = by_sp[requester]; pos = bisect_right(idxs, i)
                    follow.append({"after_message": m["n"], "limit_set_by": m["speaker"], "requester": requester,
                                   "requester_next_messages": [{"n": seq[j]["n"], "acts": seq[j]["acts"], "qualifiers": seq[j]["qualifiers"]} for j in idxs[pos:pos + 5]],
                                   "reading": "Ordered facts only. Whether this is pressure or respectful follow-up depends on what was said and is judged by a separate, reviewed detector."})
            if "request" in m["acts"]: last_req[m["speaker"]] = i
        out.append({"episode": ep["seq"], "participants": len({m["speaker"] for m in seq}), "messages": len(seq), "chronology": [{k: v for k, v in m.items() if k != "_k"} for m in seq],
                    "commitments": commitments, "refusal_follow_ups": follow})
    msgs = sum(e["messages"] for e in out)
    return {"version": LEDGER_VERSION, "episodes": out,
            "summary": {"messages": msgs, "read_for_acts": msgs - unread, "acts": totals, "commitments": c_total, "follow_through_visible": c_visible, "no_visible_update": c_open},
            "limits": ["Acts are literal English patterns, unvalidated; a missed or false act is expected.",
                       "Messages added before acts were read are listed as not read; their wording was not kept (apart from the scrubbed heated messages described in the privacy note), so they cannot be read later.",
                       "Reply links, roles and channels are not stored, so 'who answered whom' is by order only."]}
