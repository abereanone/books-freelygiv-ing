"""Add recorded Bible books to the published Bible audiobook.

    python audiobooks/bible_add.py jon            # merge out/berean-standard-bible-jon/ into the Bible
    python audiobooks/bible_add.py jon --upload   # ... and send those MP3s to R2

A book recorded with `make_audiobook.py berean-standard-bible --books jon` is built in its own folder
so the published set is never overwritten. This copies its chapter MP3s into out/berean-standard-bible/
and merges their chapters into data/src/books/berean-standard-bible/audio.json in canonical order (the
site's Bible player picks book, then chapter). The M4B is left as it is.
Then add the book to the confession site's list (apps/web/src/lib/bible/audio.ts, FREELY_GIVEN_BOOKS).
"""
from __future__ import annotations

import argparse
import filecmp
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from ab import sources  # noqa: E402

SLUG = "berean-standard-bible"
ORDER = list(json.loads((ROOT / "ab" / "bible_books.json").read_text(encoding="utf-8")))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("books", help="e.g. jon or jon,rut (the --books given to make_audiobook.py)")
    ap.add_argument("--upload", action="store_true")
    a = ap.parse_args()
    src = ROOT / "out" / f"{SLUG}-{a.books.replace(',', '-')}"
    dst = ROOT / "out" / SLUG
    new = json.loads((src / "audio.json").read_text(encoding="utf-8"))["chapters"]
    live_path = sources.BOOKS / SLUG / "audio.json"
    live = json.loads(live_path.read_text(encoding="utf-8"))
    files = {c["file"] for c in new}
    chapters = [c for c in live["chapters"] if c["file"] not in files] + new
    chapters.sort(key=lambda c: (ORDER.index(c["file"].split("-")[0]), c["file"]))
    for i, c in enumerate(chapters, 1):
        c["n"] = i
    # Only chapters whose MP3 differs from the published copy go to R2 (a one-chapter fix re-sent all 150 Psalms, 2026-12-10)
    changed = sorted(c["file"] for c in new
                     if not (dst / c["file"]).exists() or not filecmp.cmp(src / c["file"], dst / c["file"], shallow=False))
    for c in new:
        shutil.copy2(src / c["file"], dst / c["file"])
    live["chapters"] = chapters
    live["duration"] = round(sum(c["duration"] for c in chapters), 2)
    with live_path.open("w", encoding="utf-8", newline="\n") as fh:
        json.dump(live, fh, indent=1, ensure_ascii=False)
        fh.write("\n")
    print(f"{len(new)} chapters added; the Bible now has {len(chapters)} chapters, {live['duration'] / 3600:.2f} h")
    app = ROOT.parents[1] / "confession" / "scripts" / "sync-audio-hashes.mjs"   # the confession app plays these MP3s by hash too
    if app.exists():
        subprocess.run(["node", str(app)], check=True)
    if a.upload:
        if not changed:
            print("no MP3 changed: nothing to upload")
            return
        subprocess.run(["node", str(ROOT / "upload-audio.mjs"), SLUG, *changed], check=True, cwd=ROOT.parent)
        # The review site (review.freelygiv.ing) lists the new recordings. The audio is up either way, so a failure only warns.
        if subprocess.run([sys.executable, str(ROOT / "review_sync.py")]).returncode:
            print("WARNING: the review site was not updated; run python audiobooks/review_sync.py")


if __name__ == "__main__":
    main()
