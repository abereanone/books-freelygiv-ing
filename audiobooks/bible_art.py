"""Site banners for the Bible audio page: one small tinted engraving per Bible book.

    python audiobooks/bible_art.py

Each book's picture comes from books/berean-standard-bible.yaml `youtube: art: <code>` (Jonah, with a
picture per chapter), else from art/bible/picks.json (bible_art_import.py). Writes
public/static/bible-art/<code>.webp and index.json, which /audio/berean-standard-bible/ shows above
that book's chapters (lazy: only once the book is picked).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from ab import art, sources  # noqa: E402
from PIL import Image  # noqa: E402

OUT = ROOT.parent / "public" / "static" / "bible-art"
PICKS = ROOT / "art" / "bible" / "picks.json"


def book_art() -> dict:
    """{code: {thumb, banner, chapters?, title, credit}} for every Bible book with a picture."""
    yt = sources.overrides("berean-standard-bible").get("youtube") or {}
    picks = json.loads(PICKS.read_text(encoding="utf-8")) if PICKS.exists() else {}
    out = {}
    for code, p in picks.items():
        spec = {"pic": p["pic"], "focus": p["focus"]}
        out[code] = {"thumb": spec, "banner": spec, "title": p["title"], "credit": p["artist"]}
    for code, cfg in (yt.get("art") or {}).items():
        out[code] = {**cfg, "banner": cfg.get("banner") or cfg["thumb"], "credit": cfg.get("credit", yt.get("credit", ""))}
    return out


if __name__ == "__main__":
    index = {}
    for code, cfg in sorted(book_art().items()):
        spec = cfg["banner"]
        pic = ROOT / "art" / "bible" / spec["pic"]
        if not pic.exists():
            print(f"{code}: {pic.name} missing (bible_art_import.py)")
            continue
        p = art.engraving_banner(pic, OUT / f"{code}.webp")
        w, h = Image.open(p).size
        index[code] = {"title": cfg.get("title", ""), "credit": cfg.get("credit", ""), "w": w, "h": h}
        print(p.name, f"{p.stat().st_size / 1000:.0f} KB")
    (OUT / "index.json").write_text(json.dumps(index, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
