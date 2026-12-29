"""Put a finished read-along video on the review site (review.freelygiv.ing), before it goes to YouTube.

    python audiobooks/review_video.py jas                      # a Bible book, by code
    python audiobooks/review_video.py on-the-election-of-infants   # any other book, by slug
    python audiobooks/review_video.py --list
    python audiobooks/review_video.py --publish jas            # once it is on YouTube: the download link on BFG
    python audiobooks/review_video.py --remove jas             # sent by mistake: off the site (the file stays on R2)

The file goes to R2 under review/<md5>/, an address nobody can guess. Sending a corrected video deletes the
faulty one and needs a new approval. Refuses a video that is not a read-along or is older than its audio.
--publish keeps the latest version of the video on R2 at <book slug>/video/, adds its download link to book.yaml
(commit it, and ask before pushing), and takes it off the review site.
review_sync.py (and the morning check) reports what was approved and any problems.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path

import bible_parts
import channel_videos
from review_sync import ROOT, SLUG, execute, q, query

R2 = "https://files.books.freelygiv.ing/"


def r2(*args: str) -> None:
    subprocess.run(["node", str(ROOT / "review-upload.mjs"), *args], check=True)


def seconds(mp4: Path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(mp4)],
                       check=True, capture_output=True, text=True)
    return round(float(r.stdout), 2)


def find(name: str) -> list[tuple[str, str, Path]]:
    """[(id, title, file)]: one per part."""
    out = ROOT / "out" / (f"{SLUG}-{name}" if bible_parts.is_bible(name) else name)
    mp4s = sorted((out / "youtube").glob("*Audiobook & Readalong*.mp4"))
    if not mp4s:
        raise SystemExit(f"{name}: no read-along video in {out / 'youtube'}; build it with youtube.py first")
    newest = max((p.stat().st_mtime for p in out.glob("*.mp3")), default=0)
    stale = [p.name for p in mp4s if p.stat().st_mtime < newest]
    if stale:
        raise SystemExit(f"{name}: the audio is newer than {', '.join(stale)}; rebuild the video first")
    if bible_parts.is_bible(name):   # a re-recorded chapter may be only in the published manifest
        published = {c["file"]: c["hash"] for c in json.loads((ROOT.parent / "data/src/books" / SLUG / "audio.json").read_text(encoding="utf-8"))["chapters"]}
        off = [p.stem for p in out.glob("*.mp3") if p.name in published and hashlib.md5(p.read_bytes()).hexdigest()[:10] != published[p.name]]
        if off:
            raise SystemExit(f"{name}: {', '.join(off)} differs from the published audio; rebuild the video first")
    return [(f"video/{name}" + (f"-{i}" if len(mp4s) > 1 else ""), p.stem.replace(" - Audiobook & Readalong", "").replace(" - BSB Audiobook & Readalong", ""), p)
            for i, p in enumerate(mp4s, 1)]


def link(name: str, label: str, url: str) -> None:
    """The download link in book.yaml: with the Bible book's videos, or last on the book's Audiobook button."""
    if bible_parts.is_bible(name):
        p = bible_parts.get(name)
        channel_videos.add_bible_video(p.book, p.label(label), url, set())
        return
    path = ROOT.parent / "data/src/books" / name / "book.yaml"
    lines = path.read_text(encoding="utf-8").split("\n")
    i = next(k for k, ln in enumerate(lines) if ln.strip() == "- type: audiobook")
    last, indent = None, ""
    for k in range(i + 1, len(lines)):
        s = lines[k].strip()
        if s.startswith("- type:") or (s and not lines[k].startswith("  ")):
            break
        if s == f"- name: {label}":   # a newer version: same link, new address
            lines[k + 1] = f"{indent or lines[k][:len(lines[k]) - len(lines[k].lstrip())]}  url: {url}"
            break
        if s.startswith("- name:"):
            indent = lines[k][:len(lines[k]) - len(lines[k].lstrip())]
        if s.startswith("url:"):
            last = k
    else:
        k = len(lines)
    if f"url: {url}" not in "\n".join(lines):
        lines[last + 1:last + 1] = [f"{indent}- name: {label}", f"{indent}  url: {url}"]
    path.write_bytes("\n".join(lines).encode("utf-8"))


def take_off(where: str, r: dict) -> None:
    cid = q(r["id"])
    execute(where, [f"DELETE FROM {t} WHERE chapter = {cid};" for t in ("reviews", "claims", "listening")] + [f"DELETE FROM chapters WHERE id = {cid};"])


def publish(where: str, name: str, have: dict) -> None:
    parts = find(name)
    status = {}
    for r in query(where, "SELECT r.chapter, r.kind FROM reviews r JOIN chapters c ON c.id = r.chapter AND c.hash = r.hash WHERE c.slug = 'video' AND r.resolved = 0"):
        status.setdefault(r["chapter"], set()).add(r["kind"])
    for i, (cid, title, mp4) in enumerate(parts, 1):
        md5 = hashlib.md5(mp4.read_bytes()).hexdigest()
        row = have.get(cid)
        if row and (row["hash"] != md5[:10] or status.get(cid) != {"approve"}):
            raise SystemExit(f"{title}: this version is not approved on the review site")
        folder = SLUG if bible_parts.is_bible(name) else name
        key = f"{folder}/video/{cid[6:]}.mp4"
        r2("put", str(mp4), key)
        base = "Download" if bible_parts.is_bible(name) else "Download video"
        link(name, base + (f" (part {i})" if len(parts) > 1 else ""), f"{R2}{key}?v={md5[:10]}")
        if row:
            take_off(where, row)
            r2("delete", row["url"].removeprefix(R2))
        print(f"{title}: {R2}{key} ({mp4.stat().st_size / 1e6:.0f} MB)")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("name", nargs="?")
    ap.add_argument("--remove", action="store_true")
    ap.add_argument("--publish", action="store_true")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--local", action="store_true")
    a = ap.parse_args()
    where = "--local" if a.local else "--remote"
    have = {r["id"]: r for r in query(where, "SELECT id, title, url, hash FROM chapters WHERE slug = 'video' ORDER BY title")}
    if a.list or not a.name:
        print("\n".join(f"{r['id'][6:]}: {r['title']}" for r in have.values()) or "no videos on the review site")
        return
    if not re.fullmatch(r"[a-z0-9-]+", a.name):
        raise SystemExit("give a Bible book code or a book slug")
    if a.remove:
        gone = [r for i, r in have.items() if re.fullmatch(rf"video/{a.name}(-\d)?", i)]
        for r in gone:
            take_off(where, r)
            print(f"{r['title']}: off the review site; backup stays on R2 at {r['url'].removeprefix(R2)}")
        if not gone:
            print(f"{a.name} is not on the review site")
        return
    if a.publish:
        publish(where, a.name, have)
        return
    for cid, title, mp4 in find(a.name):
        md5 = hashlib.md5(mp4.read_bytes()).hexdigest()
        old = have.get(cid)
        if old and old["hash"] == md5[:10]:
            print(f"{title}: already there")
            continue
        key = f"review/{md5}/{cid[6:]}.mp4"
        r2("put", str(mp4), key)
        execute(where, ["INSERT INTO chapters (id, slug, book, title, url, ord, duration, hash) VALUES ("
                        + ", ".join(q(v) for v in (cid, "video", "Videos", title, R2 + key, 0, seconds(mp4), md5[:10]))
                        + ") ON CONFLICT (id) DO UPDATE SET title = excluded.title, url = excluded.url, duration = excluded.duration, hash = excluded.hash;"])
        if old:
            r2("delete", old["url"].removeprefix(R2))
        print(f"{title}: on the review site ({mp4.stat().st_size / 1e6:.0f} MB)")


if __name__ == "__main__":
    main()
