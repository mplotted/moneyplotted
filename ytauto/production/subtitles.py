"""SRT subtitles from exact narration timings, plus word timings for Shorts captions."""
from __future__ import annotations

import re


def _ts(t: float) -> str:
    t = max(0.0, t)
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    ms = int(round((s - int(s)) * 1000))
    if ms == 1000:
        ms = 999
    return f"{int(h):02d}:{int(m):02d}:{int(s):02d},{ms:03d}"


def _split_lines(text: str, max_chars: int = 42) -> list[str]:
    words, lines, cur = text.split(), [], ""
    for w in words:
        if len(cur) + len(w) + 1 <= max_chars or not cur:
            cur = (cur + " " + w).strip()
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def _balanced_blocks(sent: str, n_blocks: int, max_chars: int) -> list[list[str]]:
    """Split a sentence into n_blocks of similar length, each wrapped into <= 2 lines."""
    words = sent.split()
    if n_blocks <= 1:
        return [_split_lines(sent, max_chars)[:2] if len(sent) <= 2 * max_chars else _split_lines(sent, max_chars)]
    target = len(sent) / n_blocks
    blocks, cur = [], []
    for w in words:
        cur.append(w)
        if len(" ".join(cur)) >= target and len(blocks) < n_blocks - 1:
            blocks.append(cur)
            cur = []
    if cur:
        blocks.append(cur)
    out = []
    for b in blocks:
        txt = " ".join(b)
        half = len(txt) / 2
        acc, l1, l2 = 0, [], []
        for w in b:
            (l1 if acc < half else l2).append(w)
            acc += len(w) + 1
        out.append([" ".join(l1)] + ([" ".join(l2)] if l2 else []))
    return out


def build_srt(cues: list[tuple[float, float, str]], max_chars: int = 42) -> str:
    """cues: absolute (start, end, sentence). Long sentences are split into 2-line blocks with
    time distributed by character count."""
    out, n = [], 1
    for start, end, sent in cues:
        lines = _split_lines(sent, max_chars)
        n_blocks = (len(lines) + 1) // 2
        blocks = _balanced_blocks(sent, n_blocks, max_chars)
        total = sum(len(" ".join(b)) for b in blocks) or 1
        t = start
        for b in blocks:
            txt = " ".join(b)
            dur = (end - start) * len(txt) / total
            out.append(f"{n}\n{_ts(t)} --> {_ts(t + dur)}\n" + "\n".join(b) + "\n")
            n += 1
            t += dur
    return "\n".join(out)


def word_timings(cues: list[tuple[float, float, str]]) -> list[tuple[float, float, str]]:
    """Approximate per-word timing inside each sentence (weighted by syllable-ish length)."""
    words_out = []
    for start, end, sent in cues:
        words = sent.split()
        if not words:
            continue
        weights = [max(2, len(re.sub(r"[^A-Za-z0-9$%]", "", w))) + 1.5 for w in words]
        tot = sum(weights)
        t = start
        for w, wt in zip(words, weights):
            d = (end - start) * wt / tot
            words_out.append((t, t + d, w))
            t += d
    return words_out


def chapters(scene_starts: list[tuple[float, str]]) -> list[tuple[str, str]]:
    """YouTube chapters: first at 0:00, >= 3 chapters, each >= 10 s."""
    chs = []
    for t, title in scene_starts:
        if not title:
            continue
        if chs and t - chs[-1][0] < 10:
            continue
        chs.append((t, title))
    if not chs:
        return []
    chs[0] = (0.0, chs[0][1])
    if len(chs) < 3:
        return []

    def fmt(t):
        m, s = divmod(int(t), 60)
        h, m = divmod(m, 60)
        return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"
    return [(fmt(t), title) for t, title in chs]
