"""OpenVoice vs Seed-VC on the enrolled voice (data/voice/enrolment.wav).

Writes samples/voice-compare/*.wav and prints:
  sim_ov / sim_cam  similarity to the learner (OpenVoice encoder / CAM++),
                    against the last 12 s of the enrolment, which no clone sees
  keep              DTW cost to the base American reading (lower = pronunciation kept)
  rtf               seconds of compute per second of audio
Run: .venv/bin/python scripts/compare_clone.py
"""
import os, sys, time, json, warnings
warnings.filterwarnings("ignore")
import numpy as np, soundfile as sf, torch, torchaudio
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from server import audio, profile, scoring, synth
from server.clone import SR
from server.seedvc import SeedVC

OUT = os.path.join(ROOT, "samples", "voice-compare")
TEXTS = ["She walked through the old market, looking for something she could not name. The air smelled of bread and rain.",
         "Three thousand birds flew over the river before the sun went down.",
         "I thought he would call me back, but he never did."]
enrol, esr = sf.read(os.path.join(ROOT, "data/voice/enrolment.wav"), dtype="float32")
enrol = audio.resample(enrol, esr, SR)
held = enrol[-SR * 12:]          # judge only: never given to a cloner
prompt = enrol[: -SR * 12]       # what the cloners may use
meta = json.load(open(os.path.join(ROOT, "data/voice/profile.json")))
base_voice = meta["base_voice"]

ov = profile.cloner()
t0 = time.time(); svc = SeedVC(); print(f"Seed-VC load {time.time()-t0:.1f}s on {svc.device}")
camp = svc.campplus

def emb_ov(x): return ov.embedding(x).flatten()
@torch.no_grad()
def emb_cam(x):
    w = torchaudio.functional.resample(torch.tensor(x)[None], SR, 16000).to(svc.device)
    f = torchaudio.compliance.kaldi.fbank(w, num_mel_bins=80, dither=0, sample_frequency=16000)
    return camp((f - f.mean(0, keepdim=True))[None]).flatten().cpu()
try:
    from resemblyzer import VoiceEncoder, preprocess_wav
    _re = VoiceEncoder("cpu", verbose=False)
    def emb_re(x): return torch.tensor(_re.embed_utterance(preprocess_wav(audio.to_16k(x, SR), source_sr=16000)))
except ImportError:
    emb_re = None
cos = lambda a, b: torch.nn.functional.cosine_similarity(a, b, dim=0).item()
H_ov, H_cam = emb_ov(held), emb_cam(held)
H_re = emb_re(held) if emb_re else None
print(f"ceiling (enrolment start vs held-out end): sim_ov={cos(emb_ov(prompt), H_ov):.3f} sim_cam={cos(emb_cam(prompt), H_cam):.3f}")

tgt_se = ov.embedding(prompt)
src_se = profile.source_embedding("kokoro", base_voice)
def openvoice(a):
    o = ov.convert(a, src_se, tgt_se); return ov.convert(o, ov.embedding(o), tgt_se)

rows = {}
for steps, psec in ((25, 15), (8, 15)):
    svc.steps, svc.ref_seconds = steps, psec
    svc._ref_key = None
    svc.set_reference(prompt, f"p{psec}")
    rows[f"seedvc s{steps} p{psec}"] = (lambda a, s=svc: s.convert(a))
rows_fn = {"base (Kokoro " + base_voice + ")": lambda a: a, "openvoice x2": openvoice}
results = {k: [] for k in list(rows_fn) + list(rows)}
for i, text in enumerate(TEXTS):
    a, sr = synth.base_tts(text, "kokoro", base_voice); base = audio.resample(a, sr, SR)
    for name, fn in list(rows_fn.items()) + list(rows.items()):
        if name.startswith("seedvc"):
            steps, psec = int(name.split()[1][1:]), int(name.split()[2][1:])
            # 8 steps in fp16 is what the app uses; 25 in fp32 is the quality ceiling.
            svc.steps, svc.ref_seconds, svc.fp16 = steps, psec, steps == 8
            svc._ref_key = None; svc.set_reference(prompt, f"p{psec}")
        t = time.time(); y = fn(base); dt = time.time() - t
        y = y / max(np.abs(y).max(), 1e-6) * 0.9
        keep = scoring.compare(audio.prepare(base, SR), audio.prepare(y, SR), mode="plain").cost
        results[name].append((cos(emb_ov(y), H_ov), cos(emb_cam(y), H_cam), keep, dt / (len(y) / SR), cos(emb_re(y), H_re) if emb_re else float("nan")))
        sf.write(os.path.join(OUT, f"{i}_{name.replace(' ', '_').replace('(', '').replace(')', '')}.wav"), y, SR)
print(f"\n{'':28s} sim_ov  sim_cam  sim_resem  keep   rtf")
for name, r in results.items():
    r = np.array(r); print(f"{name:28s} {r[:,0].mean():.3f}   {r[:,1].mean():.3f}    {r[:,4].mean():.3f}    {r[:,2].mean():.3f}  {r[:,3].mean():.2f}")
