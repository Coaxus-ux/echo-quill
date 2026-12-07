"""OpenVoice vs Seed-VC on the enrolled voice.

The converters get the FIRST half of data/voice/enrolment.wav as the voice to
copy; similarity is judged against the SECOND half, which neither has seen.
Three judges, because each converter ships its own speaker encoder:
  ov   - OpenVoice tone-colour encoder (favours OpenVoice)
  cam  - CAM++ (used inside Seed-VC, favours Seed-VC)
  rsz  - Resemblyzer (neutral; the judge in Seed-VC's own EVAL.md)
"kept" is the scorer's DTW cost between the American base reading and the
converted one: lower means the pronunciation survived the conversion.

Writes the audio to samples/clone-compare/ to listen to.
Run: .venv/bin/python scripts/compare_cloning.py
"""

import os
import sys
import time
import warnings

warnings.filterwarnings("ignore")
import numpy as np  # noqa: E402
import soundfile as sf  # noqa: E402
import torch  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from server import audio, profile, scoring, synth  # noqa: E402
from server.clone import SR  # noqa: E402
from server.seedvc import SeedVC  # noqa: E402

OUT = os.path.join(ROOT, "samples", "clone-compare")
os.makedirs(OUT, exist_ok=True)
TEXTS = [
    "She walked through the old market, looking for something she could not name. The air smelled of bread and rain.",
    "Three thousand birds flew over the river before the sun went down.",
    "I thought he would call me back, but he never did.",
]


def cos(a, b) -> float:
    a, b = np.asarray(a, dtype=np.float64).ravel(), np.asarray(b, dtype=np.float64).ravel()
    return float(a @ b / (np.linalg.norm(a) * np.linalg.norm(b)))


def build_judges(ov, svc, held: np.ndarray) -> dict:
    """Three speaker-embedding judges, each with its embedding of the held-out half."""
    import torchaudio
    from resemblyzer import VoiceEncoder, preprocess_wav

    rsz = VoiceEncoder("cpu")

    def cam_emb(x):
        w = torch.tensor(x).unsqueeze(0)
        w16 = torchaudio.functional.resample(w, SR, 16000).to(svc.device)
        f = torchaudio.compliance.kaldi.fbank(w16, num_mel_bins=80, dither=0, sample_frequency=16000)
        return svc.campplus((f - f.mean(0, keepdim=True)).unsqueeze(0)).detach().cpu().numpy()

    def rsz_emb(x):
        return rsz.embed_utterance(preprocess_wav(audio.resample(x, SR, 16000), source_sr=16000))

    return {
        "ov": (lambda x: ov.embedding(x).cpu().numpy(), ov.embedding(held).cpu().numpy()),
        "cam": (cam_emb, cam_emb(held)),
        "rsz": (rsz_emb, rsz_emb(held)),
    }


def build_systems(ov, svc, seen: np.ndarray, src_se, tgt_se) -> dict:
    def openvoice(base):
        a = ov.convert(base, src_se, tgt_se)
        return ov.convert(a, ov.embedding(a), tgt_se)

    def seedvc10(base):
        svc.steps = 10
        try:
            return svc.convert(base)
        finally:
            svc.steps = 25

    svc.set_reference(seen, "seen-half")
    return {"openvoice": openvoice, "seedvc_25steps": svc.convert, "seedvc_10steps": seedvc10}


def measure(systems: dict, judges: dict, base_voice: str) -> dict:
    """Per system and sentence: judge similarities, scorer cost against the base and speed."""
    rows = {name: [] for name in ["base", *systems]}
    for i, text in enumerate(TEXTS):
        a, s0 = synth.base_tts(text, "kokoro", base_voice)
        base = audio.resample(a, s0, SR)
        sf.write(os.path.join(OUT, f"{i}_base_{base_voice}.wav"), base, SR)
        outs = {"base": (base, 0.0)}
        for name, fn in systems.items():
            t = time.time()
            y = fn(base)
            outs[name] = (y, time.time() - t)
            sf.write(os.path.join(OUT, f"{i}_{name}.wav"), y / max(np.abs(y).max(), 1e-6) * 0.9, SR)
        for name, (y, secs) in outs.items():
            sims = {k: cos(f(y), ref) for k, (f, ref) in judges.items()}
            kept = scoring.compare(audio.prepare(base, SR), audio.prepare(y, SR)).cost if name != "base" else 0.0
            rows[name].append({**sims, "kept": kept, "rtf": secs / (len(base) / SR)})
    return rows


def print_table(rows: dict) -> None:
    print(f"{'system':16s} {'ov':>6s} {'cam':>6s} {'rsz':>6s} {'kept':>6s} {'time/audio':>10s}")
    for name, rs in rows.items():
        m = {k: np.mean([r[k] for r in rs]) for k in rs[0]}
        print(f"{name:16s} {m['ov']:6.3f} {m['cam']:6.3f} {m['rsz']:6.3f} {m['kept']:6.3f} {m['rtf']:9.2f}x")


def main() -> None:
    enrol, sr = sf.read(os.path.join(ROOT, "data", "voice", "enrolment.wav"), dtype="float32")
    enrol = audio.resample(enrol, sr, SR)
    half = len(enrol) // 2
    seen, held = enrol[:half], enrol[half:]

    ov = profile.cloner()
    svc = SeedVC(diffusion_steps=25)
    judges = build_judges(ov, svc, held)
    print("ceiling (seen half vs held half): "
          + "  ".join(f"{k}={cos(f(seen), ref):.3f}" for k, (f, ref) in judges.items()))

    tgt_se = ov.embedding(seen)
    base_voice = profile.closest_base_voice(tgt_se)
    print(f"base voice: {base_voice}\n")
    systems = build_systems(ov, svc, seen, tgt_se=tgt_se, src_se=profile.source_embedding("kokoro", base_voice))
    print_table(measure(systems, judges, base_voice))
    sf.write(os.path.join(OUT, "your_voice_held_out_half.wav"), held, SR)
    print(f"\naudio in {OUT}")


if __name__ == "__main__":
    main()
