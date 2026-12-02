"""Nightly audiobook run: spend tonight's share of the ElevenLabs allowance on the queue.

    python audiobooks/nightly.py            # what a scheduled task runs
    python audiobooks/nightly.py --dry-run  # say what it would do

Tonight's budget = (characters left this month - 5% reserve) / nights until the reset, so
the month's allowance is used evenly and never overrun. Books are taken from queue.yaml in
order, skipping any not marked `audioReady: true` in its book.yaml (or still hidden); a book
that finishes is checked, built, and added to READY.md for listening.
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
from ab import sources, tts  # noqa: E402

RESERVE = 0.05
MIN_NIGHT = 2_000
PREP_INCOMPLETE = 3                              # make_audiobook.py's exit code when prep is unfinished
RATIO_FILE = ROOT / "credits_per_char.json"   # measured each night; ElevenLabs bills credits, not chars


def credits_per_char() -> float:
    try:
        return json.loads(RATIO_FILE.read_text(encoding="utf-8"))["ratio"]
    except (OSError, ValueError, KeyError):
        return 0.5                               # cautious until a night has been measured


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
    voice = book.get("voice")
    cmd = [sys.executable, str(ROOT / "make_audiobook.py"), slug, "--engine", engine, *extra]
    if voice:
        cmd += ["--voice", voice]
    r = subprocess.run(cmd, cwd=REPO, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode == PREP_INCOMPLETE:
        log(f"{slug}: narration prep not finished (Claude limit?); nothing recorded, same book next run")
    elif r.returncode:
        problem(f"{slug}: make_audiobook {' '.join(extra)} failed\n  {r.stderr.strip()[-600:]}")
    return r.returncode


def status(slug: str) -> dict:
    f = ROOT / "work" / slug / "status.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--budget", type=int, help="characters to spend now instead of tonight's share")
    a = ap.parse_args()
    lock = ROOT / "work" / "_nightly.lock"
    if lock.exists() and not a.dry_run:
        pid = lock.read_text().strip()
        alive = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True).stdout
        if pid and pid in alive:
            log(f"another run (pid {pid}) is still going; stopping")
            return
    if not a.dry_run:
        lock.write_text(str(__import__("os").getpid()))
    try:
        night(a)
    finally:
        if not a.dry_run:
            lock.unlink(missing_ok=True)


def night(a) -> None:
    q = yaml.safe_load((ROOT / "queue.yaml").read_text(encoding="utf-8"))
    defaults, books = q.get("defaults", {}), q["books"]

    el = tts.ElevenLabs(defaults.get("voice") or "unused")
    acct = el.remaining()
    left = acct["limit"] - acct["used"]
    nights = max(1, round(((acct["reset_unix"] or time.time() + 30 * 86400) - time.time()) / 86400))
    ratio = credits_per_char()
    budget = int((left - RESERVE * acct["limit"]) / nights / ratio)
    if a.budget:
        budget = min(a.budget, int((left - RESERVE * acct["limit"]) / ratio))
    log(f"ElevenLabs: {left:,} of {acct['limit']:,} credits left, {nights} nights to reset; "
        f"this run {budget:,} chars at {ratio:.2f} credits/char")
    if budget < MIN_NIGHT:
        log("budget too small tonight; stopping")
        return

    try:
        run(books, defaults, budget, a.dry_run)
    finally:
        if not a.dry_run:
            measure(el, acct["used"])


def measure(el, used_before: int) -> None:
    """Record tonight's credits per character so tomorrow's budget is right."""
    made = sum(json.loads(l)["chars"] for l in tts_log_lines())
    spent = el.remaining()["used"] - used_before
    if made > 5_000 and spent > 0:
        ratio = round(spent / made, 3)
        RATIO_FILE.write_text(json.dumps({"ratio": ratio, "measured": time.strftime("%Y-%m-%d")}), encoding="utf-8")
        log(f"measured {spent:,} credits for {made:,} new chars = {ratio} credits/char")


def tts_log_lines() -> list[str]:
    f = ROOT / "work" / "_night_chars.jsonl"
    lines = f.read_text(encoding="utf-8").splitlines() if f.exists() else []
    f.unlink(missing_ok=True)
    return lines


def not_ready(slug: str) -> str:
    """Why a queued book may not be recorded yet ("" when it may). Only books marked
    `audioReady: true` in book.yaml are recorded (Michael marks his own; Courtney's come
    from his release's site.json), and never a book still hidden on the site."""
    try:
        meta = sources.book_yaml(slug)
    except OSError:
        return "no book.yaml"
    if meta.get("audioReady") is not True:
        return "not marked audioReady in book.yaml"
    if meta.get("hidden"):
        return "hidden on the site"
    return ""


def run(books: list, defaults: dict, budget: int, dry_run: bool) -> None:
    (ROOT / "work" / "_night_chars.jsonl").unlink(missing_ok=True)
    ready_file = ROOT / "READY.md"
    ready = ready_file.read_text(encoding="utf-8") if ready_file.exists() else ""
    for item in books:
        slug = item["slug"] if isinstance(item, dict) else item
        book = item if isinstance(item, dict) else {}
        if (ROOT / "out" / slug / "audio.json").exists() or f"**{slug}**" in ready:
            continue                                 # published, or built and waiting for a listen
        why = not_ready(slug)
        if why:
            log(f"{slug}: skipped, {why}")
            continue
        if dry_run:
            log(f"would work on {slug}")
            return
        voice = book.get("voice")
        if not voice:
            problem(f"{slug}: no voice chosen in queue.yaml; Michael picks each book's voice. Stopping.")
            return
        if make(slug, book, defaults, "--stage", "tts", "--max-chars", str(budget)):
            return
        st = status(slug)
        made = st.get("new_chars", 0)
        with (ROOT / "work" / "_night_chars.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps({"slug": slug, "chars": max(0, made)}) + "\n")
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
        budget -= max(0, made)                       # what this book took tonight
        if budget < MIN_NIGHT:
            return
    log("nothing left in the queue that is marked audioReady")


if __name__ == "__main__":
    main()
