"""Automated quality control. A video is never published unless it passes.

Media checks (ffprobe/ffmpeg): resolution, fps, duration, audio, loudness, true peak, black frames,
long silences. Package checks: thumbnails, subtitles, metadata limits, script validation, fact-check,
title/thumbnail consistency, duplicates, disclosures. Some failures are fixed automatically.
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

from PIL import Image

from .. import config, db


def _run(cmd: list[str]) -> str:
    r = subprocess.run(cmd, capture_output=True, text=True)
    return r.stdout + r.stderr


def probe(path: str) -> dict:
    out = _run(["ffprobe", "-v", "error", "-print_format", "json", "-show_streams", "-show_format", path])
    return json.loads(out or "{}")


def loudness(path: str) -> dict:
    out = _run(["ffmpeg", "-hide_banner", "-nostats", "-i", path, "-af", "ebur128=peak=true", "-f", "null", "-"])
    i = re.findall(r"I:\s+(-?[\d.]+) LUFS", out)
    tp = re.findall(r"Peak:\s+(-?[\d.]+) dBFS", out)
    return {"lufs": float(i[-1]) if i else None, "true_peak": float(tp[-1]) if tp else None}


def black_segments(path: str, min_dur: float = 1.0) -> list:
    out = _run(["ffmpeg", "-hide_banner", "-nostats", "-i", path, "-vf", f"blackdetect=d={min_dur}:pix_th=0.04",
                "-an", "-f", "null", "-"])
    return re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", out)


def silences(path: str, min_dur: float = 2.5) -> list:
    out = _run(["ffmpeg", "-hide_banner", "-nostats", "-i", path, "-af", f"silencedetect=n=-45dB:d={min_dur}",
                "-vn", "-f", "null", "-"])
    return re.findall(r"silence_start: ([\d.]+)", out)


def _srt_ok(path: str, duration: float) -> list[str]:
    errs = []
    txt = Path(path).read_text() if Path(path).exists() else ""
    times = re.findall(r"(\d\d):(\d\d):(\d\d),(\d{3}) --> (\d\d):(\d\d):(\d\d),(\d{3})", txt)
    if not times:
        return ["subtitles empty or missing"]
    prev = -1.0
    for t in times:
        a = int(t[0]) * 3600 + int(t[1]) * 60 + int(t[2]) + int(t[3]) / 1000
        b = int(t[4]) * 3600 + int(t[5]) * 60 + int(t[6]) + int(t[7]) / 1000
        if b < a or a < prev - 0.01:
            errs.append(f"subtitle timing out of order at {a:.2f}s")
            break
        prev = b
    if prev > duration + 0.5:
        errs.append("subtitles run past the end of the video")
    return errs


def _similar(a: str, b: str) -> float:
    wa = set(re.findall(r"[a-z0-9$]+", a.lower()))
    wb = set(re.findall(r"[a-z0-9$]+", b.lower()))
    return len(wa & wb) / max(1, len(wa | wb))


def renormalize(path: str):
    tmp = str(Path(path).with_suffix(".norm.mp4"))
    lufs = config.get("video.target_lufs", -14)
    subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", path, "-c:v", "copy",
                    "-af", f"loudnorm=I={lufs}:TP=-1.5:LRA=11", "-c:a", "aac", "-b:a", "192k", tmp], check=True)
    Path(tmp).replace(path)


def check(video: dict, script: dict, render: dict, meta: dict, autofix: bool = True) -> dict:
    kind = video["kind"]
    errors, warnings, metrics = [], [], {}
    path = render["video"]
    if not Path(path).exists():
        return {"passed": False, "errors": ["video file missing"], "warnings": [], "metrics": {}}
    pr = probe(path)
    vs = [s for s in pr.get("streams", []) if s.get("codec_type") == "video"]
    au = [s for s in pr.get("streams", []) if s.get("codec_type") == "audio"]
    dur = float(pr.get("format", {}).get("duration", 0))
    metrics["duration"] = round(dur, 2)
    if not vs:
        errors.append("no video stream")
    else:
        w, h = vs[0]["width"], vs[0]["height"]
        metrics["resolution"] = f"{w}x{h}"
        exp = (1920, 1080) if kind == "long" else (1080, 1920)
        if (w, h) != exp:
            errors.append(f"resolution {w}x{h}, expected {exp[0]}x{exp[1]}")
    if not au:
        errors.append("no audio stream")
    if kind == "long":
        lo, hi = config.get("content.long_target_minutes", [8, 12])
        if dur < (lo - 2) * 60 or dur > (hi + 3) * 60:
            errors.append(f"duration {dur / 60:.1f} min outside {lo - 2}-{hi + 3} min")
        elif dur < lo * 60:
            warnings.append(f"duration {dur / 60:.1f} min is below the {lo}-minute target")
    else:
        if dur > 59.5:
            errors.append(f"short is {dur:.1f}s (> 59.5s)")
        if dur < 15:
            errors.append(f"short is only {dur:.1f}s")

    ld = loudness(path)
    metrics.update(ld)
    target = config.get("video.target_lufs", -14)
    if ld["lufs"] is None or abs(ld["lufs"] - target) > 2 or (ld["true_peak"] or 0) > -0.5:
        if autofix:
            renormalize(path)
            ld = loudness(path)
            metrics.update(ld)
            warnings.append("loudness re-normalized automatically")
        if ld["lufs"] is None or abs(ld["lufs"] - target) > 2:
            errors.append(f"loudness {ld['lufs']} LUFS (target {target})")
    blk = black_segments(path)
    if blk:
        errors.append(f"{len(blk)} black segment(s) >= 1s")
    sil = silences(path)
    if sil:
        warnings.append(f"{len(sil)} silence(s) longer than 2.5s at {', '.join(s[:6] for s in sil[:3])}")

    errors += _srt_ok(render.get("srt", ""), dur)
    if kind == "long":
        thumbs = render.get("thumbnails", [])
        if len(thumbs) < 1:
            errors.append("no thumbnail")
        for t in thumbs:
            im = Image.open(t)
            if im.size != (1280, 720):
                errors.append(f"thumbnail {Path(t).name} is {im.size}")
            if Path(t).stat().st_size > 2_000_000:
                errors.append(f"thumbnail {Path(t).name} > 2MB")
        if len(render.get("chapters", [])) < 3:
            warnings.append("fewer than 3 chapters (YouTube chapters disabled)")

    # metadata
    title = meta.get("title", "")
    if not title or len(title) > 100:
        errors.append("title missing or > 100 characters")
    if "<" in meta.get("description", "") or ">" in meta.get("description", ""):
        errors.append("description contains < or >")
    if len(meta.get("description", "")) > 5000:
        errors.append("description > 5000 characters")
    if len(",".join(meta.get("tags", []))) > 480:
        warnings.append("tags too long; will be trimmed")
    ai_line = config.get("channel.ai_disclosure", "")
    if ai_line and ai_line not in meta.get("description", ""):
        errors.append("AI disclosure missing from description")
    if not config.get("channel.disclaimer", "") in meta.get("description", ""):
        errors.append("financial disclaimer missing from description")

    # script integrity
    for pbm in script.get("_validation_problems", []):
        (errors if "FACT" in pbm or "banned" in pbm else warnings).append(f"script: {pbm}")
    fc = script.get("_factcheck")
    if fc:
        wrong = [i for i in fc.get("items", []) if i["status"] == "wrong"]
        unver = [i for i in fc.get("items", []) if i["status"] == "unverified"]
        metrics["factcheck"] = {"wrong": len(wrong), "unverified": len(unver), "total": len(fc.get("items", []))}
        if wrong:
            errors.append(f"{len(wrong)} claim(s) flagged wrong by fact-check")
        if len(unver) > 2:
            warnings.append(f"{len(unver)} claim(s) unverified")
    elif kind == "long" and not script.get("_manual"):
        errors.append("no fact-check record: a long video is never published unchecked")
    elif not script.get("claims"):
        warnings.append("no fact-check record")

    # title/thumbnail consistency: numbers on thumbnails must appear in the video
    blob = json.dumps(script["scenes"]).lower().replace(",", "")
    for v in script.get("thumbnail_variants", []):
        for num in re.findall(r"\d[\d,.]*", v.get("number", "") + " " + v.get("text", "")):
            n = num.replace(",", "").rstrip(".")
            if n and n not in blob:
                warnings.append(f"thumbnail number '{num}' not found in script")

    # duplicates
    for r in db.q("SELECT id, title FROM videos WHERE id != ? AND title IS NOT NULL AND status IN ('ready','scheduled','published')",
                  (video["id"],)):
        if _similar(r["title"], title) > 0.75:
            errors.append(f"title too similar to existing video {r['id']}")

    res = {"passed": not errors, "errors": errors, "warnings": warnings, "metrics": metrics}
    db.log("info" if res["passed"] else "warn", "qc", f"{video['id']}: {'PASS' if res['passed'] else 'FAIL'}",
           res)
    return res
