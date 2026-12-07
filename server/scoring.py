"""Compare a learner's recording against the reference (TTS) audio.

The comparison is acoustic, not phonetic: both signals become log-mel
sequences, aligned with DTW, and the alignment cost becomes the score. Pitch
contours (z-scored per speaker) are compared along the same alignment.

Both signals are put through the same noise conditions before comparing:
whatever the learner's microphone could not catch above its background noise
is hidden in the reference as well, and pauses are left out of both, so a
quiet or noisy take is not marked down for its recording.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import numpy as np
from scipy.ndimage import binary_dilation, uniform_filter1d

from . import align
from .audio import (DYN_RANGE_DB, HOP, SR, WIN, TakeQuality, assess, log_mel, mel_power, noise_profile,
                    trim_silence, voiced_bounds)

# Cost -> 0-100 anchors per reference kind.
# "clone" (OpenVoice timbre) and "plain" (stock Kokoro voice), from scripts/calibrate.py:
#   clone: native-like 0.55-0.59, Spanish-accented 0.71-0.77, a different sentence 0.82-0.90.
# "seedvc" (Seed-VC timbre), from the learner's own takes: right sentence and a
#   different one keep the means they had before noise matching (0.84 and 0.94).
ANCHORS = {"clone": (0.51, 0.85), "plain": (0.49, 0.90), "seedvc": (0.49, 0.92)}
# Mean gap between z-scored pitch contours: native-like ~0.78, Spanish-accented ~1.12.
INTONATION_ANCHORS = (0.65, 1.20)
WEIGHTS = {"pronunciation": 0.7, "rhythm": 0.15, "intonation": 0.15}

GATE_OVER_NOISE = 4.0  # spectral detail under 4x the learner's noise counts as silence
PAUSE_DROP_DB = (12.0, 35.0)  # frames this far under the speech peak are pauses
PAUSE_MARGIN_DB = 18.0  # ...but never closer than this to the noise floor


@dataclass
class Result:
    score: float
    pronunciation: float
    intonation: float | None
    rhythm: float
    cost: float
    duration_ratio: float
    words: list[dict]
    ref_spec: list[list[float]]
    user_spec: list[list[float]]
    path: list[list[int]]
    quality: dict

    def as_dict(self) -> dict:
        return dict(self.__dict__)


@dataclass
class _Spectra:
    """Gated log-mel of the speech frames of one signal, and where those frames were."""

    log_mel: np.ndarray
    kept: np.ndarray  # indices of the kept frames in the trimmed signal
    audio: np.ndarray  # the trimmed signal


def _band_level(mel: np.ndarray) -> np.ndarray:
    """Typical speech power per band: 90th percentile over the louder half of the frames."""
    e = mel.sum(axis=1)
    loud = e >= np.percentile(e, 50)
    return np.percentile(mel[loud], 90, axis=0) + 1e-12


def _matched_floor(m_r, m_u, n_r, n_u) -> tuple[np.ndarray, np.ndarray]:
    """Per-band gates for each signal at the same distance under its own speech level.

    The distance is set by whichever signal is noisier, so detail only one of
    them could show does not count.
    """
    l_r, l_u = _band_level(m_r), _band_level(m_u)
    rel = np.maximum(n_u * GATE_OVER_NOISE / l_u, n_r * GATE_OVER_NOISE / l_r)
    rel = np.clip(rel, 10 ** (-DYN_RANGE_DB / 10), 1.0)
    return rel * l_r, rel * l_u


def _gate(mel: np.ndarray, gate: np.ndarray) -> np.ndarray:
    """Mel power with every bin under the gate (judged over 3 frames) set to zero."""
    smooth = uniform_filter1d(mel, 3, axis=0)
    return np.where(smooth > gate, mel, 0.0)


def _speech_mask(mel: np.ndarray, drop_db: float) -> np.ndarray:
    e = 10 * np.log10(mel.sum(axis=1) + 1e-12)
    keep = e > np.percentile(e, 95) - drop_db
    keep = binary_dilation(keep, iterations=3)  # keep 30 ms either side of each burst
    return keep if keep.sum() >= 3 else np.ones_like(keep)


def _spectra(ref: np.ndarray, user: np.ndarray) -> tuple[_Spectra, _Spectra]:
    """Trimmed, gated, pause-free spectra of both signals."""
    n_r, n_u = noise_profile(ref), noise_profile(user)
    ref, user = trim_silence(ref), trim_silence(user)
    m_r, m_u = mel_power(ref), mel_power(user)
    g_r, g_u = _matched_floor(m_r, m_u, n_r, n_u)
    m_r, m_u = _gate(m_r, g_r), _gate(m_u, g_u)
    snr = 10 * np.log10(np.percentile(m_u.sum(1), 95) / (n_u.sum() + 1e-12) + 1e-12)
    drop = float(np.clip(snr - PAUSE_MARGIN_DB, *PAUSE_DROP_DB))
    k_r, k_u = _speech_mask(m_r, drop), _speech_mask(m_u, drop)
    s_r = _Spectra(np.log(m_r + g_r)[k_r], np.flatnonzero(k_r), ref)
    s_u = _Spectra(np.log(m_u + g_u)[k_u], np.flatnonzero(k_u), user)
    return s_r, s_u


def _normalise(s_r: _Spectra, s_u: _Spectra) -> tuple[np.ndarray, np.ndarray]:
    """Remove each signal's mean per band (loudness, mic colour) and scale both alike.

    One scale for both, from the reference: scaling the learner by their own
    spread would blow up bands where only their noise varies.
    """
    scale = float(s_r.log_mel.std(axis=0).mean()) + 1e-6
    f_r = (s_r.log_mel - s_r.log_mel.mean(axis=0)) / scale
    f_u = (s_u.log_mel - s_u.log_mel.mean(axis=0)) / scale
    return f_r, f_u


def _scale(cost: float, mode: str) -> float:
    good, bad = ANCHORS[mode]
    return float(np.clip(100 * (bad - cost) / (bad - good), 0, 100))


def _rhythm(path: np.ndarray, n_r: int, n_u: int) -> float:
    """Overall tempo is free; uneven timing bends the warping path away from a line."""
    ratio = n_u / max(n_r, 1)
    bend = np.abs(path[:, 1] - path[:, 0] * ratio).mean() / max(n_u, 1)
    return float(np.clip(100 * (1 - bend / 0.12), 0, 100))


def pitch_semitones(x: np.ndarray) -> np.ndarray:
    """F0 per 10 ms frame in semitones (median-smoothed); NaN when unvoiced."""
    import librosa
    from scipy.ndimage import median_filter

    f0, _, _ = librosa.pyin(x, fmin=65, fmax=400, sr=SR, frame_length=1024, hop_length=HOP, center=False)
    st = 12 * np.log2(f0 / 100.0)
    voiced = ~np.isnan(st)
    if voiced.sum() > 7:
        st[voiced] = median_filter(st[voiced], size=7)  # removes octave jumps
    return st


def _intonation(s_r: _Spectra, s_u: _Spectra, path: np.ndarray) -> float | None:
    """Contour shape along the alignment; register and range do not count."""
    p_r, p_u = pitch_semitones(s_r.audio), pitch_semitones(s_u.audio)
    i = np.clip(s_r.kept[path[:, 0]], 0, len(p_r) - 1)
    j = np.clip(s_u.kept[path[:, 1]], 0, len(p_u) - 1)
    a, b = p_r[i], p_u[j]
    ok = ~(np.isnan(a) | np.isnan(b))
    if ok.sum() <= 20:
        return None
    a, b = a[ok], b[ok]
    gap = float(np.abs((a - a.mean()) / (a.std() + 1e-6) - (b - b.mean()) / (b.std() + 1e-6)).mean())
    good, bad = INTONATION_ANCHORS
    return float(np.clip(100 * (bad - gap) / (bad - good), 0, 100))


def word_spans(weights: list[int], n_frames: int) -> list[tuple[int, int]]:
    """Spread words over the reference frames in proportion to their phoneme count."""
    assert n_frames > 0 and all(w > 0 for w in weights)
    total = max(sum(weights), 1)
    edges = np.round(np.cumsum([0, *weights]) / total * n_frames).astype(int)
    return [(int(edges[k]), max(int(edges[k + 1]), int(edges[k]) + 1)) for k in range(len(weights))]


def _word_scores(words, weights, path, steps, n_ref: int, cost: float, mode: str) -> list[dict]:
    """Mean local cost over each word's share of the reference."""
    if not words:
        return []
    per_ref, cnt = np.zeros(n_ref), np.zeros(n_ref)
    np.add.at(per_ref, path[:, 0], steps)
    np.add.at(cnt, path[:, 0], 1)
    per_ref = per_ref / np.maximum(cnt, 1)
    out = []
    for w, (a, b) in zip(words, word_spans(weights or [len(w) for w in words], n_ref)):
        c = float(per_ref[a:b].mean()) if b > a else cost
        out.append({"word": w, "start": a, "end": b, "cost": round(c, 3), "score": round(_scale(c, mode), 1)})
    return out


def _total(pron: float, rhythm: float, inton: float | None) -> float:
    parts = [(pron, WEIGHTS["pronunciation"]), (rhythm, WEIGHTS["rhythm"])]
    if inton is not None:
        parts.append((inton, WEIGHTS["intonation"]))
    return sum(s * w for s, w in parts) / sum(w for _, w in parts)


def _for_browser(lm: np.ndarray) -> list[list[float]]:
    return np.round(lm[::2], 2).tolist()  # every 2nd frame is enough to draw


def compare(ref: np.ndarray, user: np.ndarray, words: list[str] | None = None,
            weights: list[int] | None = None, mode: str = "plain") -> Result:
    """Score a conditioned 16 kHz take against its conditioned reference."""
    assert mode in ANCHORS, f"unknown reference mode {mode!r}"
    assert ref.ndim == 1 and user.ndim == 1 and len(ref) > WIN and len(user) > WIN
    quality: TakeQuality = assess(user)
    s_r, s_u = _spectra(ref, user)
    f_r, f_u = _normalise(s_r, s_u)
    cost, path, steps = align.dtw(f_r, f_u)
    pron = _scale(cost, mode)
    rhythm = _rhythm(path, len(f_r), len(f_u))
    try:
        inton = _intonation(s_r, s_u, path)
    except Exception:  # pyin fails on some very short or silent takes
        inton = None
    return Result(
        score=round(_total(pron, rhythm, inton), 1), pronunciation=round(pron, 1),
        intonation=None if inton is None else round(inton, 1), rhythm=round(rhythm, 1),
        cost=round(cost, 4), duration_ratio=round(len(f_u) / max(len(f_r), 1), 3),
        words=_word_scores(words, weights, path, steps, len(f_r), cost, mode),
        ref_spec=_for_browser(s_r.log_mel), user_spec=_for_browser(s_u.log_mel),
        path=path[::4].tolist(), quality=quality.as_dict(),
    )


def _locate_features(x: np.ndarray, noise_from: np.ndarray) -> np.ndarray:
    lm = log_mel(x, noise_profile(noise_from))
    return (lm - lm.mean(0)) / (lm.std(0) + 1e-6)


def locate(ref: np.ndarray, ref_next: np.ndarray | None, user: np.ndarray) -> dict:
    """How far into a sentence the reader has got, from their audio since it started.

    The audio is aligned (DTW, open at the reference's end) against the sentence
    followed by the next one. `fraction` is the share of this sentence covered
    (above 1: into the next one); `end` is the second in the user's audio where
    this sentence ended, when it has.
    """
    a0, a1 = voiced_bounds(user)
    if a1 - a0 < SR * 0.25:
        return {"fraction": 0.0, "end": None}
    r = trim_silence(ref)
    joined = np.concatenate([r, trim_silence(ref_next)]) if ref_next is not None else r
    f_u = _locate_features(user[a0:a1], user)
    f_r = _locate_features(joined, ref)
    n_this = max(1, min(len(f_r), 1 + (len(r) - WIN) // HOP))
    j_end, path = align.open_end(f_u, f_r)
    end = None
    if j_end > n_this:
        into_next = np.flatnonzero(path[:, 1] >= n_this)
        end = round((a0 + (int(path[into_next[0], 0]) + 1) * HOP) / SR, 3)
    return {"fraction": round(j_end / n_this, 3), "end": end}


def tokenize_words(text: str) -> list[str]:
    return re.findall(r"[A-Za-z0-9]+(?:['’][A-Za-z]+)*", text)
