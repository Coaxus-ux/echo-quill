# Pron Helper

[![License: MIT](https://img.shields.io/github/license/Coaxus-ux/echo-quill)](LICENSE)
[![Svelte 5](https://img.shields.io/badge/Svelte-5-FF3E00?logo=svelte&logoColor=white)](https://svelte.dev)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![Python 3.14](https://img.shields.io/badge/Python-3.14-3776AB?logo=python&logoColor=white)](https://www.python.org)
[![Kokoro TTS](https://img.shields.io/badge/TTS-Kokoro--82M-6A5ACD)](https://github.com/thewh1teagle/kokoro-onnx)
[![macOS · Apple Silicon](https://img.shields.io/badge/macOS-Apple%20Silicon-000000?logo=apple&logoColor=white)](docs/GETTING-STARTED.md#0-requirements)
[![UI languages: 6](https://img.shields.io/badge/UI-en%20·%20es%20·%20pt%20·%20fr%20·%20de%20·%20it-2EA44F)](frontend/src/locales)
[![Runs locally](https://img.shields.io/badge/data-stays%20on%20your%20machine-555555)](#data)

Upload an EPUB, hear it in an American voice while you read, and record your reading to see
how far it sounded from the reference.

The interface is available in English, Spanish, Portuguese, French, German and Italian.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/reader-dark.png">
  <img src="docs/screenshots/reader-light.png" alt="The reader: the current sentence highlighted in the book, with the mode and player controls below">
</picture>

## Start

**First time?** Follow [Getting started](docs/GETTING-STARTED.md): install, download the
models, clone your voice and open your first book. The repository doesn't include the models
or `vendor/`. Once the server runs, the app opens the same walkthrough, animated, on first
launch.

```sh
./run.sh
```

Open <http://localhost:8765> in Chrome or Safari (the microphone works on `localhost`
without HTTPS).

## Screenshots

The images follow your GitHub theme: light or dark, like the app follows your system.

<table>
  <tr>
    <td width="50%">
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/guide-welcome-dark.png">
        <img src="docs/screenshots/guide-welcome-light.png" alt="First-run walkthrough: the welcome step">
      </picture>
      <p align="center"><b>Getting started</b>: the animated walkthrough on first launch</p>
    </td>
    <td width="50%">
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/guide-setup-dark.png">
        <img src="docs/screenshots/guide-setup-light.png" alt="Walkthrough step 2: Kokoro, OpenVoice and Seed-VC installed, OpenAI not configured">
      </picture>
      <p align="center"><b>Installation check</b>: what the server found, and how to add what's missing</p>
    </td>
  </tr>
  <tr>
    <td width="50%">
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/library-dark.png">
        <img src="docs/screenshots/library-light.png" alt="The library: two books and the EPUB upload area">
      </picture>
      <p align="center"><b>Library</b>: upload a DRM-free EPUB</p>
    </td>
    <td width="50%">
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/voice-dark.png">
        <img src="docs/screenshots/voice-light.png" alt="The My voice dialog: a passage to read aloud, its language and the Record button">
      </picture>
      <p align="center"><b>My voice</b>: read ~25 s once to hear the reference in your timbre</p>
    </td>
  </tr>
</table>

## How to use it

1. **Library**: upload a DRM-free `.epub`. Only the text is extracted, split into sentences.
2. **My voice** (recommended, once): read the passage shown aloud (~25 s) in any of the
   offered languages. From then on the reference sounds in *your* timbre with an American
   accent, and the score measures pronunciation instead of the difference between voices.
   Only the timbre is copied: tested with Spanish-accented voices, recording in English or in
   Spanish gives near-identical profiles (similarity 0.94–0.98), so your English mistakes
   don't end up in the reference.
3. Pick a **mode** (bottom right):
   - *Listen, read and repeat (Kindle)* (default): the sentence plays, then the app waits,
     with no time limit, for you to read it from your Kindle. It knows you finished when the
     alignment with the reference reaches the end of the sentence (so a pause mid-sentence
     doesn't cut it), or after 2.5 s of silence, or with `space`. It gives you a score: if it
     reaches the passing score (80 by default, in Settings) it moves to the next sentence,
     and to the next section at the end of one; if not, the sentence plays again and you read
     it once more. `→` or *Skip to the next one* skips the sentence.
   - *Follow my pace (continuous reading)*: you read without stopping and the screen follows
     you like song lyrics. A guide marks the next 1–4 words (adjustable), a little ahead of
     you; it moves at your speed (learned sentence by sentence) and stops when you stop: it
     waits for you. Each sentence's score arrives a few seconds later, without interrupting
     you. `space` = "I finished this sentence", `←` `→` to correct it if it drifts. Optional
     in Settings: *guide voice* (headphones only).
   - *Just listen*: continuous reading with the sentence highlighted; moves on to the next
     chapter by itself.
   - *Read along with the audio*: you read in sync with the audio. Use headphones.
   - *Read first → listen*: you read without hearing it first; then the reference plays.
4. The audio always plays at its natural speed: stretching it sounds bad and breaks the
   links between words. Kokoro synthesises the whole sentence, so words that run together
   (*I‿am‿a*, *call‿me‿a*) already sound joined.
5. **End session**: overall average, sounds, intonation and rhythm, and your sentences from
   worst to best, with your recording. Hover over a word to see its expected pronunciation
   (IPA).

Shortcuts: `space` play/pause or "I finished reading", `←` `→` previous/next sentence.

### How it knows where you are (Follow my pace)

No speech recognition, and nothing leaves your Mac. The microphone measures how long you've
been speaking; divided by your pace (seconds per letter, learned) it gives the guide's live
position. That alone can't tell a comma from a full stop, so at each pause (and every ~2.5 s
while you read) the sentence's audio is aligned with the reference (`POST /api/locate`, DTW
open at the end over this sentence and the next): it says how much of the sentence you've
read and, if you've already started the next one, where it ended. The cut waits ~0.8 s of
silence after the last word, because the score needs that silence to measure background
noise.

Checks: `cd frontend && npm test` (the guide never exceeds its lead, doesn't move in
silence, and every pause between sentences triggers a check, using your takes in
`data/recordings`) and `.venv/bin/python scripts/eval_follow.py` (accuracy of
`/api/locate`).

## Frontend

The web app is in `frontend/` (Svelte 5 + Vite). `./run.sh` builds it the first time; after
changing it: `cd frontend && npm run build`. For hot reload while developing:
`cd frontend && npm run dev` (opens <http://localhost:5173>; the API still runs from
`./run.sh`).

- **Translations**: `frontend/src/locales/<lang>.js`, one file per language with the same
  keys as `en.js` (the fallback). `t("key", { params })` from `src/lib/i18n.svelte.js`.
  Server errors come as `{ code, message, params }` and are translated through
  `errors.<code>`. To add a language, copy `en.js`, translate it and list it in `LOCALES`.
- **Animations**: the walkthrough (`src/components/Guide.svelte`) uses components from
  [Svelte Animations](https://sv-animations.vercel.app) (MIT), copied into
  `src/components/animations/` with `motion-sv`. Tailwind is only loaded for them (theme and
  utilities, no preflight). They respect `prefers-reduced-motion`.

## What's underneath

| Piece | What it is |
|---|---|
| Voice | [Kokoro-82M](https://github.com/thewh1teagle/kokoro-onnx), local (`af_*`/`am_*` voices, American English). Free, no key. |
| Cloning | [Seed-VC](https://github.com/Plachtaa/seed-vc) v1 by default (whisper-small + BigVGAN, 8 steps, fp16 on MPS, ~0.65× real time). Alternative: the [OpenVoice V2](https://github.com/myshell-ai/OpenVoice) converter (MIT), faster but less like you. The app starts from the Kokoro voice closest to yours. |
| OpenAI (optional) | `gpt-4o-mini-tts` if you set `OPENAI_API_KEY` in `.env` (see `.env.example`). OpenAI retires it on **6 Jan 2027**. |
| Score | Log-mel + DTW on the speech frames of both signals (sounds, 70%), pitch contour with normalised pyin (intonation, 15%), regularity of the alignment (rhythm, 15%). |

The score is an **acoustic similarity** of the whole sentence, not a phoneme-by-phoneme
analysis. The per-word marks are approximate: with one word swapped, it is among the 3
lowest in 4 of 5 test sentences.

How your recording is prepared (`server/audio.py`, `server/scoring.py`):

1. **Filter**: everything under 70 Hz goes (DC offset, rumble, mains hum).
2. **Same conditions for both**: your background noise is measured in the pauses at the
   start and end, and any detail of the reference that would sit under your noise is hidden
   in the reference too. A quiet or noisy take is compared with a reference that "sounds"
   just as noisy, instead of being marked down for the microphone.
3. **Pauses out**: frames that are pause in either signal are left out of the comparison,
   so silence full of hiss does not count against you. Rhythm is measured on the speech.
4. **Quality check**: the speech-to-noise ratio in the speech band (250-3000 Hz) and
   clipping are measured. Under 20 dB, or if your voice saturates the microphone, the take
   does not count: the app says why (too quiet, too noisy, overloaded), asks you to read it
   again, and leaves it out of the session average.

Measured on 40 of your takes made 15 dB quieter with your own room noise: the sounds score
moved 31% of the gap between reading the right sentence and a wrong one (113% before).
The `seedvc` scale keeps your takes' average where it was; `clone` and `plain` come from
`scripts/calibrate.py` (macOS voices standing in for readers). With synthetic brown noise
at 20 dB that script still shows a drop of up to 20 points, so check whether the numbers
feel fair with your voice and room.

## Cloning: OpenVoice vs Seed-VC

`scripts/compare_cloning.py` converts sentences using the first half of your recording and
measures the likeness against the second half (which no system saw). Result with your voice,
neutral judge Resemblyzer (your voice against itself: 0.957):

| System | Likeness | Time |
|---|---|---|
| Kokoro base voice | 0.544 | — |
| OpenVoice, 2 passes | 0.720 | 0.23× |
| Seed-VC, 8 steps fp16 | ~0.85 | 0.65× |

The audio is saved in `samples/clone-compare/` to listen to.

Seed-VC: code and weights are **GPL-3.0**; the repository is archived (read-only since Nov
2025). The copy in `vendor/seed-vc` gets a patch to `modules/bigvgan/bigvgan.py` for the
current `huggingface_hub`, kept in `patches/seed-vc-bigvgan.patch`.

## Data

Everything stays in `data/` (books, audio cache, recordings, history in
`data/sessions/*.jsonl`, and your voice profile in `data/voice/`). Nothing leaves your Mac
unless you pick an OpenAI voice. `data/` and `samples/` are in `.gitignore`.

Models live in `models/` (~2.2 GB: Kokoro, OpenVoice, Seed-VC and its Hugging Face cache in
`models/hf`) and code in `vendor/`. The project lives on the external drive; if you move it,
recreate `.venv` (`python3 -m venv .venv && .venv/bin/pip install -r requirements.txt`).

## License

[MIT](LICENSE), except for third-party pieces that keep their own licenses:

- `frontend/src/components/animations/`: [Svelte Animations](https://sv-animations.vercel.app), MIT (see its `LICENSE`).
- `patches/seed-vc-bigvgan.patch`: a change to [Seed-VC](https://github.com/Plachtaa/seed-vc), GPL-3.0 like the code it patches.
- The models and `vendor/` code are not in this repository; each is downloaded separately under its own license (see [Getting started](docs/GETTING-STARTED.md)).
