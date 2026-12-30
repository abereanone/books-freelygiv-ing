"""The Bible books whose video is split into parts (PLAN.md section 5; Michael 2026-12-11 and 2026-12-29).

A part has its own code, "psa-1-41", used wherever a book code is: its kit folder (out/berean-standard-bible-psa-1-41),
the review site (video/psa-1-41), youtube.py --books, readalong.py and review_video.py. get("oba") is a whole book.
Once a part's chapters are all approved, video_queue.py builds that part; the other parts don't hold it up.
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
from pathlib import Path
from typing import NamedTuple

ROOT = Path(__file__).resolve().parent
SLUG = "berean-standard-bible"
BOOKS = json.loads((ROOT / "ab" / "bible_books.json").read_text(encoding="utf-8"))

# {book: {(first, last): what the part is about}}. Whole chapters, every chapter in exactly one part.
PARTS = {
    "gen": {(1, 11): "Beginnings", (12, 25): "Abraham", (26, 36): "Isaac and Jacob", (37, 50): "Joseph"},
    "exo": {(1, 15): "Out of Egypt", (16, 24): "To Sinai and the Law", (25, 40): "The Tabernacle"},
    "lev": {(1, 16): "Offerings and Priests", (17, 27): "Be Holy"},
    "num": {(1, 10): "At Sinai", (11, 25): "In the Wilderness", (26, 36): "On the Plains of Moab"},
    "deu": {(1, 11): "Moses Remembers", (12, 26): "The Laws", (27, 34): "Covenant and Moses’ Death"},
    "1sa": {(1, 15): "Samuel and Saul", (16, 31): "David and Saul"},
    "2sa": {(1, 10): "David’s Kingdom", (11, 24): "David’s Sin and Its Cost"},
    "1ki": {(1, 11): "Solomon", (12, 22): "The Divided Kingdom, Elijah"},
    "2ki": {(1, 17): "To the Fall of Israel", (18, 25): "Judah to Exile"},
    "1ch": {(1, 9): "Genealogies", (10, 29): "David"},
    "2ch": {(1, 9): "Solomon", (10, 20): "", (21, 36): "The Kings of Judah"},
    "psa": {(1, 41): "Book One", (42, 72): "Book Two", (73, 89): "Book Three", (90, 106): "Book Four", (107, 150): "Book Five"},
    "isa": {(1, 12): "", (13, 27): "", (28, 39): "", (40, 55): "", (56, 66): ""},
    "jer": {(1, 12): "", (13, 25): "", (26, 45): "Jeremiah’s Story", (46, 52): "The Nations, Jerusalem Falls"},
    "ezk": {(1, 24): "Judgment on Jerusalem", (25, 32): "The Nations", (33, 39): "Restoration", (40, 48): "The New Temple"},
    "mat": {(1, 7): "Birth and the Sermon on the Mount", (8, 18): "In Galilee", (19, 28): "Jerusalem, the Cross, the Empty Tomb"},
    "luk": {(1, 9): "Galilee", (10, 19): "The Road to Jerusalem", (20, 24): "Jerusalem"},
    "jhn": {(1, 12): "The Signs", (13, 21): "The Upper Room to the Resurrection"},
    "act": {(1, 12): "Jerusalem to Antioch", (13, 20): "Paul’s Journeys", (21, 28): "Paul’s Arrest, to Rome"},
}


class Part(NamedTuple):
    code: str
    book: str
    first: int
    last: int          # 0: the whole book
    about: str

    @property
    def name(self) -> str:
        """"Psalms 1–41"; a whole book is just its name."""
        return BOOKS[self.book]["name"] + (f" {self.first}–{self.last}" if self.last else "")

    def label(self, site: str) -> str:
        """The link's name in the BSB book.yaml `videos:`, under the book: "YouTube 1–41"."""
        return site + (f" {self.first}–{self.last}" if self.last else "")

    def has(self, file: str) -> bool:
        """Is this chapter file ("psa-023.mp3") in the part?"""
        book, _, n = file.removesuffix(".mp3").rpartition("-")
        return book == self.book and (not self.last or self.first <= int(n) <= self.last)


def codes(book: str) -> list[str]:
    return [f"{book}-{a}-{b}" for a, b in PARTS.get(book, {})]


def is_bible(code: str) -> bool:
    return code in BOOKS or code in codes(code.split("-")[0])


def get(code: str) -> Part:
    if code in BOOKS:
        return Part(code, code, 1, 0, "")
    book, *span = code.split("-")
    if code not in codes(book):
        raise SystemExit(f"{code}: not a Bible book or one of its parts")
    a, b = map(int, span)
    return Part(code, book, a, b, PARTS[book][(a, b)])


def from_title(title: str) -> str | None:
    """The code for a video's title, as typed on YouTube or Let's Church ("Psalms 1-41 - BSB Audiobook & Readalong")."""
    norm = lambda s: re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()
    m = re.fullmatch(r"(.+?)(?: -)? (?:Berean Standard Audio Bible|BSB Audio(?: Bible)?|BSB Audiobook(?: (?:&|and) Read-?along)?)",
                     re.sub(r"\s+", " ", title).strip(), re.I)
    return next((c for b in BOOKS for c in [b, *codes(b)] if norm(get(c).name) == norm(m.group(1))), None) if m else None


def chapter_count(book: str) -> int:
    """How many chapters the whole book has, recorded or not."""
    verses = json.loads((ROOT.parent / "public/bible/bible-tooltips-verses.json").read_text(encoding="utf-8"))["verses"]
    return len({k.split(":")[0] for k in verses if k.startswith(f"{book} ")})


def manifest() -> list[dict]:
    return json.loads((ROOT.parent / "data/src/books" / SLUG / "audio.json").read_text(encoding="utf-8"))["chapters"]


def kit(code: str) -> Path:
    """The video folder of a book or part, holding the published recording of each chapter (copied only when it differs:
    a retake is often built in a folder of its own, which left Joel's video folder on the old audio, 2026-12-29)."""
    p, out = get(code), ROOT / "out" / f"{SLUG}-{code}"
    out.mkdir(parents=True, exist_ok=True)
    chapters = [dict(c) for c in manifest() if p.has(c["file"])]
    for c in chapters:
        src, dst = ROOT / "out" / SLUG / c["file"], out / c["file"]
        md5 = lambda f: hashlib.md5(f.read_bytes()).hexdigest()[:10]
        if not dst.exists() or md5(dst) != c["hash"]:
            if md5(src) != c["hash"]:
                raise SystemExit(f"{code}: {src} is not the published recording")
            shutil.copyfile(src, dst)      # a new file time: a video made before this copy is out of date
    live = json.loads((ROOT.parent / "data/src/books" / SLUG / "audio.json").read_text(encoding="utf-8"))
    (out / "audio.json").write_text(json.dumps({**live, "chapters": chapters, "duration": sum(c["duration"] for c in chapters)},
                                               ensure_ascii=False), encoding="utf-8")
    if not (out / "timeline.json").exists():
        (out / "timeline.json").write_text("[]", encoding="utf-8")   # read-along videos are timed by Whisper, not from this
    return out
