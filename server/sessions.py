"""Scored takes: the recordings and a JSON-lines log per book, and the session report."""

from __future__ import annotations

import json
import os
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RECORDINGS = os.path.join(ROOT, "data", "recordings")
SESSIONS = os.path.join(ROOT, "data", "sessions")
for _d in (RECORDINGS, SESSIONS):
    os.makedirs(_d, exist_ok=True)


def safe_session(session: str) -> str:
    return "".join(c for c in session if c.isalnum() or c in "-_")[:40] or "default"


def recording_path(name: str) -> str | None:
    """Path of a saved take, or None for a missing file or a name that leaves the folder."""
    if "/" in name or "\\" in name or not name.endswith(".wav"):
        return None
    p = os.path.join(RECORDINGS, name)
    return p if os.path.exists(p) else None


def save_take(body: bytes, book_id: str, loc: list[int], text: str, mode: str,
              session: str, res: dict) -> str:
    """Store the recording and log its scores; returns the recording's name."""
    assert len(loc) == 3
    name = f"{book_id}_{loc[0]}_{loc[1]}_{loc[2]}_{int(time.time() * 1000)}.wav"
    with open(os.path.join(RECORDINGS, name), "wb") as f:
        f.write(body)
    entry = {
        "t": time.time(), "session": safe_session(session), "book": book_id, "loc": loc,
        "text": text, "mode": mode, "ref_mode": res["ref_mode"], "score": res["score"],
        "pronunciation": res["pronunciation"], "intonation": res["intonation"],
        "rhythm": res["rhythm"], "recording": name, "quality": res["quality"],
        "words": [{"word": w["word"], "score": w["score"], "ipa": w["ipa"]} for w in res["words"]],
    }
    with open(os.path.join(SESSIONS, f"{book_id}.jsonl"), "a") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return name


def _rows(book_id: str, session: str | None) -> list[dict]:
    p = os.path.join(SESSIONS, f"{book_id}.jsonl")
    if not book_id.isalnum() or not os.path.exists(p):
        return []
    with open(p) as f:
        rows = [json.loads(line) for line in f if line.strip()]
    return [r for r in rows if r["session"] == session] if session else rows


def _reliable(r: dict) -> bool:
    return r.get("quality", {}).get("reliable", True)  # takes logged before quality checks count


def report(book_id: str, session: str | None = None) -> dict:
    """Averages over the takes that count, and every take from worst to best."""
    rows = _rows(book_id, session)
    if not rows:
        return {"count": 0}
    trusted = [r for r in rows if _reliable(r)]

    def avg(key: str) -> float | None:
        vals = [r[key] for r in trusted if r.get(key) is not None]
        return round(sum(vals) / len(vals), 1) if vals else None

    sentences = [{"loc": r["loc"], "text": r["text"], "score": r["score"], "recording": r["recording"],
                  "reliable": _reliable(r)} for r in rows]
    return {
        "count": len(rows), "unreliable": len(rows) - len(trusted),
        "score": avg("score"), "pronunciation": avg("pronunciation"),
        "intonation": avg("intonation"), "rhythm": avg("rhythm"),
        "ref_modes": sorted({r["ref_mode"] for r in rows}),
        "sentences": sorted(sentences, key=lambda x: (not x["reliable"], x["score"])),
    }
