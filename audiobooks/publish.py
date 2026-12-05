"""Put a finished audiobook on the site.

    python audiobooks/publish.py SLUG --local      # dev preview: files under public/, not on R2, not live
    python audiobooks/publish.py SLUG              # R2 upload, manifest published, Audiobook button
    python audiobooks/publish.py SLUG --links-only --youtube URL --spotify URL --apple URL --amazon URL   # add links to the button later

Run only after the book has been heard and passed. The real publish:
  1. makes out/SLUG/podcast.jpg (square art) if missing,
  2. uploads out/SLUG/*.mp3, the .m4b and podcast.jpg to R2 at SLUG/audio/,
  3. writes data/src/books/SLUG/audio.json with `published: true`,
  4. adds an `audiobook` entry to book.yaml ("Listen (MP3)" -> /audio/SLUG/, plus YouTube when given),
  5. credits the audiobook preparer (`audioPrepared: true`; --preparer, else queue.yaml defaults.preparer),
  6. sets book.yaml `audio: published`.
Then commit, and ask before pushing.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent
sys.path.insert(0, str(ROOT))
from ab import art, sources  # noqa: E402

R2_BASE = "https://files.books.freelygiv.ing"
LABELS = {"en": ("Audiobook", "Listen (MP3)", "YouTube"), "es": ("Audiolibro", "Escuchar (MP3)", "YouTube")}
LINKS = ("YouTube", "Let's Church", "Spotify", "Apple Podcasts", "Amazon Music")   # outside sources on the Audiobook button, in this order


def square_art(slug: str, out: Path, lang: str) -> Path:
    p = out / "podcast.jpg"
    if not p.exists():
        meta = sources.book_yaml(slug)
        art.square(sources.BOOKS / slug / "content" / meta.get("cover", "cover.jpg"), p, lang)
    return p


def write_manifest(slug: str, out: Path, base: str, published: bool) -> dict:
    m = json.loads((out / "audio.json").read_text(encoding="utf-8"))
    m.update({"base": base, "art": "podcast.jpg", "published": published})
    live = sources.BOOKS / slug / "audio.json"
    if live.exists():  # keep the first publish date, or the feed's episode dates move
        m["publishedAt"] = json.loads(live.read_text(encoding="utf-8")).get("publishedAt") or m.get("publishedAt")
    if published and not m.get("publishedAt"):
        m["publishedAt"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    with (sources.BOOKS / slug / "audio.json").open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(m, indent=1, ensure_ascii=False) + "\n")
    return m


def add_to_directories(slug: str) -> None:
    """directories.md: the book's podcast feed under "Feeds" (bare, for copy and paste) and an
    empty row in the Submitted table for Michael to fill in as he submits it."""
    f = ROOT / "directories.md"
    text = f.read_text(encoding="utf-8")
    feed = f"https://books.freely.giving/audio/{slug}/feed.xml"
    if "\n## Feeds\n" not in text:
        text = text.rstrip("\n") + "\n\n## Feeds\n\nEach published audiobook's podcast feed, to paste into Apple, Spotify, Amazon and Podcast Index.\n\n"
    if feed not in text:
        text = text.rstrip("\n") + f"\n\n{slug}\n{feed}\n"
    if f"| {slug} |" not in text:
        rows = list(re.finditer(r"^\| [a-z0-9-]+ \|.*$", text, re.M))
        if rows:
            end = rows[-1].end()
            text = text[:end] + f"\n| {slug} | | | | | | |" + text[end:]
    with f.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def set_button(slug: str, lang: str, links: dict | None = None) -> None:
    """Add (or refresh) the audiobook entry at the end of book.yaml's mediaTypes list.
    `links` = {"YouTube": url, "Spotify": url}; sources added earlier are kept."""
    f = sources.BOOKS / slug / "book.yaml"
    text = f.read_text(encoding="utf-8")
    label, listen, _ = LABELS.get(lang, LABELS["en"])
    srcs = [(listen, f"/audio/{slug}/")]
    for name in LINKS:
        url = (links or {}).get(name)
        if not url:
            m = re.search(rf"- name: {re.escape(name)}\n\s+url: (\S+)", text)
            url = m.group(1).strip('"') if m else None
        if url:
            srcs.append((name, url))
    entry = (f"    - type: audiobook\n      label: {label}\n      sources:\n"
             + "".join(f"        - name: {n}\n          url: {u}\n" for n, u in srcs))
    lines = text.splitlines(keepends=True)
    # Drop an existing entry of ours (one whose sources point at /audio/SLUG/).
    out, i = [], 0
    while i < len(lines):
        if lines[i].strip() == "- type: audiobook":
            j = i + 1
            while j < len(lines) and lines[j].startswith("      "):
                j += 1
            block = "".join(lines[i:j])
            if f"/audio/{slug}/" in block:
                i = j
                continue
        out.append(lines[i])
        i += 1
    lines = out
    start = next(i for i, ln in enumerate(lines) if ln.rstrip() == "  mediaTypes:")
    end = start + 1
    while end < len(lines) and (lines[end].startswith("    ") or not lines[end].strip()):
        end += 1
    if not lines[end - 1].endswith("\n"):
        lines[end - 1] += "\n"
    lines.insert(end, entry)
    nl = "\r\n" if b"\r\n" in f.read_bytes() else "\n"   # keep the file's own line endings
    with f.open("w", encoding="utf-8", newline=nl) as fh:
        fh.write("".join(lines))


def set_preparer(slug: str, person: str) -> None:
    """Credit `person` (a person.yaml slug) with the audiobook: `audioPrepared: true` on their
    existing credit, or a new credit at the end of the list."""
    f = sources.BOOKS / slug / "book.yaml"
    if any(c.get("audioPrepared") for c in sources.book_yaml(slug).get("credits", [])):
        return
    raw = f.read_bytes()
    nl = "\r\n" if b"\r\n" in raw else "\n"
    lines = raw.decode("utf-8").splitlines()
    start = next(i for i, ln in enumerate(lines) if ln.rstrip() == "  credits:")
    end = start + 1
    while end < len(lines) and lines[end].startswith("    "):
        end += 1
    mine = next((i for i in range(start + 1, end) if lines[i].strip() == f"- person: {person}"), None)
    if mine is not None:
        j = mine + 1
        while j < end and lines[j].startswith("      "):
            j += 1
        lines.insert(j, "      audioPrepared: true")
    else:
        lines[end:end] = [f"    - person: {person}", "      audioPrepared: true"]
    with f.open("w", encoding="utf-8", newline=nl) as fh:
        fh.write("\n".join(lines) + "\n")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("slug")
    ap.add_argument("--local", action="store_true", help="dev preview from public/static/audio/, not live")
    ap.add_argument("--youtube", help="YouTube video or playlist URL for the button")
    ap.add_argument("--spotify", help="Spotify show URL for the button")
    ap.add_argument("--apple", help="Apple Podcasts show URL for the button")
    ap.add_argument("--amazon", help="Amazon Music show URL for the button")
    ap.add_argument("--links-only", action="store_true", help="only update the button's outside links")
    ap.add_argument("--force", action="store_true", help="re-upload files already on R2")
    ap.add_argument("--preparer", help="person.yaml slug credited with the audiobook (default: queue.yaml defaults.preparer)")
    a = ap.parse_args()
    if a.links_only:
        lang = json.loads((sources.BOOKS / a.slug / "audio.json").read_text(encoding="utf-8")).get("lang", "en")
        set_button(a.slug, lang, {"YouTube": a.youtube, "Spotify": a.spotify, "Apple Podcasts": a.apple, "Amazon Music": a.amazon})
        print(f"{a.slug}: Audiobook button links updated in book.yaml. Commit, then ask before pushing.")
        return
    out = ROOT / "out" / a.slug
    if not (out / "audio.json").exists():
        raise SystemExit(f"no finished audiobook in {out}; run make_audiobook.py first")
    lang = json.loads((out / "audio.json").read_text(encoding="utf-8")).get("lang", "en")
    square_art(a.slug, out, lang)

    if a.local:
        dest = REPO / "public" / "static" / "audio" / a.slug
        dest.mkdir(parents=True, exist_ok=True)
        for p in out.iterdir():
            if p.suffix in (".mp3", ".m4b", ".jpg"):
                shutil.copy2(p, dest / p.name)
        write_manifest(a.slug, out, f"/static/audio/{a.slug}/", published=False)
        print(f"dev preview: http://localhost:4321/audio/{a.slug}/  (restart npm run dev if it was running)")
        print(f"not live: audio.json says published: false. Delete data/src/books/{a.slug}/audio.json to undo.")
        return

    r = subprocess.run(["node", str(ROOT / "upload-audio.mjs"), a.slug] + (["--force"] if a.force else []), cwd=REPO)
    if r.returncode:
        raise SystemExit("upload failed; nothing on the site changed")
    write_manifest(a.slug, out, f"{R2_BASE}/{a.slug}/audio/", published=True)
    set_button(a.slug, lang, {"YouTube": a.youtube, "Spotify": a.spotify, "Apple Podcasts": a.apple, "Amazon Music": a.amazon})
    queue = yaml.safe_load((ROOT / "queue.yaml").read_text(encoding="utf-8")) or {}
    preparer = a.preparer or (queue.get("defaults") or {}).get("preparer")
    if preparer:
        set_preparer(a.slug, preparer)
    sources.set_audio(a.slug, "published")
    add_to_directories(a.slug)
    print(f"published {a.slug}: data/src/books/{a.slug}/audio.json and book.yaml updated. Commit, then ask before pushing.")


if __name__ == "__main__":
    main()
