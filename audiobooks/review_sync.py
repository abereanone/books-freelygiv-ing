"""Keep the shared review site (review.freelygiv.ing, C:/code/audio-review) and APPROVED.md in step.

    python audiobooks/review_sync.py                    # both ways
    python audiobooks/review_sync.py --resolve psa-077  # Michael says a reported problem needs no fix
    python audiobooks/review_sync.py --resolve video/jas   # ... or this video
    python audiobooks/review_sync.py --local            # against the test database

- New and re-recorded chapters go to the site, once R2 really has that recording.
- A re-recorded chapter comes off APPROVED.md and goes back to "To hear".
- Approvals made on the site are added to APPROVED.md with the reviewer's name.
- Lines added to APPROVED.md by hand (Michael said so in chat, no name) are sent to the site.
- Videos sent with review_video.py: says which are approved and ready for YouTube.
- Open problems are listed in work/review-fixes.md: re-record those spots.
bible_add.py --upload runs this and pushes APPROVED.md. Run by hand, commit APPROVED.md afterwards.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import tempfile
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
SITE = ROOT.parents[1] / "audio-review"
APPROVED = ROOT / "APPROVED.md"
FIXES = ROOT / "work" / "review-fixes.md"
SLUG = "berean-standard-bible"
R2 = f"https://files.books.freelygiv.ing/{SLUG}/audio/"
BOOKS = json.loads((ROOT / "ab" / "bible_books.json").read_text(encoding="utf-8"))
EASTERN = ZoneInfo("America/New_York")
LINE = re.compile(r"^- (\d+)(?:-(\d+))?: (.+)$")


def wrangler(where: str, *args: str) -> str:
    r = subprocess.run(["node", "node_modules/wrangler/bin/wrangler.js", "d1", "execute", "audio-review", where, *args],
                       cwd=SITE, capture_output=True, text=True, encoding="utf-8")
    if r.returncode:
        raise SystemExit(f"review site database: {r.stdout[-800:]}{r.stderr[-800:]}")
    return r.stdout


def query(where: str, sql: str) -> list[dict]:
    out = wrangler(where, "--json", "--command", sql)
    return json.loads(out[out.index("["):])[0]["results"]


def execute(where: str, statements: list[str]) -> None:
    if not statements:
        return
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "sync.sql"
        f.write_text("\n".join(statements) + "\n", encoding="utf-8")
        wrangler(where, "--yes", "--file", str(f))


def q(v: object) -> str:
    return str(v) if isinstance(v, (int, float)) else "'" + str(v).replace("'", "''") + "'"


def on_r2(c: dict) -> bool:
    """R2's ETag is the file's md5; the hash is its first 10 characters."""
    req = urllib.request.Request(R2 + c["file"], method="HEAD", headers={"User-Agent": "bfg-review-sync"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.headers["ETag"].strip('"').startswith(c["hash"])
    except OSError:
        return False


class Approved:
    """APPROVED.md, one '- 77: 2026-12-26, Josh' line per chapter under '## Psalms (BSB)'."""

    def __init__(self, text: str):
        self.lines = text.rstrip("\n").split("\n")

    def _section(self, code: str) -> tuple[int, int] | None:
        head = f"## {BOOKS[code]['name']} (BSB)"
        if head not in self.lines:
            return None
        start = self.lines.index(head) + 1
        end = next((i for i in range(start, len(self.lines)) if self.lines[i].startswith("## ")), len(self.lines))
        return start, end

    def find(self, code: str, n: int) -> tuple[int, str] | None:
        s = self._section(code)
        for i in range(*s) if s else ():
            m = LINE.match(self.lines[i])
            if m and int(m[1]) <= n <= int(m[2] or m[1]):
                return i, m[3]
        return None

    def remove(self, code: str, n: int) -> None:
        hit = self.find(code, n)
        if not hit:
            return
        i, text = hit
        m = LINE.match(self.lines[i])
        a, b = int(m[1]), int(m[2] or m[1])   # a range such as "1-4: on YouTube" keeps its other chapters
        self.lines[i:i + 1] = [f"- {x if x == y else f'{x}-{y}'}: {text}" for x, y in ((a, n - 1), (n + 1, b)) if x <= y]

    def add(self, code: str, n: int, text: str) -> None:
        if not self._section(code):
            self.lines += ["", f"## {BOOKS[code]['name']} (BSB)"]
        start, end = self._section(code)
        at = start
        for i in range(start, end):
            m = LINE.match(self.lines[i])
            if m and int(m[1]) < n:
                at = i + 1
        self.lines.insert(at, f"- {n}: {text}")

    def text(self) -> str:
        return "\n".join(self.lines) + "\n"


def plan(manifest: list[dict], db: list[dict], reviews: list[dict], approved: Approved, live) -> tuple[list[str], list[str], list[str]]:
    """Edits `approved` and returns (SQL for the site, fix-list lines, what happened)."""
    sql, fixes, log = [], [], []
    have = {c["id"]: c for c in db}
    changed = [c for c in manifest if have.get(c["id"], {}).get("hash") != c["hash"]]
    with ThreadPoolExecutor(12) as pool:
        waiting = {c["id"] for c, ok in zip(changed, pool.map(live, changed)) if not ok}
    for c in manifest:
        code, n, old = c["code"], c["number"], have.get(c["id"])
        if c["id"] in waiting:
            log.append(f"{c['title']}: not on R2 yet, so not sent")
            continue
        if old is None or old["hash"] != c["hash"]:
            if old:
                approved.remove(code, n)
                log.append(f"{c['title']}: new recording, back to To hear")
            sql.append("INSERT INTO chapters (id, slug, book, title, url, ord, duration, hash) VALUES ("
                       + ", ".join(q(v) for v in (c["id"], SLUG, BOOKS[code]["name"], c["title"], f"{R2}{c['file']}?v={c['hash']}", c["n"], c["duration"], c["hash"]))
                       + ") ON CONFLICT (id) DO UPDATE SET title = excluded.title, url = excluded.url, ord = excluded.ord, duration = excluded.duration, hash = excluded.hash;")
        elif old["ord"] != c["n"]:
            sql.append(f"UPDATE chapters SET ord = {c['n']} WHERE id = {q(c['id'])};")
        mine = [r for r in reviews if r["chapter"] == c["id"] and r["hash"] == c["hash"]]
        problems = [r for r in mine if r["kind"] == "problem"]
        approvals = [r for r in mine if r["kind"] == "approve"]
        line = approved.find(code, n)
        if problems:
            for r in problems:
                fixes.append(f"- {c['title']} ({c['file']}) at {int(r['at'] // 60)}:{int(r['at'] % 60):02d}: {' '.join(r['note'].split())} ({r['name']})")
            if line:
                approved.remove(code, n)
                log.append(f"{c['title']}: off the approved list, a problem was reported (--resolve {c['file'][:-4]} if it needs no fix)")
        elif approvals and not line:
            r = approvals[0]
            day = datetime.fromisoformat(r["created"].replace("Z", "+00:00")).astimezone(EASTERN).date()
            approved.add(code, n, f"{day}, {r['name']}")
            log.append(f"{c['title']}: approved by {r['name']}")
        elif line and not approvals:
            if re.search(r", [A-Za-z]+$", line[1]):   # came from the site, and was undone there
                approved.remove(code, n)
                log.append(f"{c['title']}: approval taken back on the site")
            else:
                day = re.match(r"\d{4}-\d\d-\d\d", line[1])
                when = f"{day[0]}T17:00:00.000Z" if day else datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
                sql.append("INSERT INTO reviews (chapter, hash, name, kind, source, created) VALUES ("
                           + ", ".join(q(v) for v in (c["id"], c["hash"], "Michael", "approve", "list", when)) + ");")
    return sql, fixes, log


def videos(db: list[dict], reviews: list[dict]) -> tuple[list[str], list[str]]:
    """(fix-list lines, approved videos)."""
    fixes, ready = [], []
    for v in (c for c in db if c["slug"] == "video"):
        mine = [r for r in reviews if r["chapter"] == v["id"] and r["hash"] == v["hash"]]
        problems = [r for r in mine if r["kind"] == "problem"]
        for r in problems:
            fixes.append(f"- Video: {v['title']} ({v['id']}) at {int(r['at'] // 60)}:{int(r['at'] % 60):02d}: {' '.join(r['note'].split())} ({r['name']})")
        if mine and not problems:
            ready.append(f"Video ready for YouTube: {v['title']}, approved by {mine[0]['name']} (after posting: review_video.py --publish {v['id'][6:]})")
    return fixes, ready


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--local", action="store_true")
    ap.add_argument("--resolve", metavar="psa-077", help="close this chapter's open problems without a fix")
    a = ap.parse_args()
    where = "--local" if a.local else "--remote"
    if a.resolve:
        if not re.fullmatch(r"[a-z0-9]+-\d{3}|video/[a-z0-9-]+", a.resolve):
            raise SystemExit("give the chapter as psa-077, or video/jas")
        cid = q(a.resolve if a.resolve.startswith("video/") else f"{SLUG}/{a.resolve}")
        execute(where, [f"UPDATE reviews SET resolved = 1 WHERE kind = 'problem' AND chapter = {cid} AND hash = (SELECT hash FROM chapters WHERE id = {cid});"])
    manifest = json.loads((ROOT.parent / "data" / "src" / "books" / SLUG / "audio.json").read_text(encoding="utf-8"))["chapters"]
    for c in manifest:
        code, n = c["file"][:-4].split("-")
        c.update(id=f"{SLUG}/{c['file'][:-4]}", code=code, number=int(n))
    approved = Approved(APPROVED.read_text(encoding="utf-8"))
    before = approved.text()
    db = query(where, "SELECT id, slug, title, hash, ord FROM chapters")
    reviews = query(where, "SELECT chapter, hash, name, kind, at, note, created FROM reviews WHERE resolved = 0 ORDER BY id")
    sql, fixes, log = plan(manifest, db, reviews, approved, on_r2)
    execute(where, sql)
    video_fixes, ready = videos(db, reviews)
    fixes += video_fixes
    if approved.text() != before:
        APPROVED.write_text(approved.text(), encoding="utf-8", newline="\n")
    FIXES.parent.mkdir(exist_ok=True)
    FIXES.write_text("# Problems reported on the review site\n\n" + ("\n".join(fixes) or "None open.") + "\n", encoding="utf-8", newline="\n")
    print("\n".join(log + fixes + ready) or "nothing new")
    print(f"{len(sql)} changes sent to the site; {len(fixes)} open problems (audiobooks/work/review-fixes.md)")


if __name__ == "__main__":
    main()
