"""Check that the scorer separates good, accented and wrong readings.

Stand-in "learners" are macOS `say` voices. For each one we enrol its voice
(Rainbow Passage), build the cloned reference (Kokoro af_heart -> learner
timbre) and compare it with:
  same  - the learner voice reading the same sentence
  wrong - the learner voice reading a different sentence
Spanish voices reading English give an "accented" middle ground.

Run: .venv/bin/python scripts/calibrate.py
"""

import os
import subprocess
import sys
import tempfile

import numpy as np
import soundfile as sf

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from server import audio, profile, scoring, synth  # noqa: E402
from server.clone import SR  # noqa: E402

SENTENCES = [
    "She walked through the old market, looking for something she could not name.",
    "The weather report said it would rain all weekend, so we stayed inside.",
    "Three thousand birds flew over the river before the sun went down.",
    "I thought he would call me back, but he never did.",
]
LEARNERS = {
    "US": ["Samantha", "Reed (English (US))", "Flo (English (US))"],
    "GB": ["Daniel"],
    "ES-accent": ["Mónica", "Paulina", "Reed (Spanish (Spain))"],
}
TMP = tempfile.mkdtemp()


def say(text: str, voice: str) -> np.ndarray:
    p = os.path.join(TMP, "s.wav")
    subprocess.run(["say", "-v", voice, "-o", p, "--data-format=LEI16@22050", text], check=True)
    x, _ = sf.read(p, dtype="float32")
    return x


def noisy(x: np.ndarray, snr_db: float = 28, pad_s: float = 1.0, seed: int = 0) -> np.ndarray:
    """Room-like take: pinkish noise at the given SNR plus noise-only padding at both ends."""
    rng = np.random.default_rng(seed)
    pad = np.zeros(int(16000 * pad_s), dtype=np.float32)
    y = np.concatenate([pad, x, pad])
    n = np.cumsum(rng.standard_normal(len(y)))  # brown-ish
    n = n - np.convolve(n, np.ones(400) / 400, mode="same")  # drop DC drift
    n += 0.5 * rng.standard_normal(len(y))
    speech_rms = np.sqrt(np.mean(x**2))
    n *= speech_rms / (np.sqrt(np.mean(n**2)) * 10 ** (snr_db / 20))
    return (y + n).astype(np.float32)


def fmt(rs) -> str:
    def m(key):
        v = [getattr(r, key) for r in rs if getattr(r, key) is not None]
        return f"{np.mean(v):5.1f}" if v else "  -  "
    return (f"cost={np.mean([r.cost for r in rs]):.3f} total={m('score')} pron={m('pronunciation')} "
            f"inton={m('intonation')} rhythm={m('rhythm')}")


def main() -> None:
    vc = profile.cloner()
    bases = {}

    def base(i: int, voice: str) -> np.ndarray:
        if (i, voice) not in bases:
            a, sr = synth.base_tts(SENTENCES[i], "kokoro", voice)
            bases[i, voice] = audio.resample(a, sr, SR)
        return bases[i, voice]

    def cloned(i: int, tgt) -> np.ndarray:
        """Same recipe as the app: nearest base voice, two converter passes."""
        v = profile.closest_base_voice(tgt)
        out = vc.convert(base(i, v), profile.source_embedding("kokoro", v), tgt)
        return vc.convert(out, vc.embedding(out), tgt)

    plain_refs = [audio.prepare(base(i, "af_heart"), SR) for i in range(len(SENTENCES))]

    print("== Separation (cloned reference unless marked plain) ==")
    for group, voices in LEARNERS.items():
        for v in voices:
            tgt = vc.embedding(say(profile.ENROL_TEXT, v))
            print(f"{group:9s} {v}  (base voice: {profile.closest_base_voice(tgt)})")
            res = {"plain/same": [], "same": [], "noise28dB": [], "noise20dB": [], "wrong": [], "wrong+noise": []}
            for i, s in enumerate(SENTENCES):
                ref = audio.prepare(cloned(i, tgt), SR)
                same = audio.prepare(say(s, v), SR)
                wrong = audio.prepare(say(SENTENCES[(i + 1) % len(SENTENCES)], v), SR)
                res["plain/same"].append(scoring.compare(plain_refs[i], same, mode="plain"))
                res["same"].append(scoring.compare(ref, same, mode="clone"))
                res["noise28dB"].append(scoring.compare(ref, audio.condition(noisy(same, 28, seed=i)), mode="clone"))
                res["noise20dB"].append(scoring.compare(ref, audio.condition(noisy(same, 20, seed=i)), mode="clone"))
                res["wrong"].append(scoring.compare(ref, wrong, mode="clone"))
                res["wrong+noise"].append(scoring.compare(ref, audio.condition(noisy(wrong, 28, seed=i)), mode="clone"))
            for k, rs in res.items():
                print(f"    {k:12s} {fmt(rs)}")

    print("\n== Word localisation: one word swapped, lowest-scoring word should be it ==")
    swaps = [
        ("She walked through the old market, looking for something she could not name.", "name", "find"),
        ("She walked through the old market, looking for something she could not name.", "market", "garden"),
        ("The weather report said it would rain all weekend, so we stayed inside.", "weather", "father"),
        ("Three thousand birds flew over the river before the sun went down.", "river", "city"),
        ("I thought he would call me back, but he never did.", "call", "pay"),
    ]
    hits = 0
    for text, old, new in swaps:
        a, sr = synth.base_tts(text, "kokoro", "af_heart")
        b, sr2 = synth.base_tts(text.replace(old, new), "kokoro", "am_michael")
        words = scoring.tokenize_words(text)
        weights = [max(len(synth.ipa(w.lower()).replace("ˈ", "").replace("ˌ", "")), 1) for w in words]
        r = scoring.compare(audio.prepare(a, sr), audio.prepare(b, sr2), words, weights)
        ranked = sorted(r.words, key=lambda w: w["score"])
        worst = [w["word"] for w in ranked[:3]]
        hit = old in worst
        hits += hit
        print(f"    {old:>8s}->{new:<7s} worst3={worst} {'OK' if hit else 'MISS'}")
    print(f"    {hits}/{len(swaps)} swapped words in the 3 lowest")


if __name__ == "__main__":
    main()
