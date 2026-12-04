"""Read-along video (sample): the chapter's text on the dark panel beside the engraving, the sentence
being read in cream, the ones already read dimmed, the ones to come in grey. Word times come from
Whisper heard against the known text, so each sentence lights up as it is spoken.

  python readalong.py jon 1          -> out/berean-standard-bible-jon/youtube/readalong-jon-1.mp4
"""
import difflib
import re
import subprocess
import textwrap
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from ab import art, check  # noqa: E402
import bible_art  # noqa: E402

SLUG = "berean-standard-bible"
NAMES = {"jon": "Jonah"}

W, H = 1920, 1080
PANEL = 0.35                     # the text panel's share of the width; set per picture by fit_panel()
MIN_PANEL, MAX_LINE = 0.35, 860  # the panel never narrower than this; a text line never longer
X, TOP, BOTTOM = 70, 270, 1020
MAX_W = int(W * (PANEL - 0.035)) - X
COVER = ROOT.parent / "data/src/books/berean-standard-bible/content/cover.jpg"
SIZE, LEAD = 40, 60
GREY = (150, 142, 128)   # still to come
READ = (86, 82, 76)      # already read


BSB = Path("C:/code/confession/shared/data/bsb.json")   # the modified BSB master


LAYOUT = Path("C:/code/bsb-bible/data/layout.json")      # the print edition's paragraphs and poetry lines


def chapter_words(book: str, ch: int) -> tuple:
    """The chapter's words, and where a paragraph or poetry line starts: {word index: (kind, stanza)}."""
    import json
    data = json.loads(BSB.read_text(encoding="utf-8"))[book]
    layout = json.loads(LAYOUT.read_text(encoding="utf-8"))
    words, starts = [], {0: ("p", 0)}
    for v in data[ch - 1]:
        spans = list(re.finditer(r"\S+", v["text"]))
        for off, kind, stanza in layout.get(f"{book} {ch}:{v['verse']}", []):
            k = next((n for n, m in enumerate(spans) if m.start() >= off), None)
            if k is not None:
                starts[len(words) + k] = (kind, stanza)
        words += [m.group(0) for m in spans]
    return words, starts


def word_times(mp3: Path, known: list) -> list:
    """Start time of each known word: Whisper's words matched to the text, gaps filled in between."""
    segs, _ = check.model("en").transcribe(str(mp3), word_timestamps=True, beam_size=5)
    heard = [(w.word, w.start) for s in segs for w in s.words]
    hk = [check.words(w)[0] if check.words(w) else "" for w, _ in heard]
    kk = [(check.words(w) or [""])[0] for w in known]
    times = [None] * len(known)
    for a, b, n in difflib.SequenceMatcher(None, kk, hk, autojunk=False).get_matching_blocks():
        for i in range(n):
            times[a + i] = heard[b + i][1]
    last = 0.0
    for i, t in enumerate(times):   # unmatched words: halfway between their matched neighbours
        if t is None:
            nxt = next((times[j] for j in range(i + 1, len(times)) if times[j] is not None), last + 0.4)
            times[i] = last + (nxt - last) * 0.5
        last = times[i]
    return times


def fit_panel(spec: dict, right: bool) -> None:
    """The picture takes its full height (up to 65% of the width); the text panel takes the rest.
    A wide panel gets larger type, with lines kept to a readable length."""
    global PANEL, X, MAX_W, SIZE, LEAD
    src = Image.open(ROOT / "art" / "bible" / spec["pic"])
    pic_w = min(H * src.width / src.height, W * (1 - MIN_PANEL)) + 2 * int(H * 0.04)
    PANEL = max(MIN_PANEL, 1 - pic_w / W)
    pw, margin = int(W * PANEL), 70
    SIZE, LEAD = (46, 68) if pw >= 900 else (40, 60)
    MAX_W = min(pw - 2 * margin, MAX_LINE)
    X = (W - pw + margin) if right else margin


def base(spec: dict, right: bool = False) -> Image.Image:
    """The whole engraving, uncropped, beside the text panel (on the right in odd chapters, on the left in
    even ones), scaled to fit its area and centred on night where it doesn't fill it."""
    src = Image.open(ROOT / "art" / "bible" / spec["pic"]).convert("L")
    pad = int(H * 0.04)                               # side margin only: the picture runs the full height
    aw, ah = W - int(W * PANEL) - pad * 2, H
    scale = min(aw / src.width, ah / src.height)
    pic = src.resize((int(src.width * scale), int(src.height * scale)), Image.LANCZOS)
    pic = ImageOps.colorize(ImageOps.autocontrast(pic, cutoff=1), black=art.NIGHT, white=art.CREAM, mid=(118, 102, 80))
    canvas = Image.new("RGB", (W, H), art.NIGHT)
    x0 = pad if right else int(W * PANEL) + pad
    canvas.paste(pic, (x0 + (aw - pic.width) // 2, (ah - pic.height) // 2))
    return canvas


def badge(d_px: int) -> Image.Image:
    """The BSB cover's title, cropped into a circle with a thin gold ring."""
    c = Image.open(COVER).convert("RGB")
    w = c.width
    side = int(w * 0.70)
    box = ((w - side) // 2, int(c.height * 0.31) - side // 2)
    sq = c.crop((box[0], box[1], box[0] + side, box[1] + side)).resize((d_px * 4, d_px * 4), Image.LANCZOS)
    mask = Image.new("L", sq.size, 0)
    ImageDraw.Draw(mask).ellipse((0, 0, *[v - 1 for v in sq.size]), fill=255)
    out = Image.new("RGBA", sq.size, (0, 0, 0, 0))
    out.paste(sq, (0, 0), mask)
    ImageDraw.Draw(out).ellipse((6, 6, sq.size[0] - 7, sq.size[1] - 7), outline=art.GOLD + (255,), width=12)
    return out.resize((d_px, d_px), Image.LANCZOS)


def header(img: Image.Image, name: str, ch: int) -> None:
    d = ImageDraw.Draw(img)
    size = 108
    b = badge(size)
    img.paste(b, (X, 64), b)
    tx = X + size + 26
    art._tracked(d, (tx + 2, 74), "BEREAN STANDARD BIBLE", ImageFont.truetype(art.SANS, 19), art.GOLD, 4)
    tf = ImageFont.truetype(art.SERIF_B, 52)
    w = art._tracked(d, (tx, 100), name.upper(), tf, art.CREAM, 2)
    d.text((tx + w + 18, 114), f"Chapter {ch}", font=ImageFont.truetype(art.SERIF_I, 32), fill=art.CREAM)
    d.line((X + 4, 210, X + 4 + 100, 210), fill=art.GOLD, width=3)


INDENT = {"q1": (0, 2), "q2": (1, 3), "li1": (0, 2), "li2": (1, 3), "qr": (2, 3)}   # (first line, wrapped) in steps
STEP = 30


END_LINE = ROOT / "out" / "_samples" / "end-line.wav"   # the narrator: "For more freely given resources, visit books.freely.giving."
END_BEFORE, END_AFTER = 1.0, 2.5                          # silence around it on the closing card


def with_end_line(mp3: Path, out: Path) -> float:
    """The chapter, then the closing line; returns the length of the added part."""
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(mp3), "-i", str(END_LINE), "-filter_complex",
                    f"[1:a]aresample=44100,adelay={int(END_BEFORE * 1000)}:all=1,apad=pad_dur={END_AFTER}[e];"
                    "[0:a]aresample=44100[a];[a][e]concat=n=2:v=0:a=1[out]", "-map", "[out]", "-ac", "1",
                    "-b:a", "128k", str(out)], check=True)
    line = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                 str(END_LINE)], capture_output=True, text=True, check=True).stdout)
    return END_BEFORE + line + END_AFTER


def end_card(out: Path) -> Path:
    """The closing card: where to find more."""
    img = Image.new("RGB", (W, H), art.NIGHT)
    d = ImageDraw.Draw(img)
    b = badge(200)
    img.paste(b, ((W - 200) // 2, 230), b)
    big = ImageFont.truetype(art.SERIF_B, 96)
    site = "BOOKS.FREELY.GIVING"
    sw = sum(d.textlength(c, font=big) + 6 for c in site) - 6
    art._tracked(d, ((W - sw) / 2, 500), site, big, art.GOLD, 6)
    d.line(((W - 140) // 2, 650, (W + 140) // 2, 650), fill=art.GOLD, width=3)
    small = ImageFont.truetype(art.SANS, 40)
    line = "MORE FREE CHRISTIAN RESOURCES"
    lw = sum(d.textlength(c, font=small) + 8 for c in line) - 8
    art._tracked(d, ((W - lw) / 2, 690), line, small, art.CREAM, 8)
    img.save(out, "PNG", optimize=True)
    return out


def wrap(d, idx: list, words: list, starts: dict, font) -> list:
    """[(x offset, gap above, [word indexes])]: a paragraph or poetry line starts a new line, as in print;
    poetry wraps with a hanging indent; a paragraph or stanza gets a little space above."""
    lines, cur, ind, hang, gap = [], [], 0, 0, 0
    for i in idx:
        if i in starts and (cur or lines):
            if cur:
                lines.append((ind, gap, cur))
            kind, stanza = starts[i]
            first, wrapped = INDENT.get(kind, (0, 0))
            ind, hang, cur = first * STEP, wrapped * STEP, []
            gap = int(LEAD * 0.45) if stanza or kind == "p" else 0
        elif i in starts:
            first, wrapped = INDENT.get(starts[i][0], (0, 0))
            ind, hang = first * STEP, wrapped * STEP
        test = " ".join(words[j] for j in cur + [i])
        if cur and d.textlength(test, font=font) > MAX_W - ind:
            lines.append((ind, gap, cur))
            cur, ind, gap = [], hang, 0
        cur.append(i)
    if cur:
        lines.append((ind, gap, cur))
    if lines:
        lines[0] = (lines[0][0], 0, lines[0][2])     # no space at the top of a page
    return lines


def height(lines: list) -> int:
    return sum(LEAD + g for _, g, _ in lines)


def chapter(book: str, ch: int, yt: Path) -> tuple:
    """One chapter: ([(png, seconds)], audio length, [(start, end, caption)]), times from the chapter's start."""
    name = NAMES[book]
    mp3 = yt.parent / f"{book}-{ch:03d}.mp3"
    words, starts = chapter_words(book, ch)
    times = word_times(mp3, words)
    audio_len = duration(mp3)
    sents, start = [], 0
    for i, w in enumerate(words):
        if re.search(r"[.!?][”’\"]?$", w) or i == len(words) - 1:
            sents.append((start, i + 1))
            start = i + 1

    spec = bible_art.book_art()[book]["chapters"][str(ch)] if str(ch) in (bible_art.book_art()[book].get("chapters") or {})         else bible_art.book_art()[book]["chapters"][ch]
    right = ch % 2 == 0                               # the text swaps sides each chapter
    fit_panel(spec, right)
    font = ImageFont.truetype(art.SERIF, SIZE)
    bg = base(spec, right)
    header(bg, name, ch)
    d0 = ImageDraw.Draw(bg)
    # pages hold whole sentences; each page is wrapped on its own
    pages, cur = [], []
    for si, (a, b) in enumerate(sents):
        trial = cur + [si]
        idx = list(range(sents[trial[0]][0], sents[trial[-1]][1]))
        if cur and height(wrap(d0, idx, words, starts, font)) > BOTTOM - TOP:
            pages.append(cur)
            cur = [si]
        else:
            cur = trial
    pages.append(cur)
    page_lines = []
    for pg in pages:
        idx = list(range(sents[pg[0]][0], sents[pg[-1]][1]))
        page_lines.append(wrap(d0, idx, words, starts, font))
    page_of = {si: p for p, pg in enumerate(pages) for si in pg}

    frames = yt / "_readalong" / str(ch)
    frames.mkdir(parents=True, exist_ok=True)
    title = art.engraving(ROOT / "art" / "bible" / spec["pic"], frames / "0000.png", name, "Berean Standard Bible",
                          f"Chapter {ch}", focus=tuple(spec.get("focus", (0.5, 0.5))), zoom=spec.get("zoom", 1.0),
                          credit=bible_art.book_art()[book].get("credit", ""))
    shots, cues = [(title, times[0])], []
    for si, (a, b) in enumerate(sents):
        img = bg.copy()
        d = ImageDraw.Draw(img)
        y = TOP
        for ind, gap, ln in page_lines[page_of[si]]:
            y += gap
            x = X + ind
            for i in ln:
                colour = art.CREAM if a <= i < b else READ if i < a else GREY
                d.text((x, y), words[i], font=font, fill=colour)
                x += d.textlength(words[i] + " ", font=font)
            y += LEAD
        png = frames / f"{si + 1:04d}.png"
        img.save(png, "PNG", optimize=True)
        end = times[sents[si + 1][0]] if si + 1 < len(sents) else audio_len
        shots.append((png, end - times[a]))
        # captions: the sentence in pieces of at most two 42-character lines, each timed by its first word
        k = a
        while k < b:
            n = 1
            while k + n < b and len(textwrap.wrap(" ".join(words[k:k + n + 1]), 42, break_on_hyphens=False)) <= 2:
                n += 1
            cues.append([times[k], None, "\n".join(textwrap.wrap(" ".join(words[k:k + n]), 42, break_on_hyphens=False))])
            k += n
        for c in range(len(cues) - 1):
            if cues[c][1] is None:
                cues[c][1] = cues[c + 1][0]
        cues[-1][1] = end
    print(f"  {name} {ch}: {len(sents)} sentences, {len(pages)} pages")
    return shots, audio_len, cues


def duration(path: Path) -> float:
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                 str(path)], capture_output=True, text=True, check=True).stdout)


LEAD_IN = 1.0      # quiet seconds on the first title card before the reading starts


def main() -> None:
    """python readalong.py jon -> the book's YouTube video (read-along), captions.srt and description times."""
    from youtube import stamp
    book = sys.argv[1]
    yt = ROOT / "out" / f"{SLUG}-{book}" / "youtube"
    chapters = sorted(int(p.stem.split("-")[1]) for p in yt.parent.glob(f"{book}-[0-9][0-9][0-9].mp3"))
    shots, cues, offsets, t = [], [], [], LEAD_IN
    for ch in chapters:
        s, length, c = chapter(book, ch, yt)
        if not shots:
            s[0] = (s[0][0], s[0][1] + LEAD_IN)
        shots += s
        cues += [(a + t, b + t, txt) for a, b, txt in c]
        offsets.append(0.0 if ch == chapters[0] else t)
        t += length
    closing = end_card(yt / "_readalong" / "end.png")
    line = duration(END_LINE)
    end_secs = END_BEFORE + line + END_AFTER
    shots.append((closing, end_secs))
    total = t + end_secs

    lst = yt / "_readalong" / "_list.txt"
    lst.write_text("".join(f"file '{p.as_posix()}'\nduration {d:.3f}\n" for p, d in shots)
                   + f"file '{closing.as_posix()}'\n", encoding="utf-8")
    # audio: a second of quiet, the chapters, then the closing line
    ins = ["-f", "lavfi", "-t", f"{LEAD_IN}", "-i", "anullsrc=r=44100:cl=mono"]
    for ch in chapters:
        ins += ["-i", str(yt.parent / f"{book}-{ch:03d}.mp3")]
    ins += ["-i", str(END_LINE)]
    n = len(chapters) + 2
    flt = "".join(f"[{i + 1}:a]aresample=44100,aformat=channel_layouts=mono[a{i}];" for i in range(n))   # input 0 is the pictures
    flt += f"[a{n - 1}]adelay={int(END_BEFORE * 1000)}:all=1,apad=pad_dur={END_AFTER}[e];"
    flt += "".join(f"[a{i}]" for i in range(n - 1)) + f"[e]concat=n={n}:v=0:a=1[out]"
    old = [p for p in yt.glob("*.mp4") if not p.name.startswith("readalong-")]
    mp4 = old[0] if old else yt / f"{NAMES[book]} Berean Standard Bible (Audio Bible).mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(lst), *ins,
                    "-filter_complex", flt, "-map", "0:v", "-map", "[out]", "-t", f"{total:.3f}", "-r", "10",
                    "-c:v", "libx264", "-tune", "stillimage", "-preset", "veryfast", "-crf", "24", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(mp4)], check=True)
    (yt / "captions.srt").write_text("".join(f"{i}\n{stamp(a, True)} --> {stamp(b, True)}\n{txt}\n\n"
                                             for i, (a, b, txt) in enumerate(cues, 1)), encoding="utf-8")
    desc = yt / "description.txt"
    lines = desc.read_text(encoding="utf-8").split("\n")
    k = lines.index("Chapters") + 1
    lines[k:k + len(chapters)] = [f"{stamp(o)} {NAMES[book]} {ch}" for o, ch in zip(offsets, chapters)]
    desc.write_text("\n".join(lines), encoding="utf-8")
    print(f"{mp4.name}  {total / 60:.1f} min, {mp4.stat().st_size / 1e6:.0f} MB; captions {len(cues)} cues")


if __name__ == "__main__":
    main()
