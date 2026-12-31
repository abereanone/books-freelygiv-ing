"""Make one book's audiobook.

    python audiobooks/make_audiobook.py SLUG                   # text, tts, check, build (Kokoro)
    python audiobooks/make_audiobook.py SLUG --stage text      # just the spoken script, and the cost
    python audiobooks/make_audiobook.py SLUG --engine elevenlabs --voice VOICE_ID
    python audiobooks/make_audiobook.py SLUG --chapters 1-3    # a sample: only these chapters
    python audiobooks/make_audiobook.py SLUG --stage check --fix   # re-generate flagged segments (ElevenLabs)

Writes:
  work/SLUG/script.txt     the exact words the narrator reads, chapter by chapter (read this first)
  work/SLUG/segments.json  the same, as segments with their cached WAVs
  work/SLUG/check.json     segments Whisper flagged
  out/SLUG/                chapter MP3s, SLUG.m4b, audio.json (the site's manifest), timeline.json
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from ab import prep, assemble, cast, check, sources, speech, tts  # noqa: E402

MONTHLY_CHARS = 2_500_000  # Pro: 610k credits a month at ~0.24 credits per char (measured on Psalm 119, 2026-12-02)
CHARS_PER_HOUR = 49_000   # measured: Psalm 119 in Elder Gravel, 392,917 chars = 8.07 h (2026-12-02)
SEGMENT_LIMIT = 1800
PREP_INCOMPLETE = 3       # exit code: narration prep unfinished (e.g. Claude usage limit), nothing recorded
WORDS = {"en": ("By", "End of"), "es": ("Por", "Fin de")}


def parse_range(s: str | None, n: int) -> set:
    if not s:
        return set(range(n))
    out = set()
    for part in s.split(","):
        a, _, b = part.partition("-")
        out |= set(range(int(a) - 1, int(b or a)))
    return out


def cast_segments(ci: int, bi: int, ch: dict, text: str, cfg: dict, lang: str) -> list:
    """One Bible paragraph cut into narration and quotation runs, each with its own voice (ab/cast.py)."""
    runs, report = cast.runs_for(ch["book"], ch["chapter"], ch["title"], text, cfg)
    cast_segments.report += [f"\n## {ch['title']}\n"] + report
    segs = []
    for ri, r in enumerate(runs):
        t = speech.spoken(r["text"], "p", lang)
        if not t or not any(c.isalnum() for c in t):
            continue
        # v3 delivery note, e.g. "[bitter, angry]", or a list: one note per sentence, in order (a single note
        # fades over a long speech). Added after speech.spoken, which would read the brackets aloud.
        note = (cfg.get("notes") or {}).get(r.get("qid", ""))
        if r.get("qid") in (cfg.get("exclaim") or []):   # shouted: every sentence ends "!" (audio only)
            t = re.sub(r"[.?]+(?=\s|$)|,$", "!", t)
        if note and r.get("voice"):
            if isinstance(note, list):
                sents = re.split(r"(?<=[.!?])\s+", t)
                t = " ".join(f"{note[i]} {s}" if i < len(note) else s for i, s in enumerate(sents))
            else:
                t = f"{note} {t}"
        pieces = speech.split_long(t, SEGMENT_LIMIT)
        for pi, piece in enumerate(pieces):
            segs.append({"id": f"{ci + 1}.{bi + 1}.{ri + 1}.{pi + 1}", "chapter": ci, "kind": "p", "text": piece,
                         "voice": r["voice"], "speaker": r.get("speaker", ""), "cast": True,
                         "cont": not (ri == len(runs) - 1 and pi == len(pieces) - 1)})
    return segs


cast_segments.report = []


CHAPTER_LEXICON: dict = {}


def segments_for(book: dict, chapters: set, prepared: dict | None = None, cast_cfg: dict | None = None) -> list:
    segs = []
    chs = book["chapters"]
    for ci, ch in enumerate(chs):
        if ci not in chapters:
            continue
        blocks = list(ch["blocks"])
        bible = ch.get("book") is not None   # each Bible chapter stands alone: no book title, no "The end of"
        if ci == 0 and not bible:
            by, end = WORDS.get(book["lang"], WORDS["en"])
            opening = f"{book['title']}." + (f" {by} {book['author']}." if book["author"] else "")
            if blocks and blocks[0]["kind"] == "h" and blocks[0]["text"].rstrip(".") == book["title"]:
                blocks = blocks[1:]
            blocks.insert(0, {"kind": "h", "text": opening})
        if ci == len(chs) - 1 and not bible:
            blocks.append({"kind": "h", "text": f"{WORDS.get(book['lang'], WORDS['en'])[1]} {book['title']}."})
        # books/SLUG.yaml `chapter_lexicon: {psa-30: {Sheol: ...}}`: one chapter's own respellings (Psalm 30, 2026-12-22)
        base_lex = speech.LEXICON
        if bible:
            speech.LEXICON = speech.with_entries(base_lex, CHAPTER_LEXICON.get(f"{ch['book']}-{ch['chapter']}"))
        for bi, b in enumerate(blocks):
            # cast `books:` voices a whole book; `chapters: {psa: [2]}` only those chapters (Psalm 2, 2026-12-06)
            if bible and cast_cfg and b["kind"] == "p" and (ch["book"] in (cast_cfg.get("books") or [])
                                                          or ch["chapter"] in ((cast_cfg.get("chapters") or {}).get(ch["book"]) or [])):
                segs += cast_segments(ci, bi, ch, b["text"], cast_cfg, book["lang"])
                continue
            src = b.get("rich") or b["text"]
            text = speech.spoken((prepared or {}).get(src, b["text"]), b["kind"], book["lang"])
            if not text or not any(c.isalnum() for c in text):
                continue
            pieces = speech.split_long(text, SEGMENT_LIMIT)
            for pi, piece in enumerate(pieces):
                segs.append({"id": f"{ci + 1}.{bi + 1}.{pi + 1}", "chapter": ci, "kind": b["kind"],
                             "text": piece, "cont": pi < len(pieces) - 1})
            if b.get("gap"):
                segs[-1]["gap"] = b["gap"]
        speech.LEXICON = base_lex
    return segs


def write_script(book: dict, segs: list, path: Path) -> None:
    lines, cur = [], None
    for s in segs:
        if s["chapter"] != cur:
            cur = s["chapter"]
            lines.append(f"\n===== {cur + 1}. {book['chapters'][cur]['title']} =====\n")
        lines.append(("## " if s["kind"] == "h" else "") + s["text"])
    path.write_text("\n".join(lines).lstrip() + "\n", encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("slug")
    ap.add_argument("--engine", default="kokoro", choices=["kokoro", "elevenlabs"])
    ap.add_argument("--voice", help="Kokoro voice name (am_michael, bm_george, ...) or ElevenLabs voice id")
    ap.add_argument("--stage", default="all", choices=["text", "tts", "check", "build", "all"])
    ap.add_argument("--chapters", help="e.g. 1-3 or 2,5 (1-based); default all")
    ap.add_argument("--source", choices=["html", "epub", "bsb"])
    ap.add_argument("--fix", action="store_true", help="with check: re-generate flagged segments once")
    ap.add_argument("--max-chars", type=int, help="stop generating after this many new characters")
    ap.add_argument("--no-prep", action="store_true", help="skip the narration prep (ab/prep.py)")
    ap.add_argument("--books", help="Bible only: these books (e.g. jon,rut) instead of books/SLUG.yaml's; "
                                    "built into out/SLUG-<books>/ so the published set is untouched")
    a = ap.parse_args()

    work = ROOT / "work" / a.slug
    bible_books = a.books.split(",") if a.books else None
    out = ROOT / "out" / (f"{a.slug}-{'-'.join(bible_books)}" if bible_books else a.slug)
    work.mkdir(parents=True, exist_ok=True)
    logf = (work / "log.txt").open("a", encoding="utf-8")

    def log(msg: str) -> None:
        line = f"{time.strftime('%Y-%m-%d %H:%M:%S')}  {msg}"
        print(msg, flush=True)
        logf.write(line + "\n")
        logf.flush()

    book = sources.load(a.slug, a.source, bible_books)
    speech.book_lexicon(sources.overrides(a.slug).get("lexicon"))
    CHAPTER_LEXICON.update(sources.overrides(a.slug).get("chapter_lexicon") or {})
    cast_cfg = sources.overrides(a.slug).get("cast") if book["source"] == "bsb" else None
    warn = sources.compare_sources(a.slug) if book["source"] != "bsb" else None
    if warn:
        log("WARNING " + warn)
    chosen = parse_range(a.chapters, len(book["chapters"]))
    prepared = None
    if not a.no_prep and book["source"] != "bsb":
        blocks = [b for ci, ch in enumerate(book["chapters"]) if ci in chosen for b in ch["blocks"]]
        prepared = prep.prepare(blocks, book["lang"], log)
        n = prep.report(blocks, prepared, work / "prep.md")
        log(f"narration prep: {n} paragraphs adjusted for listening (see {work / 'prep.md'})")
        if prep.prepare.missing and a.stage in ("tts", "all"):
            log(f"narration prep incomplete: {prep.prepare.missing} paragraphs not prepared; "
                "not recording until prep finishes (re-run later, or --no-prep to record as printed)")
            sys.exit(PREP_INCOMPLETE)
    segs = segments_for(book, chosen, prepared, cast_cfg)
    if cast_segments.report:
        (work / "cast.md").write_text("# Who reads each quotation\n" + "\n".join(cast_segments.report) + "\n",
                                      encoding="utf-8")
        voices = sorted({s["voice"] for s in segs if s.get("voice")})
        log(f"cast: {sum(1 for s in segs if s.get('voice'))} segments in {len(voices)} character voices "
            f"({', '.join(voices)}); who says what: {work / 'cast.md'}")
    chars = sum(len(s["text"]) for s in segs)
    write_script(book, segs, work / "script.txt")
    log(f"{book['title']} ({book['source']}): {len(book['chapters'])} chapters, {len(segs)} segments, "
        f"{chars:,} chars, ~{chars / CHARS_PER_HOUR:.1f} h, {chars / MONTHLY_CHARS:.0%} of a month of Pro")
    if a.stage == "text":
        log(f"script: {work / 'script.txt'}")
        return

    eng = tts.engine(a.engine, a.voice, book["lang"])
    engines = {None: eng}                      # the narrator, plus one engine per character voice
    for s in segs:
        if s.get("voice") and s["voice"] not in engines:
            engines[s["voice"]] = tts.engine(a.engine, s["voice"], book["lang"])
    def eng_of(s):
        return engines[s.get("voice")]
    for i, s in enumerate(segs):
        s["engine"] = eng_of(s).key()
        s["wav"] = str(tts.cache_path(work, eng_of(s), s["text"]))

    new = 0
    if a.stage in ("tts", "all"):
        t0 = time.time()
        for i, s in enumerate(segs):
            cached = Path(s["wav"]).exists()
            if a.max_chars and not cached and new + len(s["text"]) > a.max_chars:
                log(f"stopped at --max-chars {a.max_chars:,}")
                break
            prev = segs[i - 1]["text"] if i and segs[i - 1]["chapter"] == s["chapter"] else ""
            nxt = segs[i + 1]["text"] if i + 1 < len(segs) and segs[i + 1]["chapter"] == s["chapter"] else ""
            _, made = tts.render(eng_of(s), work, s["text"], prev, nxt)
            if made:
                new += len(s["text"])
            if (i + 1) % 20 == 0 or i + 1 == len(segs):
                el = time.time() - t0
                log(f"  tts {i + 1}/{len(segs)}  new chars {new:,}  {el / 60:.1f} min")
        (work / "segments.json").write_text(json.dumps(segs, indent=1, ensure_ascii=False), encoding="utf-8")

    missing = [s for s in segs if not Path(s["wav"]).exists()]
    status = {"slug": a.slug, "engine": eng.key(), "segments": len(segs), "chars": chars,
              "missing_segments": len(missing), "missing_chars": sum(len(s["text"]) for s in missing),
              "new_chars": new, "updated": time.strftime("%Y-%m-%d %H:%M:%S")}
    (work / "status.json").write_text(json.dumps(status, indent=1), encoding="utf-8")
    if missing:
        log(f"{len(missing)} segments ({status['missing_chars']:,} chars) have no audio yet")
        return

    if a.stage in ("check", "all"):
        log("checking with Whisper ...")
        flagged = check.check_segments(segs, book["lang"], log)
        if a.fix and flagged and a.engine == "elevenlabs":
            for f in flagged:
                Path(f["wav"]).unlink(missing_ok=True)
                tts.render(eng_of(next(x for x in segs if x["id"] == f["id"])), work, f["text"])
            flagged = check.check_segments([s for s in segs if s["id"] in {f["id"] for f in flagged}], book["lang"], log)
        (work / "check.json").write_text(json.dumps(flagged, indent=1, ensure_ascii=False), encoding="utf-8")
        avg = sum(s.get("match", 1) for s in segs) / max(1, len(segs))
        log(f"check: {len(flagged)} of {len(segs)} segments flagged, average word match {avg:.1%}")
        for f in flagged[:15]:
            log(f"  {f['id']}: {f['why']}\n     text:  {f['text'][:140]}\n     heard: {f['heard'][:140]}")

    if a.stage in ("build", "all"):
        log("building chapter MP3s and M4B ...")
        meta = sources.book_yaml(a.slug)
        cover = sources.BOOKS / a.slug / "content" / meta.get("cover", "cover.jpg")
        m = assemble.build(book, segs, out, cover, log)
        log(f"done: {out}  ({m['duration'] / 60:.1f} min)")


if __name__ == "__main__":
    main()
