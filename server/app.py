"""HTTP API and static frontend. Run: ./run.sh  (http://localhost:8765)"""

from __future__ import annotations

import os
import threading

from dotenv import load_dotenv

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
load_dotenv(os.path.join(ROOT, ".env"))  # before the imports below read OPENAI_* settings

from fastapi import FastAPI, HTTPException, Request, UploadFile  # noqa: E402
from fastapi.responses import FileResponse, JSONResponse, Response  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402
from starlette.concurrency import run_in_threadpool  # noqa: E402

from . import audio, books, profile, scoring, sessions, synth, tts  # noqa: E402

MAX_EPUB = 100 * 1024 * 1024
MAX_WAV = 30 * 1024 * 1024
MIN_TAKE_SECONDS = 0.3
MIN_TAKE_PEAK = 0.01

app = FastAPI(title="Pron Helper")


def fail(status: int, code: str, message: str, **params) -> HTTPException:
    """An error the UI shows translated by `code`; `message` is the English fallback."""
    return HTTPException(status, {"code": code, "message": message, "params": params})


@app.exception_handler(books.BookError)
async def book_error(_: Request, e: books.BookError) -> JSONResponse:
    return JSONResponse({"detail": {"code": e.code, "message": str(e), "params": e.params}}, e.status)


@app.on_event("startup")
def warm_up() -> None:
    """Load Seed-VC in the background when a voice profile exists (~20 s)."""
    if profile.profile_id() and "seedvc" in tts.cloners():
        threading.Thread(target=tts.seedvc_model, daemon=True).start()


@app.middleware("http")
async def no_stale_frontend(request: Request, call_next):
    resp = await call_next(request)
    path = request.url.path
    if path.startswith("/assets/"):  # Vite file names carry a content hash
        resp.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    elif not path.startswith("/api/"):
        resp.headers["Cache-Control"] = "no-cache"
    return resp


async def _wav_body(request: Request) -> bytes:
    body = await request.body()
    if not body or len(body) > MAX_WAV:
        raise fail(400, "recording_empty", "The recording is empty or too long")
    return body


def _load_take(body: bytes):
    try:
        return audio.load_audio(body)
    except ValueError:
        raise fail(400, "recording_unreadable", "Couldn't read the recorded audio")


@app.get("/api/status")
def status():
    return {
        "engines": synth.engines(),
        "clone_available": profile.converter_installed(),
        "voice_profile": profile.profile_id(),
        "voice_base": (profile.profile_meta() or {}).get("base_voice"),
        "enrol_texts": profile.ENROL_TEXTS,
        "setup": tts.setup_status(),
    }


@app.post("/api/books")
async def upload_book(file: UploadFile):
    data = await file.read()
    if len(data) > MAX_EPUB:
        raise fail(413, "epub_too_big", "The EPUB is larger than 100 MB")
    return await run_in_threadpool(books.add, data, file.filename)


@app.get("/api/books")
def list_books():
    return books.all_summaries()


@app.get("/api/books/{book_id}")
def get_book(book_id: str):
    return books.load(book_id)


@app.delete("/api/books/{book_id}")
def delete_book(book_id: str):
    books.delete(book_id)
    return {"ok": True}


@app.get("/api/tts/{book_id}/{ch}/{para}/{sent}")
def get_tts(book_id: str, ch: int, para: int, sent: int, engine: str = "kokoro",
            voice: str = synth.DEFAULT_VOICE, clone: int = 0, converter: str = "seedvc"):
    text = books.sentence(book_id, ch, para, sent)
    engine, voice = synth.pick(engine, voice)
    try:
        wav, mode = tts.reference(text, engine, voice, bool(clone), converter)
    except Exception as e:  # synthesis or conversion failed; the UI shows why
        raise fail(502, "tts_failed", f"Couldn't generate the audio: {e}", detail=str(e))
    return Response(wav, media_type="audio/wav",
                    headers={"Cache-Control": "private, max-age=86400", "X-Ref-Mode": mode})


@app.post("/api/score/{book_id}/{ch}/{para}/{sent}")
async def score(book_id: str, ch: int, para: int, sent: int, request: Request,
                engine: str = "kokoro", voice: str = synth.DEFAULT_VOICE, clone: int = 0,
                converter: str = "seedvc", session: str = "default", mode: str = "repeat"):
    body = await _wav_body(request)
    return await run_in_threadpool(_score, body, book_id, [ch, para, sent], engine, voice,
                                   bool(clone), converter, session, mode)


def _score(body: bytes, book_id: str, loc: list[int], engine: str, voice: str, clone: bool,
           converter: str, session: str, mode: str) -> dict:
    text = books.sentence(book_id, *loc)
    user = _load_take(body)
    if len(user) < audio.SR * MIN_TAKE_SECONDS or float(abs(user).max()) < MIN_TAKE_PEAK:
        raise fail(422, "no_voice_detected", "No voice detected in the recording")
    engine, voice = synth.pick(engine, voice)
    ref_wav, ref_mode = tts.reference(text, engine, voice, clone, converter)
    words = scoring.tokenize_words(text)
    ipas = [synth.ipa(w.lower()) for w in words]
    weights = [max(len(i.replace("ˈ", "").replace("ˌ", "")), 1) for i in ipas]
    res = scoring.compare(audio.load_audio(ref_wav), user, words, weights, mode=ref_mode).as_dict()
    for w, i in zip(res["words"], ipas):
        w["ipa"] = i
    res.update(ref_mode=ref_mode, text=text)
    res["recording"] = sessions.save_take(body, book_id, loc, text, mode, session, res)
    return res


@app.post("/api/locate/{book_id}/{ch}/{para}/{sent}")
async def locate(book_id: str, ch: int, para: int, sent: int, request: Request,
                 engine: str = "kokoro", voice: str = synth.DEFAULT_VOICE, clone: int = 0):
    """Where the reader is: their audio since the sentence began, aligned with the reference."""
    body = await _wav_body(request)
    return await run_in_threadpool(_locate, body, book_id, (ch, para, sent), engine, voice, bool(clone))


def _locate(body: bytes, book_id: str, loc: tuple[int, int, int], engine: str, voice: str, clone: bool) -> dict:
    text = books.sentence(book_id, *loc)
    nxt = books.next_sentence(book_id, *loc)
    engine, voice = synth.pick(engine, voice)
    user = _load_take(body)
    ref = audio.load_audio(tts.reference(text, engine, voice, clone)[0])
    ref_next = audio.load_audio(tts.reference(nxt, engine, voice, clone)[0]) if nxt else None
    return scoring.locate(ref, ref_next, user)


@app.get("/api/recordings/{name}")
def get_recording(name: str):
    p = sessions.recording_path(name)
    if p is None:
        raise HTTPException(404)
    return FileResponse(p, media_type="audio/wav")


@app.get("/api/report/{book_id}")
def report(book_id: str, session: str | None = None):
    return sessions.report(book_id, session)


@app.post("/api/voice")
async def enrol(request: Request):
    if not profile.converter_installed():
        raise fail(400, "openvoice_missing", "The OpenVoice model is missing from models/openvoice")
    body = await _wav_body(request)
    try:
        return await run_in_threadpool(profile.enrol, body)
    except profile.EnrolError as e:
        raise fail(422, e.code, str(e))


@app.delete("/api/voice")
def delete_voice():
    profile.delete_profile()
    return {"ok": True}


# The Svelte build (run.sh builds it). Without it only the API is served.
_DIST = os.path.join(ROOT, "frontend", "dist")
if os.path.exists(os.path.join(_DIST, "index.html")):
    app.mount("/", StaticFiles(directory=_DIST, html=True), name="web")
