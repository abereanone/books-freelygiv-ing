"""Character voices for the Bible: who says each quotation, and which voice reads it.

A chapter is cut at its quotation marks into narration and quotation runs. Claude (claude -p,
the local login, like prep.py) names the speaker of each quotation and picks a role; known
characters always get the same role (CHARACTERS), so Peter is Peter in Mark, Acts and 1 Peter.
The role becomes a voice preset through books/SLUG.yaml `cast: voices:`; a role with no voice
yet, or a quotation that is not speech (a name, a word, an inscription), stays with the narrator.

Quotations inside a quotation stay with the outer speaker, as a human reader would do it.
Answers are cached by chapter text in work/_cast/cache.json. work/SLUG/cast.md lists every
quotation with its speaker and voice; `cast: override: {jon-1-q3: narrator}` fixes one.

Casting decisions are in bible-voices.html (Michael, 2026-12-03).
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from . import prep

CACHE = Path(__file__).resolve().parent.parent / "work" / "_cast" / "cache.json"
VERSION = "cast-1"
OPEN, CLOSE = "“", "”"

ROLES = {
    "narrator": "not a character speaking: a name or word mentioned, a title, an inscription, or the narrator",
    "god": "God, the LORD, Yahweh, the voice from heaven, the Holy Spirit speaking",
    "jesus": "Jesus (also the risen Lord in Acts and Revelation)",
    "peter": "Simon Peter", "paul": "Paul (also as Saul of Tarsus in Acts)", "john": "John the apostle",
    "moses": "Moses", "david": "David", "angel": "any angel, the angel of the LORD, Gabriel, the living creatures",
    "satan": "Satan, the devil, the serpent, demons and unclean spirits",
    "man-young": "a young man or boy", "man-middle": "a grown man in his prime",
    "man-old": "an old man, an elder, a captain or master", "woman-young": "a young woman or girl",
    "woman-older": "a mature or old woman", "ruler": "a male king, ruler, governor, Pharaoh, high priest or official (a queen is a woman role)",
    "crowd": "a group speaking together: sailors, people, crowds, Pharisees as a body, elders, multitudes",
    "mocker": "a single scoffer, fool or wicked man speaking in scorn (\"There is no God\", \"Aha, aha!\")",
    "crowd-women": "a group of women speaking together: the women of a town, daughters, two women at once",
    # Main characters with a voice of their own (Michael 2026-12-04)
    "amos": "Amos the prophet", "hosea": "Hosea the prophet", "boaz": "Boaz", "esther": "Queen Esther",
    "mordecai": "Mordecai", "haman": "Haman",
}

# Fixed roles (bible-voices.html): the same character always gets the same voice.
CHARACTERS = {
    "god": "god", "the lord": "god", "yahweh": "god", "lord": "god", "the lord god": "god",
    "jesus": "jesus", "peter": "peter", "simon peter": "peter", "paul": "paul", "saul of tarsus": "paul",
    "john": "john", "moses": "moses", "david": "david", "satan": "satan", "the devil": "satan",
    "the serpent": "satan", "abraham": "man-old", "abram": "man-old", "jacob": "man-middle", "israel": "man-middle",
    "joseph": "man-young", "joshua": "man-middle", "samuel": "man-old", "king saul": "ruler",
    "solomon": "man-middle", "elijah": "man-old", "elisha": "man-middle", "job": "man-middle",
    "eliphaz": "man-old", "bildad": "ruler", "zophar": "man-old", "elihu": "man-young", "daniel": "man-young",
    "james": "man-middle", "jude": "man-young", "nehemiah": "man-middle", "ezra": "man-old",
    "jonah": "man-middle", "boaz": "boaz", "amos": "amos", "hosea": "hosea",
    "esther": "esther", "queen esther": "esther", "mordecai": "mordecai", "haman": "haman", "ruth": "woman-young", "naomi": "woman-older",
}

SYSTEM = """You cast a dramatized Bible audiobook. Each quotation in the chapter is marked
[Q<n>]…[/Q<n>]. For every quotation, say who speaks it and which voice role reads it.

Roles:
""" + "\n".join(f"- {k}: {v}" for k, v in ROLES.items()) + """

Rules:
- Use the speaker's plain name ("Jonah", "the captain", "the sailors", "the king of Nineveh").
- Some characters always have the same role: Abraham man-old, Jacob man-middle, Joseph man-young,
  Jonah man-middle, Boaz boaz, Amos amos, Hosea hosea, Esther esther, Ruth woman-young, Naomi woman-older, Solomon man-middle.
- Saul the king of Israel is "King Saul" (ruler); Saul of Tarsus is "Paul".
- A quotation that is not someone speaking (a name given, a word, a title, a sign) is "narrator".
- A prayer is spoken by the one praying. A decree or letter read out is spoken by its author.
- Several people speaking together, or "they said", is crowd unless one person is meant;
  only women speaking together is crowd-women.

Answer one line per quotation, nothing else:
Q<n> | speaker | role"""


def split(text: str) -> list[dict]:
    """Narration and quotation runs, in order. Quote marks of the outer quotation are dropped."""
    runs, cur, depth = [], "", 0
    for c in text:
        if c == OPEN:
            depth += 1
            if depth == 1:
                if cur.strip():
                    runs.append({"text": cur.strip(), "q": False})
                cur = ""
                continue
        elif c == CLOSE and depth:
            depth -= 1
            if depth == 0:
                if cur.strip():
                    runs.append({"text": cur.strip(), "q": True})
                cur = ""
                continue
        cur += c
    if cur.strip():
        runs.append({"text": cur.strip(), "q": depth > 0})
    split.unbalanced = depth
    return runs


split.unbalanced = 0


def _load() -> dict:
    return json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}


def _save(cache: dict) -> None:
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    tmp = CACHE.with_suffix(".tmp")
    tmp.write_text(json.dumps(cache, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(CACHE)


def tag(name: str, text: str, log=print) -> list[dict]:
    """[{speaker, role}] for each quotation of one chapter. Cached by chapter text."""
    runs = split(text)
    quotes = [r for r in runs if r["q"]]
    if not quotes:
        return []
    key = hashlib.sha1(f"{VERSION}|{prep.MODEL}|{text}".encode("utf-8")).hexdigest()
    cache = _load()
    if key not in cache:
        marked, n = [], 0
        for r in runs:
            if r["q"]:
                n += 1
                marked.append(f"[Q{n}]{r['text']}[/Q{n}]")
            else:
                marked.append(r["text"])
        got = {}
        for _ in range(2):
            while True:                              # at a usage limit, the next signed-in account
                if prep._account[0] >= len(prep.ACCOUNT_DIRS):
                    raise SystemExit("cast: every Claude account is at its usage limit; try again later")
                try:
                    answer = prep.ask(SYSTEM, f"{name}\n\n" + " ".join(marked))
                    break
                except prep.UsageLimit as e:
                    log(f"  cast: {str(e)[:120]}; trying the next account")
            got = {int(m.group(1)): (m.group(2).strip(), m.group(3).strip().lower())
                   for m in re.finditer(r"^\s*Q(\d+)\s*\|\s*(.+?)\s*\|\s*([\w-]+)\s*$", answer, re.M)}
            if len(got) == len(quotes):
                break
            log(f"  cast {name}: {len(got)} of {len(quotes)} quotations answered, asking again")
        cache[key] = {"name": name, "quotes": [{"speaker": got.get(i, ("?", "narrator"))[0],
                                                "role": got.get(i, ("?", "narrator"))[1]}
                                               for i in range(1, len(quotes) + 1)]}
        _save(cache)
    return cache[key]["quotes"]


def runs_for(code: str, chapter: int, name: str, text: str, cfg: dict, log=print) -> tuple[list, list]:
    """Runs with a voice preset (None = narrator), and report lines for cast.md."""
    voices, override = cfg.get("voices") or {}, cfg.get("override") or {}
    runs = split(text)
    if split.unbalanced:
        log(f"  cast {name}: a quotation is never closed; check cast.md")
    tags = tag(name, text, log)
    report, qi = [], 0
    for r in runs:
        r["voice"] = None
        if not r["q"]:
            continue
        t = tags[qi]
        qi += 1
        qid = f"{code}-{chapter}-q{qi}"
        role = override.get(qid) or CHARACTERS.get(t["speaker"].lower()) or t["role"]
        if role not in ROLES:
            role = "narrator"
        r["voice"] = voices.get(role) if role != "narrator" else None
        r.update(speaker=t["speaker"], role=role, qid=qid)
        shown = r["voice"] or ("narrator" if role == "narrator" else f"narrator (no {role} voice yet)")
        note = (cfg.get("notes") or {}).get(qid, "")
        report.append(f"- **{qid}** {t['speaker']} → {role} → `{shown}`{' ' + ' '.join(note if isinstance(note, list) else [note]) if note else ''}: {r['text'][:110]}")
    return runs, report
