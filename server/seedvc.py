"""Voice conversion with Seed-VC v1 (whisper-small + BigVGAN, 22.05 kHz).

Same steps as vendor/seed-vc/inference.py (timbre conversion, no F0 model),
but audio stays in memory and the learner's reference is processed once.
Seed-VC is GPL-3.0 and its repository is archived (read-only since 2025-11).

It keeps the American-accent speech of the base TTS and rebuilds it in the
learner's timbre, prompted by their own enrolment recording.
"""

from __future__ import annotations

import os
import sys
import threading
from types import SimpleNamespace

import numpy as np
import torch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SEEDVC_DIR = os.path.join(ROOT, "vendor", "seed-vc")
# Whisper and BigVGAN come through the Hugging Face cache: keep it in the project.
os.environ.setdefault("HF_HOME", os.path.join(ROOT, "models", "hf"))
SR = 22050
HOP = 256
OVERLAP_FRAMES = 16


def available() -> bool:
    ckpt = os.path.join(ROOT, "models", "seed-vc")
    return os.path.isdir(SEEDVC_DIR) and os.path.isdir(ckpt) and any(
        "whisper_small_wavenet" in n for _, _, files in os.walk(ckpt) for n in files)


class SeedVC:
    def __init__(self, diffusion_steps: int = 8, cfg_rate: float = 0.7, ref_seconds: float = 15,
                 fp16: bool = False):
        if SEEDVC_DIR not in sys.path:
            sys.path.insert(0, SEEDVC_DIR)
        # Seed-VC resolves checkpoints against ./checkpoints (a link to models/seed-vc).
        cwd = os.getcwd()
        os.chdir(SEEDVC_DIR)
        try:
            import inference as sv  # vendor/seed-vc/inference.py

            args = SimpleNamespace(fp16=False, f0_condition=False, checkpoint=None, config=None)
            (self.model, self.semantic_fn, _, self.vocoder, self.campplus,
             self.to_mel, _) = sv.load_models(args)
        finally:
            os.chdir(cwd)
        self.sv = sv
        self.device = sv.device
        self.steps, self.cfg, self.ref_seconds, self.fp16 = diffusion_steps, cfg_rate, ref_seconds, fp16
        self._ref_key = None
        self._lock = threading.Lock()

    @torch.no_grad()
    def set_reference(self, ref: np.ndarray, key: str) -> None:
        """Prepare the learner's recording (22.05 kHz mono) once per voice profile."""
        if key == self._ref_key:
            return
        import torchaudio

        ref = torch.tensor(ref[: int(SR * self.ref_seconds)]).unsqueeze(0).float().to(self.device)
        ref16 = torchaudio.functional.resample(ref, SR, 16000)
        s_ori = self.semantic_fn(ref16)
        self.mel2 = self.to_mel(ref.float())
        feat = torchaudio.compliance.kaldi.fbank(ref16, num_mel_bins=80, dither=0, sample_frequency=16000)
        self.style2 = self.campplus((feat - feat.mean(dim=0, keepdim=True)).unsqueeze(0))
        lens = torch.LongTensor([self.mel2.size(2)]).to(self.device)
        self.prompt = self.model.length_regulator(s_ori, ylens=lens, n_quantizers=3, f0=None)[0]
        self._ref_key = key

    @torch.no_grad()
    def convert(self, source: np.ndarray) -> np.ndarray:
        """Convert 22.05 kHz mono speech to the prepared voice."""
        import torchaudio

        with self._lock:
            src = torch.tensor(source).unsqueeze(0).float().to(self.device)
            s_alt = self.semantic_fn(torchaudio.functional.resample(src, SR, 16000))
            mel = self.to_mel(src.float())
            lens = torch.LongTensor([mel.size(2)]).to(self.device)
            cond = self.model.length_regulator(s_alt, ylens=lens, n_quantizers=3, f0=None)[0]

            overlap_wave = OVERLAP_FRAMES * HOP
            window = SR // HOP * 30 - self.mel2.size(2)  # model context minus the voice prompt
            assert window > OVERLAP_FRAMES, "voice prompt leaves no room for the sentence"
            dtype = torch.float16 if self.fp16 else torch.float32
            done, chunks, prev = 0, [], None
            max_chunks = cond.size(1) // (window - OVERLAP_FRAMES) + 2
            for _ in range(max_chunks):
                if done >= cond.size(1):
                    break
                part = cond[:, done : done + window]
                last = done + window >= cond.size(1)
                cat = torch.cat([self.prompt, part], dim=1)
                with torch.autocast(device_type=self.device.type, dtype=dtype):
                    target = self.model.cfm.inference(
                        cat, torch.LongTensor([cat.size(1)]).to(self.device), self.mel2, self.style2,
                        None, self.steps, inference_cfg_rate=self.cfg)[:, :, self.mel2.size(-1):]
                wave = self.vocoder(target.float()).squeeze()[None]
                if prev is None and last:
                    chunks.append(wave[0].cpu().numpy())
                    break
                body = (wave[0] if last else wave[0, :-overlap_wave]).cpu().numpy()
                if prev is not None:
                    body = self.sv.crossfade(prev, body, overlap_wave)
                chunks.append(body)
                if last:
                    break
                prev = wave[0, -overlap_wave:].cpu().numpy()
                done += target.size(2) - OVERLAP_FRAMES
            assert chunks and last, "conversion did not reach the end of the sentence"
            return np.concatenate(chunks).astype(np.float32)
