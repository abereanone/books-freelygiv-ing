"""YouTube upload kit for a finished audiobook: one video per book (decided 2026-12-01).

    python audiobooks/youtube.py SLUG
    python audiobooks/youtube.py berean-standard-bible --books jon   # one Bible book (out/berean-standard-bible-jon/)
    python audiobooks/youtube.py berean-standard-bible --books psa-1-41   # one part of a long one (bible_parts.py)

Writes out/SLUG/youtube/:
  <Title>.mp4        the book as a read-along video (readalong_book.py: the text lit sentence by sentence
                     beside the cover or the chapter's picture), named as the YouTube title so the form
                     prefills; --plain gives the old video, each chapter showing its own still card
  thumbnail.png      the opening card
  description.txt    blurb, link, AI-narration note, chapter timestamps (YouTube chapters)
  captions.srt       sentence captions (read-along: timed by Whisper; --plain: from the paragraph timeline)
Books over 11.5 hours are split into parts (YouTube's limit is 12 h): "<Title> (Part 1 of 2)".
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import textwrap

import yaml
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from ab import art, sources  # noqa: E402
import bible_parts  # noqa: E402

MAX_PART = 11.5 * 3600
DISCLOSURE = {"en": "Narrated by an AI voice.", "es": "Narrado por una voz de IA."}
PREPARED = {"en": "Audiobook prepared by", "es": "Audiolibro preparado por"}
SITE = "https://books.freely.giving"


def stamp(t: float, srt: bool = False) -> str:
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    if srt:
        return f"{int(h):02d}:{int(m):02d}:{int(s):02d},{int(round((s % 1) * 1000)) % 1000:03d}"
    return f"{int(h)}:{int(m):02d}:{int(s):02d}" if h else f"{int(m)}:{int(s):02d}"


def picture_titles(bart: dict) -> list:
    """Every picture a Bible video shows, in order: the book's own title, then any chapter's `title:`."""
    if not bart:
        return []
    titles = {bart["thumb"]["pic"]: bart.get("title", "")}
    for spec in (bart.get("chapters") or {}).values():
        titles.setdefault(spec["pic"], spec.get("title", ""))
    return [t for t in titles.values() if t]


def safe_name(s: str) -> str:
    return re.sub(r'[<>:"/\\|?*]', "", s).strip()


def parts_of(chapters: list) -> list:
    parts, cur, t = [], [], 0.0
    for c in chapters:
        if cur and t + c["duration"] > MAX_PART:
            parts.append(cur)
            cur, t = [], 0.0
        cur.append(c)
        t += c["duration"]
    if cur:
        parts.append(cur)
    return parts


def unrespell(text: str) -> str:
    """Captions show the book's spelling, not lexicon.yaml's spoken respellings (Coglin -> Coughlin)."""
    lex = yaml.safe_load((ROOT / "lexicon.yaml").read_text(encoding="utf-8")) or {}
    for word, said in sorted(lex.items(), key=lambda kv: -len(kv[1])):
        text = re.sub(rf"\b{re.escape(said)}\b", word, text)
    return text


def captions(chapters: list, timeline: dict, segs: dict) -> list:
    """[(start, end, text)] for the given chapters, times from the start of the part.
    Each paragraph's time is shared among its sentences by length."""
    cues, offset = [], 0.0
    for c in chapters:
        for start, end, sid in timeline[c["n"]]:
            text = unrespell(re.sub(r"\[[^\]]*\]\s*", "", segs.get(sid, "")))   # v3 delivery notes are not spoken
            sentences = [s for s in re.split(r"(?<=[.!?”])\s+", text) if s.strip()]
            total = sum(len(s) for s in sentences) or 1
            t = start
            for s in sentences:
                dur = (end - start) * len(s) / total
                lines = textwrap.wrap(s, 42, break_on_hyphens=False)
                for k in range(0, len(lines), 2):  # at most two lines per cue
                    chunk = " ".join(lines[k:k + 2])
                    d = dur * len(chunk) / max(1, len(s))
                    cues.append((offset + t, offset + t + d, "\n".join(lines[k:k + 2])))
                    t += d
        offset += c["duration"]
    return cues


def pdf_pictures(slug: str, chapters: list, yt: Path) -> dict:
    """{chapter n: PNG} for books whose books/SLUG.yaml says `youtube: {pictures: pdf}`, plus
    "sections": {chapter n: PNG} for chapters that open a section.
    Each chapter gets the illustrated page that follows the page where its title is printed
    (within two pages): the illustration with whatever is printed around it (a memory verse),
    cropped to the content. Chapters without one keep the cover."""
    if (sources.overrides(slug).get("youtube") or {}).get("pictures") != "pdf":
        return {}
    import fitz
    pdf = next((sources.BOOKS / slug / "content").glob("*.pdf"))
    doc = fitz.open(pdf)
    norm = lambda t: re.sub(r"[^a-z0-9]+", " ", t.lower()).strip()  # noqa: E731
    texts = [norm(p.get_text()) for p in doc]
    out = {}
    for c in chapters:
        title = norm(re.sub(r"^\d+\.\s*", "", c["title"]))
        if not title:
            continue
        # the chapter's own page: its title near the top (not in a contents list), no picture
        # (the last such page, so a contents page that lists it near the top doesn't win)
        at = max((i for i, t in enumerate(texts) if -1 < t.find(title) < 80 and not doc[i].get_images()), default=None)
        if at is None:
            continue
        pic = next((j for j in range(at + 1, min(at + 3, len(doc))) if doc[j].get_images()), None)
        if pic is None:
            continue
        # a section's opening page (its name and the titles in it, over a picture) just before the
        # chapter's own page: held a few seconds before the chapter's title card (Michael, 2026-12-07)
        if at > 0 and doc[at - 1].get_images() and title in texts[at - 1]:
            png = yt / "_cards" / f"section-{c['n']:04d}.png"
            png.parent.mkdir(parents=True, exist_ok=True)
            doc[at - 1].get_pixmap(dpi=220).save(png)
            out.setdefault("sections", {})[c["n"]] = png
        page = doc[pic]
        rects = [page.get_image_bbox(img) for img in page.get_images(full=True)]
        rects += [fitz.Rect(b[:4]) for b in page.get_text("blocks") if b[4].strip() and not b[4].strip().isdigit()]
        rects += [d["rect"] for d in page.get_drawings() if d["rect"].width < page.rect.width * 0.95]
        box = rects[0]
        for r in rects[1:]:
            box |= r
        box = (box + (-8, -8, 8, 8)) & page.rect
        png = yt / "_cards" / f"pic-{c['n']:04d}.png"
        png.parent.mkdir(parents=True, exist_ok=True)
        page.get_pixmap(dpi=220, clip=box).save(png)
        out[c["n"]] = png
    return out


BIBLE_BOOKS = json.loads((ROOT / "ab" / "bible_books.json").read_text(encoding="utf-8"))


def main() -> None:
    slug = sys.argv[1]
    books = sys.argv[sys.argv.index("--books") + 1] if "--books" in sys.argv else None
    out = ROOT / "out" / (f"{slug}-{books.replace(',', '-')}" if books else slug)
    part = bible_parts.get(books) if books and "," not in books else None
    if part:
        bible_parts.kit(books)
    book = part.book if part else books and books.split(",")[0]
    yt = out / "youtube"
    yt.mkdir(parents=True, exist_ok=True)
    m = json.loads((out / "audio.json").read_text(encoding="utf-8"))
    meta = sources.book_yaml(slug)
    cover = sources.BOOKS / slug / "content" / meta.get("cover", "cover.jpg")
    timeline = {t["n"]: t["timeline"] for t in json.loads((out / "timeline.json").read_text(encoding="utf-8"))}
    segs = {s["id"]: s["text"] for s in json.loads((ROOT / "work" / slug / "segments.json").read_text(encoding="utf-8"))}
    lang = m.get("lang", "en")
    parts = parts_of(m["chapters"])
    pictures = pdf_pictures(slug, m["chapters"], yt)

    # One Bible book: its own video in the BSB series (PLAN.md section 5), titled by the book.
    name = part.name if part else " and ".join(BIBLE_BOOKS[b]["name"] for b in books.split(",")) if books else m["title"]
    card_title, card_by = (name, m["title"]) if books else (m["title"], m["author"])
    yt_cfg = sources.overrides(slug).get("youtube") or {}
    import bible_art   # art/bible/picks.json, with books/SLUG.yaml `youtube: art:` taking precedence
    bart = bible_art.book_art().get(book, {}) if books else {}
    credit = bart.get("credit", yt_cfg.get("credit", ""))

    g = art.ground(book) if books else None   # Bible: the section's colour (art.SECTIONS)

    def engraving_card(spec: dict, png: Path, line: str, size: tuple, big: bool = False) -> Path:
        return art.engraving(ROOT / "art" / "bible" / spec["pic"], png, card_title, card_by, line,
                             focus=tuple(spec.get("focus", (0.5, 0.5))), zoom=spec.get("zoom", 1.0),
                             credit=credit, size=size, g=g, big=big)
    from readalong import PHOTO_BOOKS
    photos = book in PHOTO_BOOKS                  # Psalms: nature photos, not the engraving
    readalong = not books and "--plain" not in sys.argv   # books: the read-along video (readalong_book.py), made below
    for pi, chs in enumerate(parts, 1):
        title = (f"{name} - BSB Audiobook & Readalong" if books else
                 m["title"] + (f" (Part {pi} of {len(parts)})" if len(parts) > 1 else "") + ((" - Audiobook & Readalong" if readalong else " (Audiobook)") if lang == "en" else " (Audiolibro)"))
        cards, concat = [], []
        for c in chs:
            png = yt / "_cards" / f"{c['n']:04d}.png"
            num = c["title"].split()[-1]
            num = int(num) if num.isdigit() else None                 # one-chapter books: "Jude"
            spec = ((bart.get("chapters") or {}).get(num) or bart.get("thumb")) if bart else None
            if spec:   # the title already names the book
                engraving_card(spec, png, c["title"] if book == "psa" else f"Chapter {num}" if num else "Audio Bible",
                               (1920, 1080))
            else:
                art.frame(pictures.get(c["n"], cover), png, card_title, card_by, c["title"])
            cards.append(png)
            concat.append(f"file '{png.as_posix()}'\nduration {c['duration']:.3f}\n")
        concat.append(f"file '{cards[-1].as_posix()}'\n")  # concat demuxer needs the last file twice
        (yt / "_cards.txt").write_text("".join(concat), encoding="utf-8")
        (yt / "_audio.txt").write_text("".join(f"file '{(out / c['file']).as_posix()}'\n" for c in chs), encoding="utf-8")
        mp4 = yt / f"{safe_name(title)}.mp4"
        if not readalong:
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(yt / "_cards.txt"),
                            "-f", "concat", "-safe", "0", "-i", str(yt / "_audio.txt"),
                            "-map", "0:v", "-map", "1:a", "-r", "2", "-c:v", "libx264", "-tune", "stillimage",
                            "-preset", "veryfast", "-crf", "28", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k",
                            "-t", f"{sum(c['duration'] for c in chs):.3f}", "-movflags", "+faststart", str(mp4)],
                           check=True)
        suffix = f"-part{pi}" if len(parts) > 1 else ""

        lines = ([(name + (f" ({part.about})" if part.about else "") if part and part.last else f"The Book of {name}")
                  + f" from the {m['title']} (BSB), read by a narrator"
                  + (" with a voice for each speaker." if cast_book(book if part else books) else
                     " with voices for God, crowds and other speakers." if cast_chapters(part) else "."), "",
                  "Freely given: free to watch, listen, download, copy and share. "
                  "“Freely you+ have received; freely give.” (Matthew 10:8)", "",
                  f"Listen free, by book and chapter: {SITE}/audio/{slug}/",
                  f"More freely given books, Bibles and audiobooks: {SITE}/",
                  "Narrated by AI voices. The BSB is dedicated to the public domain; this text prints the divine name "
                  "Yahweh and marks a plural \"you\" where English hides it."] if books else
                 [plain(meta.get("description", "")), "",
                 f"Free to read, download and listen: {SITE}/audio/{slug}/",
                 f"{DISCLOSURE.get(lang, DISCLOSURE['en'])} {m['title']} is {meta.get('license', 'public domain')}."]) + [
                 *([f"{PREPARED.get(lang, PREPARED['en'])} {prep}."] if (prep := sources.author_name(meta, "audioPrepared")) else []),
                 *([f"{'Pictures' if len(pics) > 1 else 'Picture'}: {'; '.join(pics)}. {credit} (public domain)."]
                   if not photos and (pics := picture_titles(bart)) else []),
                 *(["Pictures: nature photos from US national parks and wildlife refuges, named on screen (public domain)."] if photos else []),
                 "",
                 "Chapters" if lang == "en" else "Capítulos"]
        t = 0.0
        for c in chs:
            lines.append(f"{stamp(t)} {c['title']}")
            t += c["duration"]
        if books:   # a blank line between every line above the chapters, so it pastes into YouTube spaced out
            k = lines.index("Chapters")
            lines = [x for ln in lines[:k] if ln for x in (ln, "")] + lines[k:]
        (yt / f"description{suffix}.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")

        if books:   # Bible books: readalong.py (run below) makes the video and captions from the BSB text
            continue
        if readalong:
            import readalong_book
            readalong_book.build(slug, chs, mp4, yt / f"description{suffix}.txt", yt / f"captions{suffix}.srt", pictures,
                                 single=len(m["chapters"]) == 1)
            continue
        cues = captions(chs, timeline, segs)
        (yt / f"captions{suffix}.srt").write_text(
            "".join(f"{i}\n{stamp(a, True)} --> {stamp(b, True)}\n{txt}\n\n" for i, (a, b, txt) in enumerate(cues, 1)),
            encoding="utf-8")
        print(f"{mp4.name}  ({t / 3600:.2f} h, {mp4.stat().st_size / 1e6:.0f} MB)")

    if part and part.last and photos:   # a split book's parts each open with their own picture
        import readalong as ra
        p = ra.photos(book, part.first)[0]
        art.engraving(ROOT / "art" / p["pic"], yt / "thumbnail.png", name, card_by, part.about or "Audio Bible",
                      focus=tuple(p.get("focus", (0.5, 0.5))), credit=p["caption"], size=(1280, 720), g=g, big=True, colour=True)
    elif bart.get("thumb"):
        engraving_card(bart["thumb"], yt / "thumbnail.png", "Audio Bible", (1280, 720), big=True)
    else:
        art.frame(cover, yt / "thumbnail.png", card_title, card_by,
                  "Audiobook" if lang == "en" else "Audiolibro")
    if books:   # the read-along video replaces the plain one, with captions timed by Whisper
        for b in books.split(","):
            subprocess.run([sys.executable, str(ROOT / "readalong.py"), b], check=True)
    print(f"kit: {yt}")


def cast_book(books: str) -> bool:
    """True when every book in --books has character voices (books/berean-standard-bible.yaml cast.books)."""
    cfg = (yaml.safe_load((ROOT / "books" / "berean-standard-bible.yaml").read_text(encoding="utf-8")) or {}).get("cast") or {}
    return all(b in (cfg.get("books") or []) for b in books.split(","))


def cast_chapters(part) -> bool:
    """True when some chapters of this book or part have character voices (cast.chapters: Psalms)."""
    cfg = (yaml.safe_load((ROOT / "books" / "berean-standard-bible.yaml").read_text(encoding="utf-8")) or {}).get("cast") or {}
    return bool(part) and any(not part.last or part.first <= c <= part.last for c in (cfg.get("chapters") or {}).get(part.book) or [])


def plain(text: str) -> str:
    return re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text or "").strip()


if __name__ == "__main__":
    main()
