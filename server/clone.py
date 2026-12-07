"""Voice cloning with the OpenVoice V2 tone-colour converter.

The American-accent speech comes from the base TTS (Kokoro); the converter
only swaps the timbre for the learner's, so the reference sounds like "you,
reading with an American accent". Only the converter is used: no MeloTTS,
no watermark model.
"""

from __future__ import annotations

import os
import sys
import threading

import numpy as np
import torch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "vendor", "OpenVoice"))

from openvoice import utils  # noqa: E402
from openvoice.mel_processing import spectrogram_torch  # noqa: E402
from openvoice.models import SynthesizerTrn  # noqa: E402

CKPT_DIR = os.path.join(ROOT, "models", "openvoice", "converter")
SR = 22050


class VoiceCloner:
    def __init__(self, device: str | None = None):
        # MPS lacks some ops this model uses; CPU is fast enough on Apple Silicon.
        self.device = device or "cpu"
        hps = utils.get_hparams_from_file(os.path.join(CKPT_DIR, "config.json"))
        model = SynthesizerTrn(
            len(getattr(hps, "symbols", [])),
            hps.data.filter_length // 2 + 1,
            n_speakers=hps.data.n_speakers,
            **hps.model,
        ).to(self.device)
        state = torch.load(os.path.join(CKPT_DIR, "checkpoint.pth"), map_location=self.device)
        model.load_state_dict(state["model"], strict=False)
        model.eval()
        self.model, self.hps = model, hps
        self._lock = threading.Lock()

    def _spec(self, audio: np.ndarray) -> torch.Tensor:
        h = self.hps.data
        y = torch.from_numpy(audio.astype(np.float32)).to(self.device).unsqueeze(0)
        return spectrogram_torch(y, h.filter_length, h.sampling_rate, h.hop_length, h.win_length, center=False)

    def embedding(self, audio: np.ndarray) -> torch.Tensor:
        """Speaker embedding of 22.05 kHz mono audio, averaged over ~10 s chunks."""
        chunk = SR * 10
        pieces = [audio[i : i + chunk] for i in range(0, len(audio), chunk)]
        pieces = [p for p in pieces if len(p) > SR * 2] or [audio]
        with self._lock, torch.no_grad():
            gs = [self.model.ref_enc(self._spec(p).transpose(1, 2)).unsqueeze(-1) for p in pieces]
        return torch.stack(gs).mean(0)

    def convert(self, audio: np.ndarray, src_se: torch.Tensor, tgt_se: torch.Tensor, tau: float = 0.3) -> np.ndarray:
        with self._lock, torch.no_grad():
            spec = self._spec(audio)
            lengths = torch.LongTensor([spec.size(-1)]).to(self.device)
            out = self.model.voice_conversion(spec, lengths, sid_src=src_se, sid_tgt=tgt_se, tau=tau)
        return out[0][0, 0].cpu().float().numpy()
