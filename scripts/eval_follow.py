"""Check /api/locate on real takes: takes of one paragraph (data/recordings) are
joined with pauses, and the position is asked mid-sentence, at the end and
1.5 s into the next one. Usage: .venv/bin/python scripts/eval_follow.py [pause_s]"""

import json, os, re, sys, time
import numpy as np
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
from server import audio, profile, scoring, tts
book = json.load(open("data/books/7cb269c46416.json"))
# Whole-sentence takes only, not the cuts follow mode made itself.
follow_cuts = {json.loads(l)["recording"] for f in os.listdir("data/sessions")
               for l in open(os.path.join("data/sessions", f)) if '"mode": "follow"' in l}
latest = {}
for f in os.listdir("data/recordings"):
    if f in follow_cuts: continue
    m = re.match(r"(\w+)_(\d+)_(\d+)_(\d+)_(\d+)\.wav$", f)
    if m and m[1] == "7cb269c46416" and m[2] == "1" and m[3] == "3":
        k = int(m[4])
        if k not in latest or latest[k][0] < int(m[5]): latest[k] = (int(m[5]), f)
sents = book["chapters"][1]["paragraphs"][3]["sentences"]
clone = profile.profile_id() is not None
eng = ("kokoro", (profile.profile_meta() or {}).get("base_voice") or "af_heart")
refs = [audio.load_audio(tts.reference(t, eng[0], eng[1], clone)[0]) for t in sents]
SR = scoring.SR
takes = [audio.load_audio(open("data/recordings/" + latest[k][1], "rb").read()) for k in sorted(latest)]
GAP = float(sys.argv[1]) if len(sys.argv) > 1 else 0.9
RNG = np.random.default_rng(0)  # fixed noise in the gaps, so runs are comparable
parts = []
for x in takes:
    a, b = audio.voiced_bounds(x)
    parts.append(np.concatenate([np.zeros(int(GAP / 2 * SR), np.float32) + 1e-3 * RNG.standard_normal(int(GAP / 2 * SR)).astype(np.float32), x[a:b], np.zeros(int(GAP / 2 * SR), np.float32)]))
bounds = np.cumsum([len(p) for p in parts])
starts = np.concatenate([[0], bounds[:-1]])
audio = np.concatenate(parts)
print("clone", clone, "gap", GAP)
for i in range(len(sents) - 1):
    s0 = starts[i]
    # mid-sentence pause (60% through), at the true end, and 1.5 s into the next one
    for label, upto in (("mid", s0 + int((bounds[i] - s0) * 0.6)), ("end", bounds[i]), ("+1.5s", bounds[i] + int(1.5 * SR))):
        t = time.time()
        r = scoring.locate(refs[i], refs[i + 1], audio[s0:upto])
        dt = time.time() - t
        true_end = (bounds[i] - s0) / SR - GAP / 2
        err = "" if r["end"] is None else f"end err {r['end'] - true_end:+.2f}s"
        print(f"s{i} {label:6} frac {r['fraction']:.2f} {err} ({dt*1000:.0f} ms)")
