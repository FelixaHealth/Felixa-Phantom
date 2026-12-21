"""Best-guess speaker labels for a recording, worked out from the sound alone (no model to download).

The same method as static/whisper/speakers.js, which labels recordings that the browser transcribes: for each phrase it measures the voice
(its pitch and the shape of its sound, MFCC) and groups phrases that sound alike. It can mix up voices that sound alike; it prefers to join
two voices than to invent a speaker. label_speakers(audio, segments) returns one number per segment (0 is the first speaker to talk), or
None when the recording sounds like one person. Needs numpy, which the speech-to-text add-on already brings.
"""
import math

SR, FRAME, HOP, NFFT, NMEL, NCEP = 16000, 400, 160, 512, 26, 13
MIN_SECONDS = 0.8
GROUP_SECONDS = 1.5      # a phrase must be this long to start a speaker of its own; a shorter one joins the speaker it sounds most like
MAX_SPEAKERS = 6
JOIN_BELOW = 3.0
PITCH_WEIGHT = 2.2


def _tables(np):
    window = 0.54 - 0.46 * np.cos(2 * np.pi * np.arange(FRAME) / (FRAME - 1))
    mel = lambda hz: 2595 * np.log10(1 + hz / 700)                 # noqa: E731
    unmel = lambda m: 700 * (10 ** (m / 2595) - 1)                 # noqa: E731
    points = unmel(mel(SR / 2) * np.arange(NMEL + 2) / (NMEL + 1))
    bins = np.floor((NFFT + 1) * points / SR).astype(int)
    bank = np.zeros((NMEL, NFFT // 2 + 1))
    for m in range(NMEL):
        for k in range(bins[m], bins[m + 1]):
            bank[m, k] = (k - bins[m]) / max(1, bins[m + 1] - bins[m])
        for k in range(bins[m + 1], bins[m + 2]):
            bank[m, k] = (bins[m + 2] - k) / max(1, bins[m + 2] - bins[m + 1])
    dct = np.cos(np.pi * np.outer(np.arange(NCEP), np.arange(NMEL) + 0.5) / NMEL)
    return window, bank, dct


def _pitch(np, frame):
    """Hz of the strongest repeat in 70..400 Hz, or 0 when the frame is not voiced."""
    zero = float(np.dot(frame, frame))
    if zero < 1e-9:
        return 0.0
    lo, hi = SR // 400, SR // 70
    full = np.correlate(frame, frame, 'full')[len(frame) - 1:]
    lag = lo + int(np.argmax(full[lo:hi + 1]))
    return SR / lag if full[lag] / zero > 0.35 else 0.0


def _features(np, tables, audio, start, end):
    window, bank, dct = tables
    pad = min(0.25, 0.12 * (end - start))          # a phrase's edges are the least certain, and may hold the other speaker's last or first word
    start, end = start + pad, end - pad
    a, b = max(0, int(start * SR)), min(len(audio), int(min(end, start + 30) * SR))
    if b - a < MIN_SECONDS * SR:
        return None
    starts = list(range(a, b - FRAME + 1, HOP))
    if len(starts) < 10:
        return None
    energy = np.array([float(np.dot(audio[p:p + FRAME], audio[p:p + FRAME])) for p in starts])
    gate = 0.06 * np.sort(energy)[int(len(energy) * 0.9)]
    voiced = [p for p, e in zip(starts, energy) if e > gate]
    if len(voiced) < 8:
        return None
    total, pitches = np.zeros(NCEP), []
    for p in voiced:
        frame = audio[p:p + FRAME]
        emphasised = (frame - 0.97 * np.concatenate(([0.0], audio[p:p + FRAME - 1]))) * window
        power = np.abs(np.fft.rfft(emphasised, NFFT)) ** 2
        total += dct @ np.log(bank @ power + 1e-10)
        hz = _pitch(np, frame)
        if hz:
            pitches.append(hz)
    f0 = math.log2(sorted(pitches)[len(pitches) // 2]) if len(pitches) >= 5 else None
    return total[1:] / len(voiced), f0


def _distance(np, u, v):
    d = float(np.linalg.norm(u[0] - v[0])) / 6
    if u[1] is not None and v[1] is not None:
        d = math.hypot(d, PITCH_WEIGHT * (u[1] - v[1]))
    return d


def label_speakers(audio, segments, join=JOIN_BELOW):
    """audio: float samples at 16 kHz; segments: [{'start', 'end'}] in seconds. One number per segment, or None."""
    import numpy as np
    audio = np.asarray(audio, dtype=np.float64)
    tables = _tables(np)
    feats = [_features(np, tables, audio, s['start'], s['end']) if s['end'] > s['start'] else None for s in segments]
    known = [i for i, f in enumerate(feats) if f is not None and segments[i]['end'] - segments[i]['start'] >= GROUP_SECONDS]
    if len(known) < 2:
        return None
    groups = [[i] for i in known]

    def between(g, h):
        return sum(_distance(np, feats[i], feats[j]) for i in g for j in h) / (len(g) * len(h))
    while True:                      # join the two closest groups until none are alike enough, never leaving more than MAX_SPEAKERS
        best = min(((between(groups[i], groups[j]), i, j) for i in range(len(groups)) for j in range(i + 1, len(groups))), default=None)
        if best is None or (best[0] > join and len(groups) <= MAX_SPEAKERS):
            break
        _d, i, j = best
        groups[i].extend(groups[j])
        del groups[j]
    if len(groups) < 2:
        return None
    label = [-1] * len(segments)
    for n, g in enumerate(groups):
        for i in g:
            label[i] = n
    for i in range(len(segments)):   # a short phrase joins the speaker it sounds most like
        if label[i] < 0 and feats[i] is not None:
            label[i] = min(range(len(groups)), key=lambda n: sum(_distance(np, feats[i], feats[j]) for j in groups[n]) / len(groups[n]))
    for i in range(len(segments)):   # a phrase too short to measure follows the phrase before it, or the one after
        if label[i] >= 0:
            continue
        near = -1
        for k in range(1, len(segments)):
            if i - k >= 0 and label[i - k] >= 0:
                near = label[i - k]
                break
            if i + k < len(segments) and label[i + k] >= 0:
                near = label[i + k]
                break
        label[i] = max(near, 0)
    order = []                       # "Speaker 1" is whoever speaks first
    for n in label:
        if n not in order:
            order.append(n)
    return [order.index(n) for n in label]
