# Getting started

How to get Pron Helper running from a clean clone of the repository, clone your voice and
read your first book.

Once the server runs, the app opens an animated **Getting started** walkthrough on first
launch (and later from **Getting started** in the library header). It checks which of the
pieces below are installed and shows the commands for anything missing. This file is the
same guide for the terminal part, before the app can start.

The repository only holds code. The models (~2.2 GB), third-party code (`vendor/`) and your
data (`data/`: books, recordings, your voice) are not in git; this guide explains how to get
each piece.

| Piece | Needed? | What for |
|---|---|---|
| Kokoro | **Yes** | The American-accent reference voice. |
| OpenVoice | To use your voice | Analyses your recording (always) and clones quickly. |
| Seed-VC | Optional, recommended | Cloning that sounds more like you (slower). Without it, OpenVoice is used. |
| OpenAI | Optional | Extra OpenAI voices. Needs an API key. |

## 0. Requirements

Tested with: macOS on Apple Silicon, Python 3.14 (Homebrew), Node 24, `git` and `curl`.
You need about 3 GB free for the models (plus the Python environment with PyTorch), Chrome
or Safari, and a microphone. Headphones are recommended (some modes require them).

## 1. Code and Python environment

```bash
git clone https://github.com/Coaxus-ux/echo-quill.git
```

```bash
cd echo-quill
```

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
```

This downloads PyTorch and takes a few minutes. The web app (`frontend/`) needs no manual
install: `./run.sh` builds it the first time it starts.

## 2. Kokoro (reference voice)

```bash
mkdir -p models/kokoro && curl -L -o models/kokoro/kokoro-v1.0.onnx https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx && curl -L -o models/kokoro/voices-v1.0.bin https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin
```

About 350 MB. With this the app already works with standard voices; steps 3 and 4 make the
reference sound like you.

## 3. OpenVoice (needed to clone your voice)

Even if you then use Seed-VC, OpenVoice is what analyses your recording, so without it your
voice can't be saved.

Code, pinned to the tested version:

```bash
git clone https://github.com/myshell-ai/OpenVoice.git vendor/OpenVoice && git -C vendor/OpenVoice checkout 74a1d147b17a8c3092dd5430504bd83ef6c7eb23
```

Converter model (131 MB):

```bash
mkdir -p models/openvoice/converter && curl -L -o models/openvoice/converter/checkpoint.pth https://huggingface.co/myshell-ai/OpenVoiceV2/resolve/main/converter/checkpoint.pth && curl -L -o models/openvoice/converter/config.json https://huggingface.co/myshell-ai/OpenVoiceV2/resolve/main/converter/config.json
```

> OpenVoice's own docs link a `.zip` on S3 that no longer exists; the Hugging Face copy is
> the same file (same SHA-256).

## 4. Seed-VC (optional: a voice closer to yours)

Seed-VC is GPL-3.0 and its repository is archived. It's used with a small patch for the
current `huggingface_hub`, kept in [`patches/`](../patches/seed-vc-bigvgan.patch).

Code, pinned version and patch:

```bash
git clone https://github.com/Plachtaa/seed-vc.git vendor/seed-vc && git -C vendor/seed-vc checkout 51383efd921027683c89e5348211d93ff12ac2a8 && git -C vendor/seed-vc apply "$PWD/patches/seed-vc-bigvgan.patch"
```

Seed-VC looks for its models in `vendor/seed-vc/checkpoints`; link that to `models/seed-vc`
(the folder first, then the link):

```bash
mkdir -p models/seed-vc && ln -s ../../models/seed-vc vendor/seed-vc/checkpoints
```

The app doesn't download Seed-VC by itself: if the models are missing it silently uses
OpenVoice. This command downloads them (~1.8 GB: Seed-VC, Whisper-small, BigVGAN and
CAM++) and loads them once to check everything works:

```bash
.venv/bin/python -c "from server import tts; tts.seedvc_model(); print('Cloners:', list(tts.cloners()))"
```

It should end with `Cloners: ['seedvc', 'openvoice']`. If it prints only `['openvoice']`,
the download didn't land in `models/seed-vc`: check the link from the previous step.

## 5. Check the installation

```bash
.venv/bin/python -c "from server import tts; print(tts.setup_status())"
```

`{'kokoro': True, 'openvoice': True, 'seedvc': True, 'openai': False}` means steps 2 to 4
worked (`openai` is the optional step 6). The walkthrough in the app shows the same check.

## 6. (Optional) OpenAI voices

```bash
cp .env.example .env
```

Put your key in `OPENAI_API_KEY` inside `.env`. That file is in `.gitignore`. OpenAI retires
`gpt-4o-mini-tts` on 6 January 2027; Kokoro keeps working without a key.

## 7. Start

```bash
./run.sh
```

Open <http://localhost:8765> in Chrome or Safari. When the browser asks for the microphone,
allow it: on `localhost` it works without HTTPS.

The interface comes in English, Spanish, Portuguese, French, German and Italian. It follows
your browser's language, and you can change it from the language menu in the header, in the
walkthrough or in **Settings**.

## 8. Clone your voice

You do this once. From then on the reference sentence sounds in *your* timbre with an
American accent, and the score measures your pronunciation instead of the difference between
your voice and a narrator's. The walkthrough's third step takes you here.

1. In the **Library**, press **My voice**.
2. Pick the passage's language. Any works: only your timbre is copied, not your accent, so
   reading in your own language doesn't put your English mistakes into the reference.
3. Press **Record** and read the whole passage aloud, calmly and in your normal voice (about
   25 seconds). The bar shows the microphone level.
4. Press **I'm done** when you finish; it also stops by itself after 4 s of silence.
5. Wait for **"Done: voice saved"**. The first time takes ~30 s: it analyses your voice and
   picks the Kokoro voice closest to yours as the starting point.

Afterwards **With my voice** is on. You can turn it off in **Settings** (inside the reader)
to go back to a standard voice.

**For a good sample:** a quiet room, the microphone about a hand's width away, no music or
fan nearby, and read straight through without whispering or exaggerating.

**Redo or delete it:** go back to **My voice** and record again (it replaces the previous
one), or press **Delete my voice**. Your sample and profile stay on your computer only, in
`data/voice/` (`enrolment.wav`, `profile.pt`, `profile.json`), and are not pushed to git.

## 9. Your first book

1. In the **Library**, upload a DRM-free `.epub` (the repository doesn't include one). Only
   the text is extracted, split into sentences.
2. Open it and pick a **mode** at the bottom right. To start, the default mode (*Listen,
   read and repeat*) is the most guided: the sentence plays, you read it, and you get a score.
3. The first sentence in your voice takes a few seconds longer: Seed-VC loads (~20 s) and
   generates audio at ~0.65× real time. Each sentence is cached, so the second time is
   instant. OpenVoice is much faster, but sounds less like you.
4. When you finish, **End session** shows the average, your sentences from worst to best and
   your recordings.

The [README](../README.md#how-to-use-it) explains each mode and the keyboard shortcuts.

## Common problems

| Symptom | Cause and fix |
|---|---|
| "The OpenVoice model is missing from models/openvoice" | Step 3 is missing, or `checkpoint.pth` isn't in `models/openvoice/converter/`. |
| The **Record** button is disabled | Same thing: without OpenVoice your voice can't be saved. |
| "Nothing can be heard: check the microphone" | The browser has no permission, or is using another microphone. Check the padlock in the address bar and macOS's sound input. |
| "The recording is too short" | It needs at least 8 s; read the whole passage. |
| Your voice doesn't sound much like you | OpenVoice is probably being used: repeat step 4 and check with step 5 that `seedvc` is `True`. |
| `ModuleNotFoundError: openvoice` or `inference` | `vendor/OpenVoice` or `vendor/seed-vc` is missing (steps 3 and 4). |
| A `proxies` or `resume_download` error when loading Seed-VC | The patch wasn't applied: `git -C vendor/seed-vc apply "$PWD/patches/seed-vc-bigvgan.patch"`. |
| "npm is needed to build frontend/." | Install Node.js. |
| The web app doesn't change after editing `frontend/` | `cd frontend && npm run build`. |

## Backing up and moving the project

The only things that are yours and can't be recovered are in `data/`: books, recordings,
session history and your voice profile. Copy that folder to keep them. `models/` and
`vendor/` can be downloaded again with this guide. If you move the project, recreate `.venv`
(step 1).
