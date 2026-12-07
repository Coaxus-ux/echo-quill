"""Base text-to-speech: Kokoro locally, or OpenAI when a key is set. American English only."""

from __future__ import annotations

import io
import os
import threading
from functools import lru_cache

import numpy as np
import soundfile as sf

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KOKORO_DIR = os.path.join(ROOT, "models", "kokoro")
KOKORO_FILES = ("kokoro-v1.0.onnx", "voices-v1.0.bin")

# Display names; the UI adds "female"/"male" from the af_/am_ prefix, translated.
KOKORO_VOICES = {
    "af_heart": "Heart",
    "af_bella": "Bella",
    "af_nicole": "Nicole",
    "af_sarah": "Sarah",
    "am_michael": "Michael",
    "am_adam": "Adam",
    "am_eric": "Eric",
}
DEFAULT_VOICE = "af_heart"
OPENAI_VOICES = {"marin": "Marin", "cedar": "Cedar", "coral": "Coral", "alloy": "Alloy", "ash": "Ash", "sage": "Sage"}
OPENAI_MODEL = os.environ.get("OPENAI_TTS_MODEL", "gpt-4o-mini-tts")
OPENAI_INSTRUCTIONS = (
    "Speak with a neutral General American accent, as a clear audiobook narrator, "
    "at a natural pace. Use natural connected speech: link words the way a native "
    "speaker does (final consonant into a following vowel, linking r, glides between vowels) "
    "instead of separating them."
)

_kokoro_lock = threading.Lock()  # the ONNX session is not safe for concurrent runs


@lru_cache(maxsize=1)
def kokoro():
    from kokoro_onnx import Kokoro

    return Kokoro(*(os.path.join(KOKORO_DIR, f) for f in KOKORO_FILES))


def kokoro_installed() -> bool:
    return all(os.path.exists(os.path.join(KOKORO_DIR, f)) for f in KOKORO_FILES)


def openai_available() -> bool:
    return bool(os.environ.get("OPENAI_API_KEY"))


def engines() -> dict:
    out = {"kokoro": {"label": "Kokoro (local, free)", "voices": KOKORO_VOICES}}
    if openai_available():
        out["openai"] = {"label": f"OpenAI {OPENAI_MODEL}", "voices": OPENAI_VOICES}
    return out


def pick(engine: str, voice: str) -> tuple[str, str]:
    """The requested engine and voice, or the closest ones that exist."""
    available = engines()
    if engine not in available:
        engine = "kokoro"
    if voice not in available[engine]["voices"]:
        voice = next(iter(available[engine]["voices"]))
    return engine, voice


def _openai(text: str, voice: str) -> tuple[np.ndarray, int]:
    if not openai_available():
        raise RuntimeError("OPENAI_API_KEY is not set")
    from openai import OpenAI

    resp = OpenAI().audio.speech.create(
        model=OPENAI_MODEL, voice=voice, input=text,
        instructions=OPENAI_INSTRUCTIONS, response_format="wav",
    )
    x, sr = sf.read(io.BytesIO(resp.read()), dtype="float32", always_2d=True)
    return x.mean(axis=1), sr


def base_tts(text: str, engine: str, voice: str) -> tuple[np.ndarray, int]:
    """Mono float32 speech and its sample rate."""
    assert text.strip(), "nothing to synthesise"
    if engine == "openai":
        return _openai(text, voice)
    if voice not in KOKORO_VOICES:
        voice = DEFAULT_VOICE
    with _kokoro_lock:
        a, sr = kokoro().create(text, voice=voice, lang="en-us")
    return a.astype(np.float32), sr


@lru_cache(maxsize=4096)
def ipa(word: str) -> str:
    try:
        return kokoro().tokenizer.phonemize(word, "en-us").strip(" .")
    except Exception:  # a word the phonemiser cannot handle just shows no IPA
        return ""
