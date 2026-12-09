"""Text-to-speech with exact per-sentence timing.

Providers:
  kokoro     free, local, Apache-2.0 (default)
  elevenlabs paid, premium voices (ELEVENLABS_API_KEY)
  google     Google Cloud TTS (uses YT OAuth project; free monthly tier)
Narration is synthesized sentence by sentence, so subtitle and animation timing is exact.
"""
from __future__ import annotations

import io
import re
from functools import lru_cache
from pathlib import Path

import numpy as np

from .. import config, costs, db
from ..style import ROOT

SR = 24000
MODEL_DIR = ROOT / "assets" / "models"
KOKORO_MODEL_URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"


# ---------------- text normalization (display text -> spoken text) ----------------
_SCALE = {"k": "thousand", "K": "thousand", "m": "million", "M": "million", "b": "billion",
          "B": "billion", "t": "trillion", "T": "trillion"}


def _n2w(x: float) -> str:
    from num2words import num2words
    if abs(x - round(x)) < 1e-9:
        return num2words(int(round(x)))
    return num2words(round(x, 2))


def _money(m: re.Match) -> str:
    num = float(m.group(1).replace(",", ""))
    scale = m.group(2)
    if scale:
        word = _SCALE.get(scale, scale) if len(scale) == 1 else scale
        return f"{_n2w(num)} {word} dollars"
    if abs(num - round(num)) > 1e-9:
        dollars, cents = int(num), int(round((num - int(num)) * 100))
        return f"{_n2w(dollars)} dollars and {_n2w(cents)} cents"
    return f"{_n2w(num)} dollar{'s' if num != 1 else ''}"


def _money_m(m: re.Match) -> str:
    class _M:  # adapt to _money's (amount, scale) groups
        def __init__(self, a, b):
            self._g = (None, a, b)
        def group(self, i):
            return self._g[i]
    return _money(_M(m.group(1), m.group(2) or m.group(3)))


def _plural_year(y: int) -> str:
    from num2words import num2words
    w = num2words(y, to="year")
    return w[:-1] + "ies" if w.endswith("y") else w + "s"


def normalize_for_speech(text: str) -> str:
    from num2words import num2words
    t = text
    t = t.replace("&", " and ").replace("–", " to ").replace("—", ", ")
    t = re.sub(r"\$(\d[\d,]*(?:\.\d+)?)(?:\s*(thousand|million|billion|trillion)\b|(k|K|M|B|T)\b)?",
               lambda m: _money_m(m), t)
    t = re.sub(r"€(\d[\d,]*(?:\.\d+)?)", lambda m: f"{_n2w(float(m.group(1).replace(',', '')))} euros", t)
    t = re.sub(r"£(\d[\d,]*(?:\.\d+)?)", lambda m: f"{_n2w(float(m.group(1).replace(',', '')))} pounds", t)
    t = re.sub(r"(\d+(?:\.\d+)?)\s?%", lambda m: f"{_n2w(float(m.group(1)))} percent", t)
    t = re.sub(r"\b(\d+(?:\.\d+)?)x\b", lambda m: f"{_n2w(float(m.group(1)))} times", t)
    # year ranges and years
    t = re.sub(r"\b[Bb]etween (1[89]\d\d|20\d\d)\s?-\s?(1[89]\d\d|20\d\d)\b",
               lambda m: f"between {num2words(int(m.group(1)), to='year')} and {num2words(int(m.group(2)), to='year')}", t)
    t = re.sub(r"\b(1[89]\d\d|20\d\d)\s?-\s?(1[89]\d\d|20\d\d)\b",
               lambda m: f"{num2words(int(m.group(1)), to='year')} to {num2words(int(m.group(2)), to='year')}", t)
    t = re.sub(r"\b(1[89]\d\d|20\d\d)s\b", lambda m: _plural_year(int(m.group(1))), t)
    t = re.sub(r"(?<![\d.,])(1[89]\d\d|20\d\d)(?![\d,])", lambda m: num2words(int(m.group(1)), to="year"), t)
    # numeric ranges "25-35" -> "25 to 35"
    t = re.sub(r"\b(\d+)\s?-\s?(\d+)\b", r"\1 to \2", t)
    # ordinals
    t = re.sub(r"\b(\d+)(st|nd|rd|th)\b", lambda m: num2words(int(m.group(1)), to="ordinal"), t)
    # remaining numbers (with commas/decimals)
    t = re.sub(r"\d[\d,]*(?:\.\d+)?", lambda m: _n2w(float(m.group(0).replace(",", ""))), t)
    t = re.sub(r"\s+", " ", t).strip()
    return t


def split_sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"'$(])", text.strip())
    out = []
    for p in parts:
        p = p.strip()
        if not p:
            continue
        # very long sentences are split at ; or : for natural pacing
        if len(p) > 240:
            out.extend(s.strip() for s in re.split(r"(?<=[;:])\s+", p) if s.strip())
        else:
            out.append(p)
    return out


# ---------------- providers ----------------
@lru_cache(maxsize=1)
def _kokoro():
    from kokoro_onnx import Kokoro
    model = MODEL_DIR / "kokoro-v1.0.int8.onnx"
    voices = MODEL_DIR / "voices-v1.0.bin"
    if not model.exists() or not voices.exists():
        ensure_models()
    return Kokoro(str(model), str(voices))


def ensure_models():
    import requests
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    for name in ("kokoro-v1.0.int8.onnx", "voices-v1.0.bin"):
        p = MODEL_DIR / name
        if p.exists():
            continue
        db.log("info", "tts", f"downloading {name}")
        with requests.get(KOKORO_MODEL_URL + name, stream=True, timeout=600) as r:
            r.raise_for_status()
            with open(p, "wb") as f:
                for chunk in r.iter_content(1 << 20):
                    f.write(chunk)


def _synth_kokoro(text: str, voice: str, speed: float) -> np.ndarray:
    samples, sr = _kokoro().create(text, voice=voice, speed=speed, lang="en-us")
    assert sr == SR
    return samples.astype(np.float32)


def _synth_elevenlabs(text: str, voice_id: str, video_id: str | None) -> np.ndarray:
    import requests
    import soundfile as sf
    key = config.secret("ELEVENLABS_API_KEY")
    est = len(text) / 1000 * costs.ELEVENLABS_USD_PER_1K_CHARS
    costs.guard(est, "elevenlabs")
    r = requests.post(
        f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}?output_format=pcm_24000",
        headers={"xi-api-key": key, "Content-Type": "application/json"},
        json={"text": text, "model_id": "eleven_multilingual_v2",
              "voice_settings": {"stability": 0.5, "similarity_boost": 0.75}}, timeout=120)
    r.raise_for_status()
    costs.record("elevenlabs", "tts", est, len(text), video_id)
    return np.frombuffer(r.content, dtype="<i2").astype(np.float32) / 32768.0


def _synth_google(text: str, voice: str, video_id: str | None = None) -> np.ndarray:
    """Google Cloud Text-to-Speech with an API key restricted to the TTS API (GOOGLE_TTS_API_KEY).
    Has a free monthly tier; usage above it is billed by Google, so it is budget-guarded here."""
    import base64
    import requests
    key = config.secret("GOOGLE_TTS_API_KEY")
    if not key:
        raise RuntimeError("GOOGLE_TTS_API_KEY missing")
    costs.guard(len(text) / 1e6 * 30, "google-tts")
    lang = "-".join(voice.split("-")[:2])
    r = requests.post("https://texttospeech.googleapis.com/v1/text:synthesize", params={"key": key},
                      json={"input": {"text": text}, "voice": {"languageCode": lang, "name": voice},
                            "audioConfig": {"audioEncoding": "LINEAR16", "sampleRateHertz": SR}},
                      timeout=120)
    r.raise_for_status()
    raw = base64.b64decode(r.json()["audioContent"])
    return np.frombuffer(raw[44:], dtype="<i2").astype(np.float32) / 32768.0


def synth(text: str, video_id: str | None = None) -> np.ndarray:
    provider = config.get("tts.provider", "kokoro")
    spoken = normalize_for_speech(text)
    if provider == "elevenlabs" and config.secret("ELEVENLABS_API_KEY"):
        audio = _synth_elevenlabs(spoken, config.get("tts.elevenlabs_voice_id"), video_id)
    elif provider == "google" and config.secret("GOOGLE_TTS_API_KEY"):
        audio = _synth_google(spoken, config.get("tts.google_voice"), video_id)
    else:
        audio = _synth_kokoro(spoken, config.get("tts.voice", "af_heart"), float(config.get("tts.speed", 1.0)))
    return trim_silence(audio)


def trim_silence(a: np.ndarray, thresh: float = 0.01, pad: float = 0.04) -> np.ndarray:
    idx = np.where(np.abs(a) > thresh)[0]
    if len(idx) == 0:
        return a
    s = max(0, idx[0] - int(pad * SR))
    e = min(len(a), idx[-1] + int(pad * SR))
    return a[s:e]


def narrate_scene(text: str, fps: int, video_id: str | None = None,
                  gap: float = 0.28, tail: float = 0.45, head: float = 0.15):
    """Synthesize a scene. Returns (audio, cues) where cues = [(start, end, sentence)] in seconds.
    The audio length is padded to a whole number of video frames."""
    sentences = split_sentences(text)
    chunks, cues, t = [np.zeros(int(head * SR), np.float32)], [], head
    for i, s in enumerate(sentences):
        a = synth(s, video_id)
        dur = len(a) / SR
        cues.append((t, t + dur, s))
        chunks.append(a)
        t += dur
        g = gap if i < len(sentences) - 1 else tail
        chunks.append(np.zeros(int(g * SR), np.float32))
        t += g
    audio = np.concatenate(chunks) if chunks else np.zeros(int(SR), np.float32)
    n_frames = int(np.ceil(len(audio) / SR * fps))
    target = int(round(n_frames / fps * SR))
    if len(audio) < target:
        audio = np.concatenate([audio, np.zeros(target - len(audio), np.float32)])
    return audio[:target], cues
