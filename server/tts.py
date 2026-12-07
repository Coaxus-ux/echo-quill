"""Reference audio: base TTS converted to the learner's timbre, cached on disk.

A sentence is synthesised once per engine, voice, voice profile and converter,
and always played at its own speed.
"""

from __future__ import annotations

import hashlib
import os
import threading
import uuid

import numpy as np
import soundfile as sf

from . import profile, synth
from .audio import resample

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.path.join(ROOT, "data", "cache")
os.makedirs(CACHE, exist_ok=True)

CLONERS = {
    "seedvc": "Seed-VC (closer to you)",
    "openvoice": "OpenVoice (faster, less like you)",
}
# Striped locks: a fixed set, so requests for one sentence wait for each other
# without keeping a lock per sentence forever.
_LOCKS = tuple(threading.Lock() for _ in range(64))
_seedvc = None
_seedvc_lock = threading.Lock()


def cloners() -> dict:
    from . import seedvc

    return {k: v for k, v in CLONERS.items() if k != "seedvc" or seedvc.available()}


def setup_status() -> dict:
    """What is installed, for the getting-started guide in the UI."""
    from . import seedvc

    return {
        "kokoro": synth.kokoro_installed(),
        "openvoice": profile.converter_installed()
        and os.path.isdir(os.path.join(ROOT, "vendor", "OpenVoice", "openvoice")),
        "seedvc": seedvc.available(),
        "openai": synth.openai_available(),
    }


def seedvc_model():
    """Loaded once; the lock stops the warm-up thread and a request loading it twice."""
    global _seedvc
    with _seedvc_lock:
        if _seedvc is None:
            from .seedvc import SeedVC

            # 8 steps in fp16 on the M5: Resemblyzer similarity ~0.85 (0.86 at
            # 25 steps, 0.72 for OpenVoice) at 0.65x real time. A 15 s voice
            # prompt leaves room for longer sentences.
            _seedvc = SeedVC(diffusion_steps=8, ref_seconds=15, fp16=True)
        return _seedvc


def _plan(engine: str, voice: str, clone: bool, converter: str) -> tuple[str, str | None, str]:
    """Voice, profile id and scoring mode ('plain', 'clone' for OpenVoice or 'seedvc')."""
    pid = profile.profile_id() if clone and profile.converter_installed() else None
    if pid is None:
        return voice, None, "plain"
    mode = "seedvc" if converter == "seedvc" and "seedvc" in cloners() else "clone"
    if engine == "kokoro":
        voice = profile.profile_meta()["base_voice"]
    return voice, pid, mode


def _cache_key(text: str, engine: str, voice: str, pid: str | None, mode: str) -> str:
    # The OpenAI prompt shapes the audio, so it is part of the key; Kokoro keys
    # stay as they were (no need to resynthesise and re-clone them).
    style = f"|{hashlib.sha256(synth.OPENAI_INSTRUCTIONS.encode()).hexdigest()[:8]}" if engine == "openai" else ""
    return hashlib.sha256(f"v4|{engine}|{voice}|{pid}|{mode}|{text}{style}".encode()).hexdigest()[:24]


def reference(text: str, engine: str, voice: str, clone: bool, converter: str = "seedvc") -> tuple[bytes, str]:
    """WAV bytes of the reference reading, and its scoring mode."""
    voice, pid, mode = _plan(engine, voice, clone, converter)
    key = _cache_key(text, engine, voice, pid, mode)
    path = os.path.join(CACHE, f"{key}.wav")
    with _LOCKS[int(key[:8], 16) % len(_LOCKS)]:
        if not os.path.exists(path):
            _generate(text, engine, voice, pid, mode, path)
    with open(path, "rb") as f:
        return f.read(), mode


def _openvoice(a: np.ndarray, sr: int, engine: str, voice: str, pid: str) -> tuple[np.ndarray, int]:
    from .clone import SR

    # Two passes: the second starts from audio already close to the learner
    # and removes more of the base voice (0.87 -> 0.89 similarity).
    vc, tgt = profile.cloner(), profile.target_embedding(pid)
    a = vc.convert(resample(a, sr, SR), profile.source_embedding(engine, voice), tgt)
    return vc.convert(a, vc.embedding(a), tgt), SR


def _seedvc_convert(a: np.ndarray, sr: int, pid: str) -> tuple[np.ndarray, int]:
    from .seedvc import SR

    m = seedvc_model()
    m.set_reference(profile.enrolment_audio(SR), pid)
    return m.convert(resample(a, sr, SR)), SR


def _generate(text: str, engine: str, voice: str, pid: str | None, mode: str, path: str) -> None:
    a, sr = synth.base_tts(text, engine, voice)
    if mode == "clone":
        a, sr = _openvoice(a, sr, engine, voice, pid)
    elif mode == "seedvc":
        a, sr = _seedvc_convert(a, sr, pid)
    a = a / max(float(np.abs(a).max()), 1e-6) * 0.9
    tmp = f"{path}.{uuid.uuid4().hex}.tmp"  # written aside, then renamed: readers never see half a file
    sf.write(tmp, a, sr, format="WAV", subtype="PCM_16")
    os.replace(tmp, path)

