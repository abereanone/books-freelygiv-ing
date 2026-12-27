"""Read-along video for a book (not the Bible), the default for every book's YouTube video (Michael, 2026-12-05):
the chapter's text on the dark panel, the cover (or, for illustrated books, the chapter's own picture) on the
right, the sentence being read in cream, the ones already read dimmed, the ones to come in grey; subheadings
in gold. Word times come from Whisper heard against the narrated text (readalong.word_times, cached).

youtube.py SLUG calls build() for each part. By hand:
  python readalong_book.py all-of-grace-modern 8   -> out/all-of-grace-modern/youtube/readalong-08.mp4 (one chapter, a sample)
"""
import json
import re
import subprocess
import sys
import textwrap
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from ab import art, sources  # noqa: E402
import readalong as ra  # noqa: E402

W, H = ra.W, ra.H
SIZE, LEAD = 46, 70
TOP, BOTTOM = 250, 1020
GREY, READ = (150, 142, 128), (86, 82, 76)   # still to come, already read (the dark panel)
HEAD, HEAD_READ = (232, 190, 105), (150, 124, 74)     # subheadings
END_SECS = 5.0                                 # the closing card, silent (the narrator differs from book to book)
CH_TAIL = 2.0    # quiet on a chapter's last page after the reading ends (Michael, 2026-12-06: pauses between chapters)
CH_HEAD = 2.0    # and the next chapter's title card held this much longer before its reading starts
SECTION_SECS = 4.0   # a section's opening page from the PDF, quiet, before its first chapter (Michael, 2026-12-07)


def pic_size(pic: Image.Image) -> tuple:
    """The picture as large as fits in 84% of the height and 46% of the width."""
    s = min(H * 0.84 / pic.height, W * 0.46 / pic.width)
    return int(pic.width * s), int(pic.height * s)


def layout(pic: Image.Image) -> tuple:
    """(text x, text width, picture x): the picture on the right, the text column centred in what is left."""
    pw, _ = pic_size(pic)
    px = W - pw - 90
    room = px - 90
    width = min(room - 60, 1000)
    return 90 + (room - width) // 2, width, px


def background(pic: Image.Image) -> Image.Image:
    img = Image.new("RGB", (W, H), art.NIGHT)
    pw, ph = pic_size(pic)
    _, _, px = layout(pic)
    py = (H - ph) // 2
    sh = Image.new("L", (W, H), 0)
    ImageDraw.Draw(sh).rectangle((px + 10, py + 14, px + pw + 10, py + ph + 14), fill=150)
    img.paste(Image.new("RGB", (W, H), (0, 0, 0)), (0, 0), sh.filter(ImageFilter.GaussianBlur(18)))
    img.paste(pic.resize((pw, ph), Image.LANCZOS), (px, py))
    return img


def header(img: Image.Image, x: int, width: int, book: str, author: str, chapter: str) -> None:
    d = ImageDraw.Draw(img)
    art._tracked(d, (x + 2, 78), f"{book}  ·  {author}".upper() if author else book.upper(),
                 ImageFont.truetype(art.SANS, 20), art.GOLD, 4)
    size = 54
    while size > 30 and d.textlength(chapter, font=ImageFont.truetype(art.SERIF_B, size)) > width:
        size -= 2
    d.text((x, 112 + (54 - size) // 2), chapter, font=ImageFont.truetype(art.SERIF_B, size), fill=art.CREAM)
    d.line((x + 2, 200, x + 102, 200), fill=art.GOLD, width=3)


def title_card(pic: Image.Image, out: Path, book: str, author: str, chapter: str, line: str) -> Path:
    img = background(pic)
    d = ImageDraw.Draw(img)
    x, width, _ = layout(pic)
    art._tracked(d, (x + 4, 330), book.upper(), ImageFont.truetype(art.SANS, 30), art.GOLD, 6)
    if author:
        d.text((x + 2, 380), author, font=ImageFont.truetype(art.SERIF_I, 38), fill=HEAD_READ)
    size = 96
    while True:
        f = ImageFont.truetype(art.SERIF_B, size)
        lines, cur = [], ""
        for w in chapter.split():
            t = f"{cur} {w}".strip()
            if cur and d.textlength(t, font=f) > width:
                lines.append(cur)
                cur = w
            else:
                cur = t
        lines.append(cur)
        if len(lines) <= 3 or size <= 48:
            break
        size -= 6
    y = 470
    for ln in lines:
        d.text((x, y), ln, font=f, fill=art.CREAM)
        y += int(size * 1.15)
    if line:
        y += 30
        d.line((x + 4, y, x + 124, y), fill=art.GOLD, width=3)
        d.text((x + 2, y + 30), line, font=ImageFont.truetype(art.SERIF_I, 40), fill=art.CREAM)
    img.save(out, "PNG", compress_level=1)
    return out


def section_card(page: Image.Image, out: Path) -> Path:
    """A section's opening page, whole, centred on the dark background."""
    img = Image.new("RGB", (W, H), art.NIGHT)
    s = H * 0.9 / page.height
    pw, ph = int(page.width * s), int(page.height * s)
    px, py = (W - pw) // 2, (H - ph) // 2
    sh = Image.new("L", (W, H), 0)
    ImageDraw.Draw(sh).rectangle((px + 10, py + 14, px + pw + 10, py + ph + 14), fill=150)
    img.paste(Image.new("RGB", (W, H), (0, 0, 0)), (0, 0), sh.filter(ImageFilter.GaussianBlur(18)))
    img.paste(page.resize((pw, ph), Image.LANCZOS), (px, py))
    img.save(out, "PNG", compress_level=1)
    return out


def end_card(cover: Image.Image, out: Path) -> Path:
    """The closing card: the cover, then where to find more."""
    img = Image.new("RGB", (W, H), art.NIGHT)
    d = ImageDraw.Draw(img)
    ch = 300
    cw = int(cover.width * ch / cover.height)
    img.paste(cover.resize((cw, ch), Image.LANCZOS), ((W - cw) // 2, 150))
    big = ImageFont.truetype(art.SERIF_B, 96)
    site = "BOOKS.FREELY.GIVING"
    sw = sum(d.textlength(c, font=big) + 6 for c in site) - 6
    art._tracked(d, ((W - sw) / 2, 520), site, big, art.GOLD, 6)
    d.line(((W - 140) // 2, 670, (W + 140) // 2, 670), fill=art.GOLD, width=3)
    small = ImageFont.truetype(art.SANS, 40)
    line = "MORE FREE CHRISTIAN BOOKS"
    lw = sum(d.textlength(c, font=small) + 8 for c in line) - 8
    art._tracked(d, ((W - lw) / 2, 710), line, small, art.CREAM, 8)
    img.save(out, "PNG", compress_level=1)
    return out


def display(text: str) -> str:
    """The narrated text as the page shows it: no delivery notes or respellings; 'Ephesians 2, verse 8' -> '2:8'."""
    from youtube import unrespell
    text = unrespell(re.sub(r"\[[^\]]*\]\s*", "", text))
    text = re.sub(r"(\d+), verses (\d+) (?:to|through) (\d+)", r"\1:\2–\3", text)
    text = re.sub(r"(\d+), verse (\d+)", r"\1:\2", text).strip()
    # "First John 1:9" is how the narrator says it; the page shows "1 John 1:9"
    text = re.sub(r"\b(First|Second|Third) (Samuel|Kings|Chronicles|Corinthians|Thessalonians|Timothy|Peter|John)"
                  r"(?= \d)", lambda m: f"{'123'['FST'.index(m.group(1)[0])]} {m.group(2)}", text)
    if text.startswith("““") and text.endswith("”"):   # an epigraph the narration wrapped in quotes
        text = text[1:-1]
    return text


def chapter_text(slug: str, n: int) -> tuple:
    """(words, paragraph starts {word index: (kind, gap)}, subheading word indexes) for chapter n, as narrated.
    The chapter's opening heading is its title (shown in the header), so it is left out of the text."""
    segs = [s for s in json.loads((ROOT / "work" / slug / "segments.json").read_text(encoding="utf-8"))
            if s["id"].split(".")[0] == str(n)]
    if segs and segs[0]["kind"] == "h":
        segs = segs[1:]
    words, starts, heads = [], {}, set()
    for s in segs:
        text = display(s["text"])
        if s["kind"] == "h":   # narrated as a sentence ("confession of sin."); shown as a heading
            text = text.rstrip(".")
            text = text[:1].upper() + text[1:]
        w = text.split()
        if not w:
            continue
        if not s.get("cont") or s["kind"] == "h":
            starts[len(words)] = ("p", 1 if s["kind"] == "h" else 0)
        if s["kind"] == "h":
            heads.update(range(len(words), len(words) + len(w)))
        words += w
    return words, starts, heads


UNNUMBERED = re.compile(r"(introduction|preface|foreword|dedication|close|conclusion|epilogue|prologue|contents|"
                        r"a note|note|mission|to the reader|to parents|appendix|afterword|acknowledg)", re.I)


def chapter_line(c: dict, numbered: bool) -> str:
    """'Chapter 2' from a title '2. ...'; in a book whose titles carry no numbers, its place in the book,
    except front and back matter (Introduction, Dedication, Close ...)."""
    m = re.match(r"(\d+)\.\s", c["title"])
    if m:
        return f"Chapter {m.group(1)}"
    return "" if numbered or UNNUMBERED.match(c["title"]) else f"Chapter {c['n']}"


def chapter(slug: str, c: dict, pic: Image.Image, frames: Path, book: str, author: str, single: bool,
            numbered: bool = False) -> tuple:
    """One chapter: ([(png, seconds, scene)], audio length incl. the title card's quiet, [(start, end, caption)], pad)."""
    out = ROOT / "out" / slug
    mp3 = out / c["file"]
    n = c["n"]
    frames.mkdir(parents=True, exist_ok=True)
    words, starts, heads = chapter_text(slug, n)
    x, width, _ = layout(pic)
    ra.MAX_W, ra.LEAD, ra.VERSES = width, LEAD, {}
    font = ImageFont.truetype(art.SERIF, SIZE)
    title = re.sub(r"^\d+\.\s*", "", c["title"])
    line = "" if single else chapter_line(c, numbered)
    first = title_card(pic, frames / "0000.png", book, author, title, line)
    if not words:   # a chapter that is only its heading
        return [(first, ra.duration(mp3), f"title-{n}")], ra.duration(mp3), [], 0.0
    # `youtube: gold:` phrases (names of a book's sections, say) are drawn in gold so they read as titles
    gold, bare = set(), [re.sub(r"\W", "", w).lower() for w in words]
    import yaml
    cfg = yaml.safe_load((ROOT / "books" / f"{slug}.yaml").read_text(encoding="utf-8")) or {}
    for ph in (cfg.get("youtube") or {}).get("gold") or []:
        pw = [re.sub(r"\W", "", w).lower() for w in ph.split()]
        for k in range(len(bare) - len(pw) + 1):
            if bare[k:k + len(pw)] == pw:
                gold.update(range(k, k + len(pw)))
    pad = ra.chapter_pad(mp3, words) + CH_HEAD
    times = [t + pad for t in ra.word_times(mp3, words)]
    audio_len = ra.duration(mp3) + pad + CH_TAIL
    sents, start = [], 0
    for i, w in enumerate(words):
        if re.search(r"[.!?:][”’\")]*$", w) or i + 1 in starts or i == len(words) - 1:
            sents.append((start, i + 1))
            start = i + 1

    bg = background(pic)
    header(bg, x, width, book, author, title)
    d0 = ImageDraw.Draw(bg)
    pages, cur = [], []
    for si in range(len(sents)):
        trial = cur + [si]
        idx = list(range(sents[trial[0]][0], sents[trial[-1]][1]))
        if cur and ra.height(ra.wrap(d0, idx, words, starts, font)) > BOTTOM - TOP:
            carry = []   # a subheading never ends a page: it starts the next one (and counts toward its height)
            while len(cur) > 1 and sents[cur[-1]][0] in heads:
                carry.insert(0, cur.pop())
            pages.append(cur)
            cur = carry + [si]
        else:
            cur = trial
    pages.append(cur)
    page_lines = [ra.wrap(d0, list(range(sents[pg[0]][0], sents[pg[-1]][1])), words, starts, font) for pg in pages]
    page_of = {si: p for p, pg in enumerate(pages) for si in pg}

    shots, cues = [(first, times[0], f"title-{n}")], []
    for si, (a, b) in enumerate(sents):
        img = bg.copy()
        d = ImageDraw.Draw(img)
        y = TOP
        for ind, gap, ln in page_lines[page_of[si]]:
            y += gap
            xx = x + ind
            for i in ln:
                if i in heads:
                    colour = HEAD if i >= a else HEAD_READ
                elif i in gold:
                    colour = HEAD if a <= i < b else HEAD_READ
                else:
                    colour = art.CREAM if a <= i < b else READ if i < a else GREY
                d.text((xx, y), words[i], font=font, fill=colour)
                xx += d.textlength(words[i] + " ", font=font)
            y += LEAD
        png = frames / f"{si + 1:04d}.png"
        img.save(png, "PNG", compress_level=1)
        end = times[sents[si + 1][0]] if si + 1 < len(sents) else audio_len
        shots.append((png, end - times[a], f"page-{n}-{page_of[si]}"))
        k = a   # captions: the sentence in pieces of at most two 42-character lines, each timed by its first word
        while k < b:
            m = 1
            while k + m < b and len(textwrap.wrap(" ".join(words[k:k + m + 1]), 42, break_on_hyphens=False)) <= 2:
                m += 1
            cues.append([times[k], None, "\n".join(textwrap.wrap(" ".join(words[k:k + m]), 42, break_on_hyphens=False))])
            k += m
        for q in range(len(cues) - 1):
            if cues[q][1] is None:
                cues[q][1] = cues[q + 1][0]
        cues[-1][1] = end
    print(f"  {n:>3} {title}: {len(sents)} sentences, {len(pages)} pages")
    return shots, audio_len, cues, pad


def build(slug: str, chs: list, mp4: Path, desc: Path = None, srt: Path = None, pictures: dict = None,
          single: bool = None) -> float:
    """The read-along video of the given chapters into mp4; captions into srt; the chapter times in desc rewritten
    (each chapter starts a little later than the plain audio, for its title card). Returns the length."""
    from youtube import stamp
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")   # chapter titles may hold arrows and the like
    out = ROOT / "out" / slug
    m = json.loads((out / "audio.json").read_text(encoding="utf-8"))
    meta = sources.book_yaml(slug)
    cover = Image.open(sources.BOOKS / slug / "content" / meta.get("cover", "cover.jpg")).convert("RGB")
    book = re.sub(r"\s*\((Modern English|Audiobook)\)", "", m["title"])
    author = m.get("author", "")
    single = len(m["chapters"]) == 1 if single is None else single
    work = mp4.parent / "_readalong" / re.sub(r"[^A-Za-z0-9]+", "-", mp4.stem).strip("-")   # no quotes: ffmpeg's list quotes paths
    numbered = any(re.match(r"\d+\.\s", c["title"]) for c in m["chapters"])
    shots, cues, offsets, pads, t = [], [], [], [], ra.LEAD_IN
    for c in chs:
        pic = Image.open(pictures[c["n"]]).convert("RGB") if pictures and c["n"] in pictures else cover
        s, length, q, pad = chapter(slug, c, pic, work / f"{c['n']:03d}", book, author, single, numbered)
        sec = (pictures or {}).get("sections", {}).get(c["n"])
        if sec and pad:   # the section's page first, quiet; everything after it moves along
            card = section_card(Image.open(sec).convert("RGB"), work / f"{c['n']:03d}" / "section.png")
            s.insert(0, (card, SECTION_SECS, f"section-{c['n']}"))
            q = [(a + SECTION_SECS, b + SECTION_SECS, txt) for a, b, txt in q]
            pad += SECTION_SECS
            length += SECTION_SECS
        if not shots:
            s[0] = (s[0][0], s[0][1] + ra.LEAD_IN, s[0][2])
        shots += s
        cues += [(a + t, b + t, txt) for a, b, txt in q]
        offsets.append(0.0 if not offsets else t)
        pads.append(pad)
        t += length
    closing = end_card(cover, work / "end.png")
    shots.append((closing, END_SECS, "end"))
    shots = ra.with_fades(shots, work / "fade")
    total = t + END_SECS

    lst = work / "_list.txt"
    lst.write_text(ra.frame_list(shots)
                   + f"file '{closing.as_posix()}'\n", encoding="utf-8")
    alst = work / "_audio.txt"   # each chapter with its title-card quiet in front, joined losslessly as WAV
    parts = []
    for c, pad in zip(chs, pads):   # a heading-only chapter has no pad and no tail
        wav = work / f"{c['n']:03d}" / "audio.wav"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(out / c["file"]), "-af",
                        f"aresample=44100,aformat=channel_layouts=mono,adelay={int(pad * 1000)}:all=1" + (f",apad=pad_dur={CH_TAIL}" if pad else ""),
                        "-c:a", "pcm_s16le", str(wav)], check=True)
        parts.append(wav)
    alst.write_text("".join(f"file '{p.as_posix()}'\n" for p in parts), encoding="utf-8")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
                    "-f", "concat", "-safe", "0", "-i", str(alst), "-stream_loop", "-1", "-t", f"{t:.3f}", "-i", str(ra.url_loop(work)),
                    "-filter_complex",
                    ra.with_urls(2, t, 76, 14) + f"[1:a]adelay={int(ra.LEAD_IN * 1000)}:all=1,apad[a]",
                    "-map", "[v]", "-map", "[a]", "-t", f"{total:.3f}", "-r", "24",
                    "-c:v", "libx264", "-tune", "stillimage", "-g", "1200", "-preset", "medium", "-crf", "28",
                    "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(mp4)], check=True)
    for p in parts:
        p.unlink()
    if srt:
        srt.write_text("".join(f"{i}\n{stamp(a, True)} --> {stamp(b, True)}\n{txt}\n\n"
                               for i, (a, b, txt) in enumerate(cues, 1)), encoding="utf-8")
    if desc and desc.exists():
        lines = desc.read_text(encoding="utf-8").split("\n")
        head = next(i for i, ln in enumerate(lines) if ln in ("Chapters", "Capítulos")) + 1
        lines[head:head + len(chs)] = [f"{stamp(o)} {c['title']}" for o, c in zip(offsets, chs)]
        desc.write_text("\n".join(lines), encoding="utf-8")
    print(f"{mp4.name}  {total / 60:.1f} min, {mp4.stat().st_size / 1e6:.0f} MB, {len(cues)} captions")
    return total


def main() -> None:
    slug, n = sys.argv[1], int(sys.argv[2])
    out = ROOT / "out" / slug
    m = json.loads((out / "audio.json").read_text(encoding="utf-8"))
    c = next(c for c in m["chapters"] if c["n"] == n)
    from youtube import pdf_pictures
    yt = out / "youtube"
    build(slug, [c], yt / f"readalong-{n:02d}.mp4", pictures=pdf_pictures(slug, [c], yt))


if __name__ == "__main__":
    main()
