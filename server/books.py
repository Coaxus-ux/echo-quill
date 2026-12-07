"""Uploaded books, stored as parsed JSON (chapters -> paragraphs -> sentences)."""

from __future__ import annotations

import hashlib
import json
import os
import time

from .epub import parse_epub

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BOOKS = os.path.join(ROOT, "data", "books")
os.makedirs(BOOKS, exist_ok=True)


class BookError(LookupError):
    """A book problem the UI translates by `code`."""

    def __init__(self, code: str, message: str, status: int = 404, **params):
        super().__init__(message)
        self.code, self.status, self.params = code, status, params


def valid_id(book_id: str) -> bool:
    return book_id.isalnum() and len(book_id) <= 64


def _path(book_id: str) -> str:
    p = os.path.join(BOOKS, f"{book_id}.json")
    if not valid_id(book_id) or not os.path.exists(p):
        raise BookError("book_not_found", "Book not found")
    return p


def load(book_id: str) -> dict:
    with open(_path(book_id)) as f:
        return json.load(f)


def summary(book: dict) -> dict:
    return {
        "id": book["id"], "title": book["title"], "author": book["author"],
        "chapters": len(book["chapters"]), "added": book.get("added", 0),
    }


def add(data: bytes, filename: str | None) -> dict:
    """Parse an EPUB and store it; the id is a hash of the file, so re-uploads replace it."""
    try:
        book = parse_epub(data)
    except Exception as e:  # any malformed EPUB: zip, XML or encoding errors
        raise BookError("epub_unreadable", f"Couldn't read the EPUB: {e}", 400, detail=str(e))
    if not book["chapters"]:
        raise BookError("epub_no_text", "The EPUB has no readable text (is it only images, or does it have DRM?)", 400)
    book_id = hashlib.sha1(data).hexdigest()[:12]
    book.update(id=book_id, filename=filename, added=time.time())
    with open(os.path.join(BOOKS, f"{book_id}.json"), "w") as f:
        json.dump(book, f, ensure_ascii=False)
    return summary(book)


def all_summaries() -> list[dict]:
    out = []
    for name in os.listdir(BOOKS):
        if name.endswith(".json"):
            with open(os.path.join(BOOKS, name)) as f:
                out.append(summary(json.load(f)))
    return sorted(out, key=lambda b: -b["added"])


def delete(book_id: str) -> None:
    os.remove(_path(book_id))


def sentence(book_id: str, ch: int, para: int, sent: int) -> str:
    try:
        return load(book_id)["chapters"][ch]["paragraphs"][para]["sentences"][sent]
    except (IndexError, KeyError, TypeError):
        raise BookError("sentence_not_found", "Sentence not found")


def next_sentence(book_id: str, ch: int, para: int, sent: int) -> str | None:
    """The sentence after this one in the same chapter, if any."""
    paras = load(book_id)["chapters"][ch]["paragraphs"]
    if sent + 1 < len(paras[para]["sentences"]):
        return paras[para]["sentences"][sent + 1]
    return next((p["sentences"][0] for p in paras[para + 1:] if p["sentences"]), None)
