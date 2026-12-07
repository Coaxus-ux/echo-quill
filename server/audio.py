"""Signal front end shared by scoring and locating: decoding, conditioning,
mel spectra, background noise, voice activity and take quality."""

from __future__ import annotations

import io
from dataclasses import asdict, dataclass

import numpy as np
import soundfile as sf
from scipy.signal import butter, resample_poly, sosfiltfilt

SR = 16000
HOP = 160  # 10 ms
WIN = 400  # 25 ms
N_FFT = 512
N_MELS = 40
DYN_RANGE_DB = 40  # detail further below the loudest bin is ignored
MAX_SECONDS = 120

# Under 70 Hz there is only rumble, DC and mains hum, never speech.
_HIGHPASS = butter(4, 70, btype="highpass", fs=SR, output="sos")
# 250-3000 Hz carries most speech energy and little of a typical mic's hiss.
_SPEECH_BAND = butter(4, [250, 3000], btype="bandpass", fs=SR, output="sos")
_FILTER_PAD = 3 * 2 * 4 + 1  # sosfiltfilt's default padding for a 4th-order filter

# Take quality: below this speech-to-noise ratio the score drifts too far to trust
# (simulated on real takes: at 20-25 dB SNR the sounds score moves ~0.4x the gap
# between the right sentence and a wrong one).
MIN_SNR_DB = 20.0
QUIET_LEVEL_DB = -45.0
CLIP_SHARE = 0.001


def decode(data: bytes) -> tuple[np.ndarray, int]:
    """Mono float32 samples and their rate, from any file soundfile reads.

    Raises ValueError for empty, unreadable or over-long audio.
    """
    if not data:
        raise ValueError("empty audio")
    try:
        x, sr = sf.read(io.BytesIO(data), dtype="float32", always_2d=True)
    except (sf.LibsndfileError, RuntimeError) as e:
        raise ValueError(f"unreadable audio: {e}") from e
    if sr <= 0 or x.shape[0] == 0 or x.shape[0] > sr * MAX_SECONDS:
        raise ValueError("audio empty or longer than allowed")
    return x.mean(axis=1), int(sr)


def resample(x: np.ndarray, sr: int, target: int) -> np.ndarray:
    assert x.ndim == 1 and sr > 0 and target > 0
    if sr == target:
        return x.astype(np.float32)
    g = np.gcd(int(sr), int(target))
    return resample_poly(x, int(target) // g, int(sr) // g).astype(np.float32)


def to_16k(x: np.ndarray, sr: int) -> np.ndarray:
    return resample(x, sr, SR)


def condition(x: np.ndarray) -> np.ndarray:
    """High-pass at 70 Hz: drops DC offset, rumble, handling noise and hum."""
    assert x.ndim == 1
    if len(x) <= _FILTER_PAD:
        return x.astype(np.float32)
    return sosfiltfilt(_HIGHPASS, x).astype(np.float32)


def prepare(x: np.ndarray, sr: int) -> np.ndarray:
    """16 kHz mono, conditioned: the form every comparison starts from."""
    return condition(to_16k(x, sr))


def load_audio(data: bytes) -> np.ndarray:
    return prepare(*decode(data))


def frames(x: np.ndarray) -> np.ndarray:
    assert x.ndim == 1
    if len(x) < WIN:
        x = np.pad(x, (0, WIN - len(x)))
    n = 1 + (len(x) - WIN) // HOP
    idx = np.arange(WIN)[None, :] + HOP * np.arange(n)[:, None]
    return x[idx]


def _mel_filterbank() -> np.ndarray:
    def hz2mel(f):
        return 2595 * np.log10(1 + f / 700)

    def mel2hz(m):
        return 700 * (10 ** (m / 2595) - 1)

    pts = mel2hz(np.linspace(hz2mel(60), hz2mel(7600), N_MELS + 2))
    bins = np.floor((N_FFT + 1) * pts / SR).astype(int)
    fb = np.zeros((N_MELS, N_FFT // 2 + 1))
    for m in range(1, N_MELS + 1):
        lo, c, hi = bins[m - 1], bins[m], bins[m + 1]
        if c > lo:
            fb[m - 1, lo:c] = (np.arange(lo, c) - lo) / (c - lo)
        if hi > c:
            fb[m - 1, c:hi] = (hi - np.arange(c, hi)) / (hi - c)
    return fb


_FB = _mel_filterbank()
_WINDOW = np.hanning(WIN)


def mel_power(x: np.ndarray) -> np.ndarray:
    """Pre-emphasised mel power spectrum, one row per 10 ms frame."""
    assert x.ndim == 1 and len(x) > 0
    x = np.append(x[0], x[1:] - 0.97 * x[:-1])
    spec = np.abs(np.fft.rfft(frames(x) * _WINDOW, n=N_FFT)) ** 2
    return spec @ _FB.T


def noise_profile(x: np.ndarray) -> np.ndarray:
    """Per-band background noise: mean of the quietest 10 % of frames.

    Taken from the untrimmed take, whose leading and trailing pauses are room noise.
    """
    mel = mel_power(x)
    e = mel.sum(axis=1)
    quiet = e <= np.percentile(e, 10)
    return mel[quiet].mean(axis=0)


def log_mel(x: np.ndarray, noise: np.ndarray | None = None) -> np.ndarray:
    mel = mel_power(x)
    if noise is not None:
        assert noise.shape == (N_MELS,)
        mel = np.maximum(mel - noise, 0.1 * mel)  # spectral subtraction with a -10 dB floor
    floor = mel.max() * 10 ** (-DYN_RANGE_DB / 10) + 1e-10
    return np.log(mel + floor)


def frame_db(x: np.ndarray, smooth: int = 10) -> np.ndarray:
    """Frame energy in dB, smoothed over `smooth` frames so noise flicker is not speech."""
    assert smooth >= 1
    p = (frames(x) ** 2).mean(axis=1)
    p = np.convolve(p, np.ones(smooth) / smooth, mode="same")
    return 10 * np.log10(p + 1e-12)


def voiced_bounds(x: np.ndarray) -> tuple[int, int]:
    """Sample range between the first and last frame that stands out from the background."""
    if len(x) < WIN:
        return 0, len(x)
    e = frame_db(x)
    peak, floor = np.percentile(e, 99), np.percentile(e, 10)
    # 12 dB over the room noise but never above peak-25 dB, since soft consonants
    # sit 20-30 dB under the peak; in loud rooms still 6 dB clear of the noise.
    thr = max(peak - 35, min(floor + 12, max(peak - 25, floor + 6)), -60)
    voiced = np.where(e > thr)[0]
    if len(voiced) == 0:
        return 0, len(x)
    a = max(0, voiced[0] * HOP - 1600)
    b = min(len(x), voiced[-1] * HOP + WIN + 1600)
    return int(a), int(b)


def trim_silence(x: np.ndarray) -> np.ndarray:
    a, b = voiced_bounds(x)
    return x[a:b]


@dataclass(frozen=True)
class TakeQuality:
    """How well the microphone caught the reader, and whether the score can be trusted."""

    snr_db: float
    level_db: float
    clipped: bool
    issue: str | None  # "quiet", "noisy", "clipped" or None

    @property
    def reliable(self) -> bool:
        return self.issue is None

    def as_dict(self) -> dict:
        return {**asdict(self), "reliable": self.reliable}


def assess(x: np.ndarray) -> TakeQuality:
    """Speech-band SNR, speech level and clipping of a conditioned 16 kHz take."""
    assert x.ndim == 1
    if len(x) <= max(WIN, _FILTER_PAD):
        return TakeQuality(0.0, -120.0, False, "quiet")
    e = frame_db(sosfiltfilt(_SPEECH_BAND, x).astype(np.float32), smooth=5)
    level = float(np.percentile(e, 95))
    snr = level - float(np.percentile(e, 10))
    peak = float(np.abs(x).max())
    clipped = peak > 0.9 and float((np.abs(x) > 0.97 * peak).mean()) > CLIP_SHARE
    issue = None
    if clipped:
        issue = "clipped"
    elif snr < MIN_SNR_DB:
        issue = "quiet" if level < QUIET_LEVEL_DB else "noisy"
    return TakeQuality(round(snr, 1), round(level, 1), clipped, issue)
