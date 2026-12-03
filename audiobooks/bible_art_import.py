"""Bring chosen Bible engravings into art/bible/ (one per Bible book).

    python audiobooks/bible_art_import.py PICKS.json DOWNLOAD_DIR

PICKS.json: {code: {file, url, title, focus: [x, y], scan?: true}} (Wikimedia Commons, public domain).
DOWNLOAD_DIR holds <code>.jpg as downloaded. Page scans (an engraving printed on a book page) are
cropped to the engraving itself. Writes art/bible/<code>.jpg (grey, at most 2000 px tall; not in
git, re-fetch from the URLs) and art/bible/picks.json (committed: what each book uses and where
it came from). Focus points on scans are moved into the cropped picture.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent
ART = ROOT / "art" / "bible"


def longest_run(mask: np.ndarray) -> tuple[int, int]:
    best, start, cur = (0, 0), None, 0
    for i, v in enumerate(list(mask) + [False]):
        if v and start is None:
            start = i
        if not v and start is not None:
            if i - start > best[1] - best[0]:
                best = (start, i)
            start = None
    return best


def plate_box(im: Image.Image) -> tuple[float, float, float, float]:
    """The engraving on a scanned page: the longest band of rows, then columns, that are mostly ink."""
    small = np.asarray(im.convert("L").resize((600, int(600 * im.height / im.width))), dtype=np.float32)
    dark = small < 150
    r0, r1 = longest_run(dark.mean(axis=1) > 0.22)
    c0, c1 = longest_run(dark[r0:r1].mean(axis=0) > 0.22)
    h, w = small.shape
    pad = 0.006
    return (c0 / w + pad, r0 / h + pad, c1 / w - pad, r1 / h - pad)


def main() -> None:
    picks = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    dl = Path(sys.argv[2])
    ART.mkdir(parents=True, exist_ok=True)
    index_path = ART / "picks.json"
    index = json.loads(index_path.read_text(encoding="utf-8")) if index_path.exists() else {}
    for code, p in sorted(picks.items()):
        if code == "jon":                       # Jonah has its own pictures in books/berean-standard-bible.yaml
            continue
        src = dl / f"{code}.jpg"
        if not src.exists():
            print(f"{code}: not downloaded")
            continue
        im = Image.open(src).convert("L")
        focus = list(p.get("focus") or [0.5, 0.5])
        if p.get("scan"):
            b = plate_box(im)
            given = p.get("plate_box")          # measured by eye; wins when the ink finder missed part of a light plate
            if given and abs((b[2] - b[0]) - (given[2] - given[0])) > 0.06:
                b = (given[0] + 0.008, given[1] + 0.008, given[2] - 0.008, given[3] - 0.008)
            im = im.crop((int(b[0] * im.width), int(b[1] * im.height), int(b[2] * im.width), int(b[3] * im.height)))
            focus = [min(max((focus[0] - b[0]) / (b[2] - b[0]), 0), 1), min(max((focus[1] - b[1]) / (b[3] - b[1]), 0), 1)]
            if p.get("focus") == [0.5, 0.5]:
                focus = [0.5, 0.5]
        if im.height > 2000:
            im = im.resize((int(im.width * 2000 / im.height), 2000), Image.LANCZOS)
        im.save(ART / f"{code}.jpg", quality=88, optimize=True)
        index[code] = {"pic": f"{code}.jpg", "title": p["title"], "focus": [round(f, 3) for f in focus],
                       "source": p.get("url") or p.get("original", ""), "file": p["file"].removeprefix("File:"),
                       "artist": "Julius Schnorr von Carolsfeld, 1860" if "Schnorr" in p["file"] or "Schnorr" in p.get("artist", "") else "Gustave Doré, 1866"}
        print(f"{code}: {im.size}")
    index_path.write_text(json.dumps(dict(sorted(index.items())), indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
