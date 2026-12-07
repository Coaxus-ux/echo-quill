"""The learner's voice profile: their enrolment recording and its timbre embedding.

The converters copy timbre, not accent (tested: enrolling in accented English or
in Spanish gives near-identical profiles, cosine 0.94-0.98), so the learner can
enrol reading a passage in their own language.
"""

from __future__ import annotations

import hashlib
import json
import os
from functools import lru_cache

import numpy as np
import soundfile as sf

from .audio import decode, resample
from .synth import KOKORO_VOICES, base_tts

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VOICE_DIR = os.path.join(ROOT, "data", "voice")
os.makedirs(VOICE_DIR, exist_ok=True)
PROFILE = os.path.join(VOICE_DIR, "profile.pt")
META = os.path.join(VOICE_DIR, "profile.json")
ENROLMENT = os.path.join(VOICE_DIR, "enrolment.wav")
MIN_SECONDS = 8
MIN_PEAK = 0.02

# The "Rainbow Passage" (public domain); the base voices read it for their own embeddings.
ENROL_TEXT = (
    "When the sunlight strikes raindrops in the air, they act as a prism and form a rainbow. "
    "The rainbow is a division of white light into many beautiful colors. "
    "These take the shape of a long round arch, with its path high above, "
    "and its two ends apparently beyond the horizon. "
    "There is, according to legend, a boiling pot of gold at one end. "
    "People look, but no one ever finds it."
)
# The same short story in each language.
ENROL_TEXTS = {
    "es": (
        "Cuando llega el otoño, las hojas de los árboles cambian de color y el viento las arrastra por la calle. "
        "Mi abuela decía que cada hoja guarda un recuerdo del verano. "
        "Por las tardes preparábamos chocolate caliente, mirábamos la lluvia desde la ventana y escuchábamos la radio. "
        "A veces el perro ladraba sin razón, y todos nos reíamos. "
        "Ahora, cuando huelo la tierra mojada, vuelvo a esa cocina pequeña y tranquila."
    ),
    "pt": (
        "Quando chega o outono, as folhas das árvores mudam de cor e o vento as espalha pela rua. "
        "Minha avó dizia que cada folha guarda uma lembrança do verão. "
        "À tarde, fazíamos chocolate quente, olhávamos a chuva pela janela e ouvíamos o rádio. "
        "Às vezes o cachorro latia sem motivo, e todos nós ríamos. "
        "Agora, quando sinto o cheiro de terra molhada, volto àquela cozinha pequena e tranquila."
    ),
    "fr": (
        "Quand l’automne arrive, les feuilles des arbres changent de couleur et le vent les emporte dans la rue. "
        "Ma grand-mère disait que chaque feuille garde un souvenir de l’été. "
        "L’après-midi, nous préparions du chocolat chaud, nous regardions la pluie par la fenêtre et nous écoutions la radio. "
        "Parfois, le chien aboyait sans raison, et tout le monde riait. "
        "Aujourd’hui, quand je sens l’odeur de la terre mouillée, je retourne dans cette petite cuisine tranquille."
    ),
    "de": (
        "Wenn der Herbst kommt, färben sich die Blätter der Bäume, und der Wind trägt sie durch die Straße. "
        "Meine Großmutter sagte, jedes Blatt bewahre eine Erinnerung an den Sommer. "
        "Nachmittags kochten wir heiße Schokolade, sahen dem Regen am Fenster zu und hörten Radio. "
        "Manchmal bellte der Hund ohne Grund, und alle lachten. "
        "Wenn ich heute nasse Erde rieche, bin ich wieder in dieser kleinen, ruhigen Küche."
    ),
    "it": (
        "Quando arriva l’autunno, le foglie degli alberi cambiano colore e il vento le trascina per la strada. "
        "Mia nonna diceva che ogni foglia custodisce un ricordo dell’estate. "
        "Il pomeriggio preparavamo la cioccolata calda, guardavamo la pioggia dalla finestra e ascoltavamo la radio. "
        "A volte il cane abbaiava senza motivo, e tutti ridevamo. "
        "Adesso, quando sento l’odore della terra bagnata, torno in quella cucina piccola e tranquilla."
    ),
    "en": ENROL_TEXT,
}


class EnrolError(ValueError):
    """A recording that can't be enrolled; `code` lets the UI translate it."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def converter_installed() -> bool:
    return os.path.exists(os.path.join(ROOT, "models", "openvoice", "converter", "checkpoint.pth"))


@lru_cache(maxsize=1)
def cloner():
    """The OpenVoice converter, which also gives the timbre embeddings."""
    from .clone import VoiceCloner

    return VoiceCloner()


def _read_meta() -> dict | None:
    if not os.path.exists(META) or not os.path.exists(PROFILE):
        return None
    with open(META) as f:
        return json.load(f)


def profile_id() -> str | None:
    meta = _read_meta()
    return None if meta is None else meta["id"]


def profile_meta() -> dict | None:
    meta = _read_meta()
    if meta is not None and "base_voice" not in meta:  # profiles enrolled before base-voice matching
        meta["base_voice"] = closest_base_voice(target_embedding(meta["id"]))
        with open(META, "w") as f:
            json.dump(meta, f)
    return meta


def _enrolment_audio(wav_bytes: bytes) -> np.ndarray:
    """The recording at the converter's rate, peak-normalised, or an EnrolError."""
    from .clone import SR

    try:
        x, sr = decode(wav_bytes)
    except ValueError as e:
        raise EnrolError("recording_unreadable", "Couldn't read the recorded audio") from e
    x = resample(x, sr, SR)
    if len(x) < SR * MIN_SECONDS:
        raise EnrolError("recording_too_short", "The recording is too short: read the whole passage (about 20-30 s).")
    peak = float(np.abs(x).max())
    if peak < MIN_PEAK:
        raise EnrolError("recording_silent", "Nothing can be heard: check the microphone.")
    return x / peak * 0.9


def enrol(wav_bytes: bytes) -> dict:
    import torch

    from .clone import SR

    x = _enrolment_audio(wav_bytes)
    se = cloner().embedding(x)
    torch.save(se.cpu(), PROFILE)
    sf.write(ENROLMENT, x, SR)
    pid = hashlib.sha1(se.numpy().tobytes()).hexdigest()[:12]
    meta = {"id": pid, "seconds": round(len(x) / SR, 1), "base_voice": closest_base_voice(se)}
    with open(META, "w") as f:
        json.dump(meta, f)
    target_embedding.cache_clear()
    return meta


def enrolment_audio(target_sr: int) -> np.ndarray:
    """The saved enrolment recording at `target_sr`."""
    with open(ENROLMENT, "rb") as f:
        x, sr = decode(f.read())
    return resample(x, sr, target_sr)


def delete_profile() -> None:
    for p in (PROFILE, META, ENROLMENT):
        if os.path.exists(p):
            os.remove(p)
    target_embedding.cache_clear()


def closest_base_voice(se) -> str:
    """The Kokoro voice whose timbre is nearest the learner's.

    Converting from a similar voice keeps less of the base speaker: on a
    ~100 Hz male voice, af_heart -> 0.85 similarity, am_michael -> 0.88.
    """
    import torch

    def cos(a, b):
        return torch.nn.functional.cosine_similarity(a.flatten(), b.flatten(), dim=0).item()

    return max(KOKORO_VOICES, key=lambda v: cos(source_embedding("kokoro", v), se))


@lru_cache(maxsize=16)
def source_embedding(engine: str, voice: str):
    """Timbre of a base voice, from it reading the enrolment passage (cached on disk)."""
    import torch

    from .clone import SR

    p = os.path.join(VOICE_DIR, f"src_{engine}_{voice}.pt")
    if os.path.exists(p):
        return torch.load(p)
    a, sr = base_tts(ENROL_TEXT, engine, voice)
    se = cloner().embedding(resample(a, sr, SR))
    torch.save(se, p)
    return se


@lru_cache(maxsize=1)
def target_embedding(pid: str):
    """The learner's timbre; `pid` keys the cache so a new profile is reloaded."""
    import torch

    return torch.load(PROFILE)

