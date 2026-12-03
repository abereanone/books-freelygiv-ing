"""Narration prep: a careful reader's pass over the print text before it goes to the voice.

ElevenLabs reads exactly what it is given and sees no formatting. A paragraph written for the
eye (parenthetical asides, italics for stress, symbols, a 90-word sentence) reads flat or
confusing aloud. This pass asks Claude to mark up each such paragraph for the ear, using
punctuation only: the author's words stay the same, in the same order.

Only paragraphs that need it go to the model (italics, a parenthetical aside, symbols, a very
long sentence); the rest pass through untouched. Every answer is checked word for word against
the original and thrown away if it changed the wording beyond the few spoken expansions allowed
(ALLOWED_EXTRA). Answers are cached in work/_prep/cache.json, so a paragraph is prepared once.

Runs on the print text, before speech.py (Scripture references, abbreviations, lexicon).
`claude -p` with the local login, like the translate-book pipeline: no API key.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import check
from .sources import I_CLOSE, I_OPEN

HERE = Path(__file__).resolve().parent
CACHE = HERE.parent / "work" / "_prep" / "cache.json"
VERSION = "prep-1"
MODEL = os.environ.get("PREP_MODEL", "claude-opus-5-5")
BATCH_CHARS = 6000

# Claude accounts for `claude -p`, tried in order: when one hits its usage limit, the next is used.
# Each is a Claude Code config folder holding its own sign-in. Add an account once with
#   $env:CLAUDE_CONFIG_DIR="$HOME\.claude-alt"; claude auth login
ACCOUNT_DIRS = [None] + [str(p) for p in sorted(Path.home().glob(".claude-alt*"))
                         if (p / ".credentials.json").exists()]
_account = [0]                                   # index into ACCOUNT_DIRS; moves on at a usage limit


class UsageLimit(RuntimeError):
    pass

# Words the prep may add: spoken forms of symbols and quotation cues. Nothing else may change.
ALLOWED_EXTRA = {"and", "section", "sections", "percent", "number", "quote", "unquote", "end", "of",
                 "compare", "that", "is", "for", "example", "namely", "et", "cetera", "versus", "the"}

SYSTEM = """You prepare book text for an audiobook narrator (an ElevenLabs text-to-speech voice).
The voice reads exactly what you give it and sees no formatting. Your job is to make each
paragraph read aloud the way a skilled human narrator would read it, using punctuation.

Hard rule: keep the author's words exactly, in the same order. Do not add, drop, reorder,
paraphrase, soften or "improve" any wording. You may only change punctuation, plus the few
spoken expansions listed below.

What to do:
1. Parenthetical asides: replace "( … )" with em dashes " — … — " (or commas when the aside
   is very short), so the voice pauses around it. Exception: leave Scripture references and
   their parentheses exactly as written, e.g. "(Rom 10:17)", "(Psalm 119:1–3)"; another tool
   spells those out.
2. Italics are marked ⟦like this⟧. Remove every ⟦ and ⟧. Then, by purpose:
   - Stress on a word or phrase: help the voice land it with punctuation only, e.g. a comma or
     an em dash just before it, or ending the clause on it; do not overdo it, and leave it
     alone when the sentence already stresses it naturally.
   - Titles of books, foreign words, a word mentioned as a word: no change.
   - A whole italic sentence or quotation: no change beyond removing the marks.
3. Very long sentences (over ~45 words): add commas, semicolons or em dashes at the natural
   breath points so the listener can follow. Do not split into new sentences with new words.
4. Symbols: "&" → "and", "§" → "section", "%" → "percent". Leave digits, dates and Scripture
   references alone.
5. Quotation inside a paragraph: keep the quotation marks; add a comma or colon before an
   opening quotation if the voice would otherwise run into it.
6. Leave everything else as it is. Many paragraphs need only the ⟦ ⟧ removed.

Answer with each paragraph as "@@<n>" on its own line, followed by the prepared paragraph.
Nothing else: no notes, no explanations."""

_ASIDE = re.compile(r"\((?![^)]*\d+:\d+)[^)]{3,}\)")   # a parenthetical that is not a Scripture reference
_SYMBOLS = re.compile(r"[&§%]")


def needs_prep(text: str, rich: str | None) -> bool:
    if rich and I_OPEN in rich:
        return True
    if _ASIDE.search(text) or _SYMBOLS.search(text):
        return True
    return any(len(s.split()) > 45 for s in re.split(r"(?<=[.!?])\s+", text))


def _key(src: str) -> str:
    return hashlib.sha1(f"{VERSION}|{MODEL}|{src}".encode("utf-8")).hexdigest()


def _load_cache() -> dict:
    return json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}


def _save_cache(cache: dict) -> None:
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    tmp = CACHE.with_suffix(".tmp")
    tmp.write_text(json.dumps(cache, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(CACHE)


def plain(src: str) -> str:
    return src.replace(I_OPEN, "").replace(I_CLOSE, "")


def words_ok(original: str, prepared: str) -> bool:
    """Same words in the same order; only ALLOWED_EXTRA words may be added."""
    a, b = check.words(plain(original)), check.words(prepared)
    i = 0
    for w in b:
        if i < len(a) and w == a[i]:
            i += 1
        elif w not in ALLOWED_EXTRA:
            return False
    return i == len(a) and I_OPEN not in prepared and I_CLOSE not in prepared


def _call(batch: list[str], lang: str) -> dict[int, str]:
    prompt = ("Language of the book: " + ("Spanish" if lang == "es" else "English") + ".\n\n"
              + "\n\n".join(f"@@{i + 1}\n{src}" for i, src in enumerate(batch)))
    text = ask(SYSTEM, prompt)
    out = {}
    for m in re.finditer(r"^@@(\d+)\s*\n(.*?)(?=^@@\d+\s*$|\Z)", text, re.S | re.M):
        out[int(m.group(1)) - 1] = m.group(2).strip()
    return out


def ask(system: str, prompt: str, model: str = MODEL) -> str:
    """One `claude -p` call with the local login; moves to the next account at a usage limit."""
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as f:
        f.write(system)
        sysfile = f.name
    acct = _account[0]
    env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDECODE", "CLAUDE_CODE_"))}
    if ACCOUNT_DIRS[acct]:
        env["CLAUDE_CONFIG_DIR"] = ACCOUNT_DIRS[acct]
    try:
        r = subprocess.run(
            ["claude", "-p", "--model", model, "--output-format", "json", "--no-session-persistence",
             "--system-prompt-file", sysfile, "--tools", "", "--setting-sources", "", "--disable-slash-commands"],
            input=prompt, capture_output=True, text=True, encoding="utf-8", cwd=tempfile.gettempdir(),
            timeout=900, shell=os.name == "nt", env=env)
    finally:
        os.unlink(sysfile)
    if r.returncode:
        try:
            j = json.loads(r.stdout)
            detail = f"{j.get('api_error')} {j.get('api_error_status')}: {j.get('result')}"
            limited = (j.get("api_error") in ("usage_limit_reached", "model_requires_usage_credits")
                       or j.get("api_error_status") in (401, 403, 429))   # limit, or signed out: next account
        except ValueError:
            detail, limited = r.stderr[:400] or r.stdout[:400], False
        if limited:
            if _account[0] == acct:                  # other threads may have moved on already
                _account[0] = acct + 1
            raise UsageLimit(f"account {ACCOUNT_DIRS[acct] or 'default'}: {detail}")
        raise RuntimeError(f"claude -p failed: {detail}")
    return json.loads(r.stdout).get("result", "")


def prepare(blocks: list[dict], lang: str, log=print, workers: int = 3) -> dict:
    """{source: prepared} for every block that needs prep. Cached; model calls only for new ones.
    A block is {"kind", "text", "rich"?}. Returns a dict keyed by the block's source string."""
    cache = _load_cache()
    srcs = []
    for b in blocks:
        if b["kind"] != "p":
            continue
        src = b.get("rich") or b["text"]
        if needs_prep(b["text"], b.get("rich")) and src not in srcs:
            srcs.append(src)
    todo = [s for s in srcs if _key(s) not in cache]
    if todo:
        batches, cur, size = [], [], 0
        for s in todo:
            if cur and size + len(s) > BATCH_CHARS:
                batches.append(cur)
                cur, size = [], 0
            cur.append(s)
            size += len(s)
        if cur:
            batches.append(cur)
        log(f"narration prep: {len(todo)} paragraphs in {len(batches)} model calls ({MODEL})")
        rejected = 0
        def run(batch):
            tries = 0
            while tries < 2:
                if _account[0] >= len(ACCOUNT_DIRS):
                    return batch, {}                 # every account is at its limit
                try:
                    return batch, _call(batch, lang)
                except UsageLimit as e:
                    more = _account[0] < len(ACCOUNT_DIRS)
                    log(f"  usage limit: {str(e)[:160]}" + ("; trying the next account" if more else
                        "; no other account signed in, prep stops"))
                except Exception as e:  # noqa: BLE001
                    tries += 1
                    log(f"  prep call failed (try {tries}): {str(e)[:200]}")
            return batch, {}

        with ThreadPoolExecutor(workers) as ex:
            for n, (batch, got) in enumerate(ex.map(run, batches), 1):
                for i, src in enumerate(batch):
                    out = got.get(i)
                    if out is None:
                        continue
                    ok = words_ok(src, out)
                    rejected += not ok
                    cache[_key(src)] = {"src": src, "out": out if ok else plain(src), "ok": ok,
                                        **({} if ok else {"rejected": out})}
                _save_cache(cache)
                log(f"  prep {n}/{len(batches)}")
        if rejected:
            log(f"  {rejected} prepared paragraphs changed the wording and were thrown away (printed text used)")
    done = {s: cache[_key(s)]["out"] for s in srcs if _key(s) in cache}
    prepare.missing = len(srcs) - len(done)          # paragraphs still waiting for prep
    return done


prepare.missing = 0


def report(blocks: list[dict], prepared: dict, path: Path) -> int:
    """work/SLUG/prep.md: each changed paragraph, as printed and as prepared."""
    cache = _load_cache()
    lines, n = ["# Narration prep: as printed → as the narrator gets it", ""], 0
    for b in blocks:
        src = b.get("rich") or b["text"]
        out = prepared.get(src)
        if out is None or out == plain(src):
            continue
        n += 1
        lines += [f"**Printed:** {src.replace(I_OPEN, '*').replace(I_CLOSE, '*')}", "",
                  f"**Read:** {out}", "", "---", ""]
    rejected = [v for v in cache.values() if not v.get("ok") and v["src"] in prepared]
    if rejected:
        lines += ["## Thrown away (changed the wording)", ""]
        for v in rejected:
            lines += [f"- {plain(v['src'])}", f"  - model: {v['rejected']}", ""]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return n
