"""Where every book stands for audio.

    python audiobooks/status.py

A book is recorded only when all three hold: book.yaml says `audio: ready` (the text is final;
Michael sets it for his books, Courtney's release for his), the book is in queue.yaml (Michael's
yes, and its place in line), and its queue entry names a voice (Michael's choice).
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from ab import sources  # noqa: E402


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    qtext = (ROOT / "queue.yaml").read_text(encoding="utf-8")
    q = yaml.safe_load(qtext)
    names = {n: f"{n}, {v.get('model', '').replace('eleven_', '')}" for n, v in (q.get("voices") or {}).items()}
    queue = [(i["slug"], i.get("voice")) if isinstance(i, dict) else (i, None) for i in q["books"]]
    qpos = {s: n for n, (s, _) in enumerate(queue, 1)}

    books = {}
    for d in sorted(sources.BOOKS.iterdir()):
        if (d / "book.yaml").exists():
            m = sources.book_yaml(d.name)
            books[d.name] = (m.get("audio") or "not-ready", bool(m.get("hidden")), m.get("title", d.name))

    def progress(slug: str) -> str:
        f = ROOT / "work" / slug / "status.json"
        if not f.exists():
            return "not started"
        s = json.loads(f.read_text(encoding="utf-8"))
        done = s.get("chars", 0) - s.get("missing_chars", 0)
        return f"{done / max(1, s.get('chars', 1)):.0%} recorded"

    groups = {k: [] for k in ("next", "novoice", "notext", "ask", "recorded", "published", "external")}
    for slug, voice in queue:
        state, hidden, title = books.get(slug, ("missing", False, slug))
        if state == "ready" and not hidden and voice:
            groups["next"].append(f"{qpos[slug]}. {title}  [{names.get(voice, voice)}]  {progress(slug)}")
        elif state == "ready" and not hidden:
            groups["novoice"].append(f"{qpos[slug]}. {title}")
        elif state in ("not-ready", "ready", "missing"):
            groups["notext"].append(f"{qpos[slug]}. {title}"
                                    + (" (hidden on the site)" if hidden else "") + (" (no book.yaml)" if state == "missing" else ""))
    for slug, (state, hidden, title) in books.items():
        if state == "ready" and slug not in qpos:
            groups["ask"].append(title)
        elif state in ("recorded", "published", "external"):
            groups[state].append(title)

    heads = {
        "next": "Next up (ready, queued, voice chosen): recorded in this order",
        "novoice": "Queued and ready, but no voice chosen: the nightly run stops here",
        "notext": "Queued, waiting for final text (audio: not-ready)",
        "ask": "Ready, waiting for your yes: add to queue.yaml with a voice",
        "recorded": "Recorded, waiting for your listen (READY.md)",
        "published": "Published on the site",
        "external": "Someone else's audiobook, linked",
    }
    for k, title in heads.items():
        if groups[k]:
            print(f"\n{title}:")
            for line in groups[k]:
                print(f"  {line}")
    rest = sum(1 for st, _, _ in books.values() if st == "not-ready")
    print(f"\nNot ready: {rest} books (audio: not-ready)")


if __name__ == "__main__":
    main()
