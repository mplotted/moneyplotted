"""Turns a validated script into a finished, mixed, loudness-normalized MP4.

Long video: 1920x1080. Short: 1080x1920 (square chart area + headline + word captions).
Scenes are rendered in parallel worker processes and concatenated losslessly.
"""
from __future__ import annotations

import json
import os
import subprocess
from multiprocessing import get_context
from pathlib import Path

import numpy as np
import soundfile as sf

from .. import config, db
from .. import style as S
from . import audio, data, scenes, subtitles, thumbnail, tts


def ffmpeg(*args: str):
    subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", *args], check=True)


# ------------------------------------------------------------------ worker
class ShortCompositor:
    """1080x1920 frame: brand line + headline (top), square scene (middle), captions (bottom)."""

    def __init__(self, headline: str, words: list, offset: float, total: float):
        from PIL import Image
        self.W, self.H = 1080, 1920
        self.top = 420
        self.words, self.offset, self.total = words, offset, total
        bg = scenes.background(self.W, self.H, False).copy()
        d = S.SafeDraw(bg)
        d.rectangle([70, 118, 88, 136], fill=S.MINT)
        d.text((104, 112), "MONEY, PLOTTED", font=S.font("mono", 30), fill=S.MUTED)
        f = S.font("display", 64)
        lines = S.wrap_text(headline, f, self.W - 140)
        while len(lines) > 3 and f.size > 40:
            f = S.font("display", f.size - 4)
            lines = S.wrap_text(headline, f, self.W - 140)
        y = 175
        for ln in lines[:3]:
            d.text((70, y), ln, font=f, fill=S.PAPER)
            y += int(f.size * 1.12)
        self.base = bg
        self.Image = Image

    def compose(self, square, t_local: float):
        img = self.base.copy()
        img.paste(square, (0, self.top))
        d = S.SafeDraw(img)
        t = self.offset + t_local
        # progress bar (retention cue)
        d.rectangle([0, 0, int(self.W * min(1.0, t / max(self.total, 0.1))), 10], fill=S.MINT)
        # captions: chunk of up to 3 words around the current word
        idx = next((i for i, w in enumerate(self.words) if w[0] <= t < w[1]), None)
        if idx is not None:
            c0 = (idx // 3) * 3
            chunk = self.words[c0:c0 + 3]
            f = S.font("display", 76)
            parts = [w[2] for w in chunk]
            widths = [f.getlength(p + " ") for p in parts]
            x = (self.W - sum(widths)) / 2
            y = self.top + 1080 + 120
            for (st, en, w), wd in zip(chunk, widths):
                col = S.AMBER if st <= t < en else S.PAPER
                d.text((x, y), w, font=f, fill=col, stroke_width=5, stroke_fill=S.rgb(S.INK))
                x += wd
        return img


def _render_job(job: dict) -> str:
    spec, dur, cues, fps, out = job["spec"], job["dur"], job["cues"], job["fps"], job["out"]
    layout = job.get("layout", "long")
    n = int(round(dur * fps))
    if layout == "short":
        W, H, s = 1080, 1080, 0.92
        spec = dict(spec, _plain=True)
        comp = ShortCompositor(job["headline"], job["words"], job["offset"], job["total"])
        OW, OH = 1080, 1920
    else:
        W, H, s = job["W"], job["H"], job["W"] / 1920
        comp, OW, OH = None, W, H
    sc = scenes.make_scene(spec, dur, cues, W, H, s)
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{OW}x{OH}", "-r", str(fps), "-i", "-", "-c:v", "libx264", "-preset", job.get("preset", "medium"),
           "-tune", "animation", "-crf", str(job.get("crf", 20)), "-pix_fmt", "yuv420p", "-threads", "2",
           "-g", str(fps * 2), out]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    try:
        for i in range(n):
            t = i / fps
            fr = sc.frame(t)
            if comp:
                fr = comp.compose(fr, t)
            p.stdin.write(fr.tobytes())
    finally:
        p.stdin.close()
        p.wait()
    if p.returncode != 0:
        raise RuntimeError(f"ffmpeg failed for {out}")
    return out


# ------------------------------------------------------------------ main entry
def produce(script: dict, workdir: str | Path, kind: str = "long", video_id: str | None = None,
            workers: int | None = None) -> dict:
    wd = Path(workdir)
    (wd / "scenes").mkdir(parents=True, exist_ok=True)
    fps = int(config.get("video.fps", 30))
    W, H = int(config.get("video.width", 1920)), int(config.get("video.height", 1080))
    preset, crf = config.get("video.preset", "medium"), int(config.get("video.crf", 20))
    scene_list = [data.resolve(dict(sc), video_id) for sc in script["scenes"]]

    # 1) narration per scene (exact timings)
    narr, timeline, t = [], [], 0.0
    for i, sc in enumerate(scene_list):
        a, cues = tts.narrate_scene(sc.get("narration", ""), fps, video_id)
        dur = len(a) / tts.SR
        sc["_dur"], sc["_cues"], sc["_start"] = dur, cues, t
        timeline.extend((t + c0, t + c1, txt) for c0, c1, txt in cues)
        narr.append(a)
        t += dur
    total = t
    voice = np.concatenate(narr)
    sf.write(wd / "voice.wav", voice, tts.SR)
    db.log("info", "assemble", f"{video_id}: narration {total:.1f}s, {len(scene_list)} scenes")

    # 2) render scenes in parallel
    words = subtitles.word_timings(timeline) if kind == "short" else []
    headline = script.get("headline") or script.get("chosen_title", "")
    jobs = []
    for i, sc in enumerate(scene_list):
        jobs.append({"spec": {k: v for k, v in sc.items() if not k.startswith("_")}, "dur": sc["_dur"],
                     "cues": sc["_cues"], "fps": fps, "out": str(wd / "scenes" / f"s{i:03d}.mp4"),
                     "W": W, "H": H, "layout": kind, "headline": headline, "words": words,
                     "offset": sc["_start"], "total": total, "preset": preset, "crf": crf})
    workers = workers or max(1, (os.cpu_count() or 2))
    with get_context("spawn").Pool(workers) as pool:
        for _ in pool.imap_unordered(_render_job, jobs):
            pass
    lst = wd / "scenes" / "list.txt"
    lst.write_text("".join(f"file '{Path(j['out']).name}'\n" for j in jobs))
    ffmpeg("-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(wd / "video_noaudio.mp4"))

    # 3) audio: music bed (original), transitions, ducking, loudness
    import hashlib
    seed = int(hashlib.md5((video_id or headline).encode()).hexdigest()[:8], 16)
    music = audio.generate_music(total + 0.5, seed)[: int(total * audio.SR)]
    sfx = np.zeros_like(music)
    for sc in scene_list[1:]:
        audio.place(sfx, audio.whoosh(seed + int(sc["_start"] * 10)), max(0, sc["_start"] - 0.2), 0.10)
    sf.write(wd / "music.wav", music, audio.SR)
    sf.write(wd / "sfx.wav", sfx, audio.SR)
    mdb = float(config.get("video.music_gain_db", -19)) + (3 if kind == "short" else 0)
    lufs = float(config.get("video.target_lufs", -14))
    fc = (f"[0:a]aresample=48000,aformat=channel_layouts=stereo,asplit=2[v1][v2];"
          f"[1:a]volume={mdb}dB[m];"
          f"[m][v1]sidechaincompress=threshold=0.03:ratio=4:attack=15:release=400[md];"
          f"[v2][md][2:a]amix=inputs=3:normalize=0[mx];"
          f"[mx]loudnorm=I={lufs}:TP=-1.5:LRA=11,aresample=48000[out]")
    ffmpeg("-i", str(wd / "voice.wav"), "-i", str(wd / "music.wav"), "-i", str(wd / "sfx.wav"),
           "-filter_complex", fc, "-map", "[out]", "-c:a", "pcm_s16le", str(wd / "mix.wav"))
    final = wd / ("final.mp4" if kind == "long" else "short.mp4")
    ffmpeg("-i", str(wd / "video_noaudio.mp4"), "-i", str(wd / "mix.wav"), "-map", "0:v", "-map", "1:a",
           "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", "-shortest", str(final))
    _record_licenses(video_id)

    # 4) subtitles, chapters, thumbnails
    (wd / "captions.srt").write_text(subtitles.build_srt(timeline))
    chs = subtitles.chapters([(sc["_start"], sc.get("chapter")) for sc in scene_list])
    thumbs = []
    if kind == "long":
        series = None
        for sc in scene_list:
            if sc.get("type") == "line_chart" and sc.get("series"):
                series = [[tuple(p) for p in se["points"]] for se in sc["series"]]
                break
        thumbs = [str(p) for p in thumbnail.make_thumbnails(script.get("thumbnail_variants", []), wd, series)]
    result = {"video": str(final), "duration": total, "srt": str(wd / "captions.srt"), "chapters": chs,
              "thumbnails": thumbs, "scene_starts": [round(sc["_start"], 2) for sc in scene_list],
              "scene_types": [sc.get("type") for sc in scene_list]}
    (wd / "render.json").write_text(json.dumps(result, indent=2))
    # remove bulky intermediates
    for f in (wd / "scenes").glob("*.mp4"):
        f.unlink()
    for f in ("video_noaudio.mp4", "music.wav", "sfx.wav", "mix.wav", "voice.wav"):
        (wd / f).unlink(missing_ok=True)
    return result


def _record_licenses(video_id):
    rows = [
        ("music", "Procedural score (generated by ytauto)", "original", "Original work, no third-party rights", ""),
        ("voice", f"TTS {config.get('tts.provider')}:{config.get('tts.voice')}", "Kokoro-82M" if config.get('tts.provider') == 'kokoro' else config.get('tts.provider'),
         "Apache-2.0 (model weights)" if config.get('tts.provider') == 'kokoro' else "Provider commercial license", "https://huggingface.co/hexgrad/Kokoro-82M"),
        ("visuals", "Data charts rendered by ytauto", "original", "Original work", ""),
        ("fonts", "Space Grotesk, Inter, JetBrains Mono", "Google Fonts / Fontsource", "SIL Open Font License 1.1", ""),
    ]
    for kind, asset, src, lic, url in rows:
        db.ex("INSERT INTO licenses(video_id,asset_type,asset,source,license,url,ts) VALUES(?,?,?,?,?,?,?)",
              (video_id, kind, asset, src, lic, url, db.now()))
