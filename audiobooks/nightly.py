"""Nightly audiobook run: spend tonight's share of the ElevenLabs allowance on the queue.

    python audiobooks/nightly.py            # what a scheduled task runs
    python audiobooks/nightly.py --dry-run  # say what it would do

Tonight's budget = (characters left this month - 5% reserve) / nights until the reset, so
the month's allowance is used evenly and never overrun. Books are taken from queue.yaml in
order; a book that finishes is checked, built, and added to READY.md for listening.
Everything is resumable: audio is cached per paragraph, so a missed night loses nothing.
Writes PROBLEMS.md only when something fails.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent
sys.path.insert(0, str(ROOT))
from ab import tts  # noqa: E402

RESERVE = 0.05
MIN_NIGHT = 2_000


def log(msg: str) -> None:
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')}  {msg}"
    print(line, flush=True)
    with (ROOT / "nightly.log").open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def problem(msg: str) -> None:
    log("PROBLEM " + msg)
    with (ROOT / "PROBLEMS.md").open("a", encoding="utf-8") as f:
        f.write(f"- {time.strftime('%Y-%m-%d %H:%M')} {msg}\n")


def make(slug: str, book: dict, defaults: dict, *extra: str) -> int:
    engine = book.get("engine", defaults.get("engine", "elevenlabs"))
    voice = book.get("voice", defaults.get("voice"))
    cmd = [sys.executable, str(ROOT / "make_audiobook.py"), slug, "--engine", engine, *extra]
    if voice:
        cmd += ["--voice", voice]
    r = subprocess.run(cmd, cwd=REPO, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode:
        problem(f"{slug}: make_audiobook {' '.join(extra)} failed\n  {r.stderr.strip()[-600:]}")
    return r.returncode


def status(slug: str) -> dict:
    f = ROOT / "work" / slug / "status.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    q = yaml.safe_load((ROOT / "queue.yaml").read_text(encoding="utf-8"))
    defaults, books = q.get("defaults", {}), q["books"]

    el = tts.ElevenLabs(defaults.get("voice") or "unused")
    acct = el.remaining()
    left = acct["limit"] - acct["used"]
    nights = max(1, round(((acct["reset_unix"] or time.time() + 30 * 86400) - time.time()) / 86400))
    budget = int((left - RESERVE * acct["limit"]) / nights)
    log(f"ElevenLabs: {left:,} of {acct['limit']:,} chars left, {nights} nights to reset; tonight {budget:,}")
    if budget < MIN_NIGHT:
        log("budget too small tonight; stopping")
        return

    for item in books:
        slug = item["slug"] if isinstance(item, dict) else item
        book = item if isinstance(item, dict) else {}
        if (ROOT / "out" / slug / "audio.json").exists():
            continue
        if a.dry_run:
            log(f"would work on {slug}")
            return
        if make(slug, book, defaults, "--stage", "tts", "--max-chars", str(budget)):
            return
        st = status(slug)
        done_chars = st.get("chars", 0) - st.get("missing_chars", 0)
        log(f"{slug}: {done_chars:,} of {st.get('chars', 0):,} chars have audio")
        if st.get("missing_segments"):
            return                                   # budget spent; same book tomorrow
        if make(slug, book, defaults, "--stage", "check", "--fix") or make(slug, book, defaults, "--stage", "build"):
            return
        yt = subprocess.run([sys.executable, str(ROOT / "youtube.py"), slug], cwd=REPO, capture_output=True,
                            text=True, encoding="utf-8", errors="replace")
        if yt.returncode:
            problem(f"{slug}: youtube.py failed\n  {yt.stderr.strip()[-600:]}")
        with (ROOT / "READY.md").open("a", encoding="utf-8") as f:
            f.write(f"- {time.strftime('%Y-%m-%d')} **{slug}**: built in audiobooks/out/{slug}/; "
                    f"listen to chapter 1 and three random spots, then `python audiobooks/publish.py {slug}`; "
                    f"YouTube kit in out/{slug}/youtube/. "
                    f"Flagged segments: audiobooks/work/{slug}/check.json\n")
        log(f"{slug}: finished and added to READY.md")
        budget -= st.get("chars", 0)                 # approximate: what this book took tonight
        if budget < MIN_NIGHT:
            return
    log("queue is empty")


if __name__ == "__main__":
    main()
