"""Videos from approval to upload (Michael, 2026-12-27). Bible books: their chapters are approved on the review site.

    python audiobooks/video_queue.py --build            # Windows task "BFG Video Builder", every 4 hours
    python audiobooks/video_queue.py --build --dry-run  # say what it would build
    python audiobooks/video_queue.py --uploads          # approved videos not yet on YouTube and Let's Church

--build: every Bible book whose chapters are all approved gets its read-along video, sent to the review site. A book
with any video link in book.yaml (posted before) is left alone. A video already on the review site is rebuilt only when the audio
has changed since, so a video with reported problems waits for Claude to fix it. Books over 2 hours are split into
parts (PLAN.md section 5), which this can't do: they are reported. Writes work/video-queue.json (last run, problems).
--uploads: read only. Compares the approved videos with both channels; a video leaves the list once it is on both.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import yaml

import channel_videos
import review_video
from review_sync import BOOKS, ROOT, SLUG, query

STATE = ROOT / "work" / "video-queue.json"
LOCK = ROOT / "work" / "_video-queue.lock"
LOG = ROOT / "work" / "video-queue.log"
LONG = 2 * 3600


def log(msg: str) -> None:
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')}  {msg}"
    print(line, flush=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def running(lock: Path) -> bool:
    pid = lock.read_text().strip() if lock.exists() else ""
    return bool(pid) and re.search(rf"\b{pid}\b", subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"],
                                                                capture_output=True, text=True).stdout) is not None


def rows() -> tuple[list[dict], dict]:
    """(review-site rows, {id: kinds of open review on the current version})."""
    db = query("--remote", "SELECT id, slug, title, hash, duration FROM chapters")
    kinds = {}
    for r in query("--remote", "SELECT r.chapter, r.kind FROM reviews r JOIN chapters c ON c.id = r.chapter AND c.hash = r.hash WHERE r.resolved = 0"):
        kinds.setdefault(r["chapter"], set()).add(r["kind"])
    return db, kinds


def bible_links() -> dict:
    return ((yaml.safe_load(channel_videos.BSB.read_text(encoding="utf-8"))[0]).get("videos")) or {}


def plan(manifest: list[dict], db: list[dict], kinds: dict, posted: set) -> tuple[list[str], list[str]]:
    """(codes fully approved and never posted, long ones that need splitting). Every published chapter must be
    on the site in its published recording, approved, with no open problem."""
    have = {r["id"]: r for r in db}
    books: dict[str, list] = {}
    for c in manifest:
        books.setdefault(c["file"].split("-")[0], []).append(c)
    ready, long = [], []
    for code, chs in books.items():
        ids = [(f"{SLUG}/{c['file'][:-4]}", c["hash"]) for c in chs]
        if code in posted or not all(have.get(i, {}).get("hash") == h and kinds.get(i) == {"approve"} for i, h in ids):
            continue
        (long if sum(c["duration"] for c in chs) > LONG else ready).append(code)
    return ready, long


def current(code: str) -> bool:
    """The local video exists, is newer than its audio, and the audio is the published recording."""
    try:
        return bool(review_video.find(code))
    except SystemExit:
        return False


def audio_problem(code: str, manifest: list[dict]) -> str:
    """The local MP3s must be the approved recordings, or the video would carry the wrong audio."""
    out = ROOT / "out" / f"{SLUG}-{code}"
    want = {c["file"]: c["hash"] for c in manifest if c["file"].startswith(code + "-")}
    here = {p.name: hashlib.md5(p.read_bytes()).hexdigest()[:10] for p in out.glob(f"{code}-*.mp3")}
    bad = sorted(f for f in want.keys() | here.keys() if want.get(f) != here.get(f))
    return f"local audio is not the approved recording: {', '.join(bad)}" if bad else ""


def build(dry: bool) -> int:
    if running(LOCK) or running(ROOT / "work" / "_nightly.lock"):
        log("another run is still going; waiting for the next one")
        return 0
    if not dry:
        LOCK.write_text(str(os.getpid()))
    problems = []
    try:
        manifest = json.loads((ROOT.parent / "data/src/books" / SLUG / "audio.json").read_text(encoding="utf-8"))["chapters"]
        db, kinds = rows()
        on_site = {r["id"] for r in db if r["slug"] == "video"}
        ready, long = plan(manifest, db, kinds, set(bible_links()))
        problems += [f"{BOOKS[c]['name']}: approved, but over 2 hours, so it has to be split into parts first" for c in long]
        # a video made before the current look is rebuilt, except one already sent for review
        look = max((ROOT / f).stat().st_mtime for f in ("readalong.py", "youtube.py"))
        for code in ready:
            name = BOOKS[code]["name"]
            if f"video/{code}" in on_site and current(code):
                continue
            if bad := audio_problem(code, manifest):
                problems.append(f"{name}: {bad}")
                continue
            fresh = current(code) and min(p.stat().st_mtime for _, _, p in review_video.find(code)) > look
            if dry:
                log(f"would {'send' if fresh else 'build and send'} {name}")
                continue
            steps = ([] if fresh else [["youtube.py", SLUG, "--books", code]]) + [["review_video.py", code]]
            for step in steps:
                log(f"{name}: {step[0]}")
                r = subprocess.run([sys.executable, str(ROOT / step[0]), *step[1:]], cwd=ROOT.parent, capture_output=True,
                                   text=True, encoding="utf-8", errors="replace", env={**os.environ, "PYTHONIOENCODING": "utf-8"})
                if r.returncode:
                    problems.append(f"{name}: {step[0]} failed: {(r.stderr or r.stdout).strip()[-500:]}")
                    break
            else:
                log(f"{name}: on the review site")
    except (Exception, SystemExit) as e:   # no network, say: the next run tries again
        problems.append(f"run stopped: {type(e).__name__}: {e}")
    finally:
        if not dry:
            LOCK.unlink(missing_ok=True)
    for p in problems:
        log("PROBLEM " + p)
    if not dry:
        STATE.write_text(json.dumps({"ran": time.strftime("%Y-%m-%d %H:%M"), "problems": problems}, indent=1), encoding="utf-8")
    return 1 if problems else 0


def key(title: str) -> str:
    """A video or book title without its Audiobook/Readalong ending, for matching."""
    title = re.sub(r"\s*(?:-\s*)?\(?(?:BSB (?:Audiobook|Audio(?: Bible)?)|Berean Standard Audio Bible|audiobook|audiolibro)"
                   r"(?:\s*(?:&|and)\s*read-?along)?\)?\s*$", "", re.sub(r"\s+", " ", title), flags=re.I)
    return channel_videos.norm(title)


def waiting(approved: list[dict], links: list[dict], channels: dict) -> list[dict]:
    """[{title, name, missing: [site]}]. approved: videos on the review site. links: videos already published on BFG,
    with the sites linked there. channels: {site: titles posted, or None when the channel could not be read}."""
    out = []
    for v in approved + links:
        missing = [s for s, titles in channels.items() if s not in v.get("sites", ())
                   and (titles is None or key(v["title"]) not in {key(t) for t in titles})]
        out.append({**v, "missing": missing})
    return out


def published() -> list[dict]:
    """Videos approved, published on BFG (they have a download link) and off the review site."""
    out = [{"title": BOOKS[c]["name"], "name": c, "sites": set(s)} for c, s in bible_links().items() if "Download" in s]
    for p in sorted(channel_videos.BOOKS.glob("*/book.yaml")):
        b = (yaml.safe_load(p.read_text(encoding="utf-8")) or [{}])[0]
        names = {s["name"] for m in b.get("mediaTypes") or [] if m.get("type") == "audiobook" for s in m.get("sources") or []}
        if any(n.startswith("Download video") for n in names):
            out.append({"title": b["title"], "name": p.parent.name, "sites": names})
    return out


def uploads() -> None:
    db, kinds = rows()
    videos = [r for r in db if r["slug"] == "video"]
    channels = {}
    for site, get in channel_videos.SITES:
        try:
            channels[site] = [t for t, _ in get()] or None
        except OSError as e:
            channels[site] = None
            print(f"NOTE: {site} could not be read ({e}), so its uploads are not checked this time")
    approved = [{"title": r["title"], "name": r["id"][6:], "hash": r["hash"], "site": True} for r in videos if kinds.get(r["id"]) == {"approve"}]
    todo = waiting(approved, published(), channels)
    print("UPLOAD:")
    for v in (v for v in todo if v["missing"]):
        print(f"- {v['title']}: {' and '.join(s + (' (not checked)' if channels[s] is None else '') for s in v['missing'])}")
        folder = ROOT / "out" / (f"{SLUG}-{v['name']}" if v["name"] in BOOKS else v["name"]) / "youtube"
        print(f"  folder: {folder}")
        if v.get("hash") and v["hash"] not in {hashlib.md5(p.read_bytes()).hexdigest()[:10] for p in folder.glob("*Audiobook & Readalong*.mp4")}:
            print("  WARNING: the file in this folder is not the approved version; don't upload it")
    if not any(v["missing"] for v in todo):
        print("- none")
    for v in todo:
        if v.get("site") and not v["missing"]:
            print(f"POSTED ON BOTH, NOT LINKED YET: {v['title']}")
    for r in videos:
        k = kinds.get(r["id"], set())
        if k != {"approve"}:
            print(f"{'PROBLEM REPORTED' if 'problem' in k else 'TO WATCH'}: {r['title']}")
    st = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}
    print(f"BUILDER: last ran {st.get('ran', 'never')}")
    for p in st.get("problems", []):
        print(f"BUILDER PROBLEM: {p}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--build", action="store_true")
    ap.add_argument("--uploads", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    if a.build:
        return build(a.dry_run)
    if a.uploads:
        uploads()
        return 0
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
