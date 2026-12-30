"""Add recorded Bible books to the published Bible audiobook.

    python audiobooks/bible_add.py jon            # merge out/berean-standard-bible-jon/ into the Bible
    python audiobooks/bible_add.py jon --upload   # ... send those MP3s to R2, and push audio.json

A book recorded with `make_audiobook.py berean-standard-bible --books jon` is built in its own folder
so the published set is never overwritten. This copies its chapter MP3s into out/berean-standard-bible/
and merges their chapters into data/src/books/berean-standard-bible/audio.json in canonical order (the
site's Bible player picks book, then chapter). The M4B is left as it is.
--upload also commits audio.json and APPROVED.md, nothing else, and pushes them (Michael, 2026-12-30): the review
site takes each chapter's text from the live site. It does the same with the confession site's audioHashes.json, which
is all that site needs to play a new chapter or book. It stops, says NOT PUSHED and exits 1 when another session's
unpushed commits are in the way; once that is settled, run the same command again.
"""
from __future__ import annotations

import argparse
import filecmp
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import review_sync  # noqa: E402
from ab import sources  # noqa: E402

SLUG = "berean-standard-bible"
ORDER = list(json.loads((ROOT / "ab" / "bible_books.json").read_text(encoding="utf-8")))


PUSHED = [f"data/src/books/{SLUG}/audio.json", "audiobooks/APPROVED.md"]
CONFESSION = ROOT.parents[1] / "confession"   # its Bible pages play these MP3s, by hash
CONFESSION_PUSHED = ["apps/web/src/lib/bible/audioHashes.json"]


def recordings(text: str) -> dict[str, str]:
    """{"ezk-001.mp3": hash} from audio.json, or from the confession site's {"ezk": [hash, ...]}."""
    data = json.loads(text)
    if "chapters" in data:
        return {c["file"]: c["hash"] for c in data["chapters"]}
    return {f"{book}-{n:03d}.mp3": h for book, hashes in data.items() for n, h in enumerate(hashes, 1) if h}


def publish(repo: Path, paths: list[str], message: str, on_r2=review_sync.on_r2) -> str | None:
    """Commit and push `paths` only; the first is the list of recordings. Returns why it stopped, or None."""
    name = Path(paths[0]).name

    def git(*args: str) -> str:
        r = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, encoding="utf-8",
                           env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
        if r.returncode:
            raise RuntimeError(f"git {args[0]} failed: {(r.stderr or r.stdout).strip()}")
        return r.stdout

    try:
        branch = git("branch", "--show-current").strip()
        if branch != "main":
            return f"the repo is on '{branch}', not main"
        git("fetch", "--quiet", "origin", "main")
        if git("rev-list", "HEAD..origin/main").strip():
            return "GitHub has commits this folder does not have"
        others = [c for c in git("rev-list", "origin/main..HEAD").split()
                  if set(git("show", "--first-parent", "--format=", "--name-only", c).split("\n")) - {"", *paths}]
        if others:
            return "another session's unpushed commits would go too:\n" + "\n".join(
                "  " + git("log", "-1", "--format=%h %s", c).strip() for c in others)
        # The list may also hold chapters an earlier run left uncommitted: fine, if none is lost and all are on R2
        live = recordings(git("show", f"origin/main:{paths[0]}"))
        now = recordings((repo / paths[0]).read_text(encoding="utf-8"))
        if lost := sorted(live.keys() - now.keys()):
            return f"{name} would drop published chapters: {', '.join(lost)}"
        if missing := [f for f, h in now.items() if live.get(f) != h and not on_r2({"file": f, "hash": h})]:
            return f"these recordings are not on R2: {', '.join(missing)}\nsend them first: node audiobooks/upload-audio.mjs {SLUG} {' '.join(missing)}"
        if git("status", "--porcelain", "--", *paths).strip():
            git("commit", "--quiet", "-m", message, "--", *paths)   # by path: anything else staged stays staged
        if not git("rev-list", "origin/main..HEAD").strip():
            print(f"{name} is already on GitHub: nothing to push")
            return None
        git("push", "--quiet", "origin", "main")
    except RuntimeError as e:
        return str(e)
    print(f"{name} pushed: live once Cloudflare has built the site")
    return None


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
    app = CONFESSION / "scripts" / "sync-audio-hashes.mjs"
    if app.exists():
        subprocess.run(["node", str(app)], check=True)
    if a.upload:
        if changed:
            subprocess.run(["node", str(ROOT / "upload-audio.mjs"), SLUG, *changed], check=True, cwd=ROOT.parent)
        else:
            print("no MP3 changed: nothing to upload")
        # The review site (review.freelygiv.ing) lists the new recordings. The audio is up either way, so a failure only warns.
        if subprocess.run([sys.executable, str(ROOT / "review_sync.py")]).returncode:
            print("WARNING: the review site was not updated; run python audiobooks/review_sync.py")
        names = ", ".join(review_sync.BOOKS[b]["name"] for b in dict.fromkeys(c["file"].split("-")[0] for c in new))
        stopped = []
        if why := publish(ROOT.parent, PUSHED, f"BSB audio: {names}"):
            stopped.append(f"NOT PUSHED, so the review site has no text for new chapters: {why}")
        if app.exists() and (why := publish(CONFESSION, CONFESSION_PUSHED, f"Bible audio: {names}")):
            stopped.append(f"NOT PUSHED, so the confession site does not have the new recordings: {why}")
        if stopped:
            sys.exit("\n".join(stopped))


if __name__ == "__main__":
    main()
