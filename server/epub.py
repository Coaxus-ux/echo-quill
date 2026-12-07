"""EPUB -> chapters -> paragraphs -> sentences (plain text only)."""

from __future__ import annotations

import re
import warnings
from io import BytesIO

import ebooklib
from bs4 import BeautifulSoup, XMLParsedAsHTMLWarning
from ebooklib import epub

warnings.filterwarnings("ignore", category=XMLParsedAsHTMLWarning)
warnings.filterwarnings("ignore", category=UserWarning, module="ebooklib")
warnings.filterwarnings("ignore", category=FutureWarning, module="ebooklib")

BLOCKS = ["p", "h1", "h2", "h3", "h4", "h5", "h6", "li", "blockquote", "dd", "dt", "pre"]
ABBR = r"(?:Mr|Mrs|Ms|Dr|Prof|Sr|Jr|St|vs|etc|e\.g|i\.e|Mt|No|Vol|Ch|Fig|Inc|Ltd|Co)"
MAX_SENTENCE = 400  # characters; longer runs are split at commas/semicolons


def split_sentences(text: str) -> list[str]:
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return []
    protected = re.sub(rf"\b({ABBR})\.", r"\1<DOT>", text)
    parts = re.split(r"(?<=[.!?…])[\"”’)\]]*\s+(?=[\"“‘(\[]?[A-Z0-9])", protected)
    out: list[str] = []
    for p in parts:
        out.extend(_split_long(p.replace("<DOT>", ".").strip()))
    return out


def _split_long(p: str) -> list[str]:
    """Pieces of at most MAX_SENTENCE characters, cut at a comma, semicolon or space."""
    out: list[str] = []
    for _ in range(len(p)):  # every cut removes at least two characters
        if len(p) <= MAX_SENTENCE:
            break
        cut = max(p.rfind(", ", 0, MAX_SENTENCE), p.rfind("; ", 0, MAX_SENTENCE))
        if cut < 80:
            cut = p.rfind(" ", 0, MAX_SENTENCE)
        if cut < 1:  # no space to cut at (a URL, CJK text)
            cut = MAX_SENTENCE - 1
        out.append(p[: cut + 1].strip())
        p = p[cut + 1 :].strip()
    assert len(p) <= MAX_SENTENCE or not p, "sentence still too long after splitting"
    if p:
        out.append(p)
    return out


def _chapter_title(soup: BeautifulSoup, fallback: str) -> str:
    for tag in ("h1", "h2", "h3", "title"):
        el = soup.find(tag)
        if el and el.get_text(strip=True):
            return el.get_text(" ", strip=True)[:120]
    return fallback


def parse_epub(data: bytes) -> dict:
    book = epub.read_epub(BytesIO(data), options={"ignore_ncx": True})
    title = (book.get_metadata("DC", "title") or [[None]])[0][0] or "Untitled"
    author = (book.get_metadata("DC", "creator") or [[None]])[0][0] or ""

    chapters = []
    for idref, _ in book.spine:
        item = book.get_item_with_id(idref)
        if item is None or item.get_type() != ebooklib.ITEM_DOCUMENT:
            continue
        soup = BeautifulSoup(item.get_content(), "lxml")
        for bad in soup(["script", "style", "nav", "aside", "sup"]):
            bad.decompose()
        for br in soup.find_all("br"):
            br.replace_with("\n")
        paragraphs = []
        for el in soup.find_all(BLOCKS + ["div"]):
            if el.find(BLOCKS + ["div"]):  # skip containers; their children are visited
                continue
            # No separator: inline tags (<em>, drop caps) must not add spaces.
            sents = split_sentences(el.get_text())
            if sents:
                paragraphs.append({"heading": el.name.startswith("h"), "sentences": sents})
        if not paragraphs:
            body = soup.body.get_text("\n", strip=True) if soup.body else ""
            for line in body.split("\n"):
                sents = split_sentences(line)
                if sents:
                    paragraphs.append({"heading": False, "sentences": sents})
        n_words = sum(len(s.split()) for p in paragraphs for s in p["sentences"])
        if n_words < 3:
            continue
        chapters.append({
            "title": _chapter_title(soup, f"Section {len(chapters) + 1}"),
            "paragraphs": paragraphs,
            "words": n_words,
        })
    return {"title": title, "author": author, "chapters": chapters}
