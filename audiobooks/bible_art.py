"""Site banners for the Bible audio page: one small tinted engraving per Bible book.

    python audiobooks/bible_art.py

Reads books/berean-standard-bible.yaml `youtube: art: <code>: banner` (or the thumbnail's crop) and
writes public/static/bible-art/<code>.webp, which /audio/berean-standard-bible/ shows above that
book's chapters (lazy: only once the book is picked).
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from ab import art, sources  # noqa: E402

OUT = ROOT.parent / "public" / "static" / "bible-art"

import json  # noqa: E402

yt = sources.overrides("berean-standard-bible").get("youtube") or {}
index = {}
for code, cfg in (yt.get("art") or {}).items():
    spec = cfg.get("banner") or cfg["thumb"]
    p = art.engraving_banner(ROOT / "art" / "bible" / spec["pic"], OUT / f"{code}.webp",
                             tuple(spec.get("focus", (0.5, 0.5))), spec.get("zoom", 1.0))
    index[code] = {"title": cfg.get("title", ""), "credit": cfg.get("credit", yt.get("credit", ""))}
    print(p, f"{p.stat().st_size / 1000:.0f} KB")
(OUT / "index.json").write_text(json.dumps(index, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
