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
import bible_parts  # noqa: E402

SLUG = "berean-standard-bible"
from youtube import BIBLE_BOOKS  # noqa: E402
NAMES = {code: b["name"] for code, b in BIBLE_BOOKS.items()}

W, H = 1920, 1080
PANEL = 0.35                     # the text panel's share of the width; set per picture by fit_panel()
MIN_PANEL, MAX_LINE = 0.35, 860  # the panel never narrower than this; a text line never longer
X, TOP, BOTTOM = 70, 270, 1020
MAX_W = int(W * (PANEL - 0.035)) - X
COVER = ROOT.parent / "data/src/books/berean-standard-bible/content/cover.jpg"
SIZE, LEAD = 40, 60
G = art.ground()   # the book's section colours (art.SECTIONS): text being read, to come, read; verse numbers. main() sets it


BSB = Path("C:/code/confession/shared/data/bsb.json")   # the modified BSB master


LAYOUT = Path("C:/code/bsb-bible/data/layout.json")      # the print edition's paragraphs and poetry lines


def chapter_words(book: str, ch: int) -> tuple:
    """The chapter's words, and where a paragraph or poetry line starts: {word index: (kind, stanza)}."""
    import json
    data = json.loads(BSB.read_text(encoding="utf-8"))[book]
    layout = json.loads(LAYOUT.read_text(encoding="utf-8"))
    global VERSES, SPEAKER, CUT
    words, starts, VERSES, CUT = [], {0: ("p", 0)}, {}, set()
    offs, pos = [], 0   # each word's place in the chapter text, as the cast reads it
    for v in data[ch - 1]:
        VERSES[len(words)] = v["verse"]
        marks = layout.get(f"{book} {ch}:{v['verse']}", [])
        # a line may break inside "Edom—We" (Obadiah 1): cut the word there, after a dash
        cuts = {off for off, _, _ in marks if 0 < off < len(v["text"]) and v["text"][off - 1] == "—" and not v["text"][off].isspace()}
        spans = []   # (start, word)
        for m in re.finditer(r"\S+", v["text"]):
            at = [m.start(), *sorted(c for c in cuts if m.start() < c < m.end()), m.end()]
            spans += [(a, v["text"][a:b]) for a, b in zip(at, at[1:])]
        for off, kind, stanza in marks:
            k = next((n for n, (a, _) in enumerate(spans) if a >= off), None)
            if k is not None:
                starts[len(words) + k] = (kind, stanza)
        CUT |= {len(words) + n for n, (a, _) in enumerate(spans) if a in cuts}
        words += [w for _, w in spans]
        offs += [pos + a for a, _ in spans]
        pos += len(v["text"]) + 1
    SPEAKER = speakers(book, ch, " ".join(v["text"] for v in data[ch - 1]), words, offs)
    return words, starts


# Cast books: the sentence being read is tinted by who is speaking. Each named character keeps one
# colour in every book; types of Christ share the red letters (Michael 2026-12-06). Anyone else gets
# the colour of the voice that reads them. The narrator stays cream; an unlisted role gets OTHER.
RED = (238, 140, 128)   # red letters, as in a red-letter Bible
SPEAKER_COLOURS = {
    "god": RED, "jesus": RED,
    "man-middle": (140, 190, 245), "man-young": (150, 215, 245), "man-old": (120, 205, 190),
    "crowd": (165, 208, 130), "ruler": (190, 165, 240),
    "woman-young": (245, 170, 210), "woman-older": (235, 185, 135), "crowd-women": (215, 175, 225),
    "boaz": RED, "amos": (140, 190, 245), "hosea": (120, 205, 190),
    "esther": (250, 215, 120), "mordecai": (150, 215, 245), "haman": (200, 200, 110),
}
TYPES_OF_CHRIST = {"boaz", "joseph", "moses", "david", "melchizedek", "isaac", "jonah", "joshua"}
CHARACTER_COLOURS = {
    "ruth": (245, 170, 210), "naomi": (235, 185, 135),
    "esther": (250, 215, 120), "mordecai": (150, 215, 245), "haman": (200, 200, 110),
    "job": (140, 190, 245), "eliphaz": (120, 205, 190), "bildad": (190, 165, 240),
    "zophar": (235, 185, 135), "elihu": (230, 200, 110),
    "peter": (150, 215, 245), "paul": (190, 165, 240), "john": (120, 205, 190),
    "abraham": (235, 185, 135), "jacob": (140, 190, 245), "samuel": (120, 205, 190),
    "king saul": (190, 165, 240), "elijah": (235, 185, 135), "elisha": (150, 215, 245),
    "daniel": (150, 215, 245), "amos": (140, 190, 245), "hosea": (120, 205, 190),
    "satan": (175, 175, 175), "the kinsman-redeemer": (120, 205, 190),
}
ALIASES = {"abram": "abraham", "israel": "jacob", "simon peter": "peter", "simon": "peter",
           "saul of tarsus": "paul", "queen esther": "esther", "king david": "david",
           "joseph the son of jacob": "joseph", "the devil": "satan", "the serpent": "satan"}


def speaker_colour(r: dict) -> tuple:
    """The tint for one quotation: types of Christ red, then the character's own colour, then the voice's."""
    who = (r.get("speaker") or "").strip().lower()
    who = ALIASES.get(who, who)
    if who in TYPES_OF_CHRIST:
        return readable(RED)
    return readable(CHARACTER_COLOURS.get(who) or SPEAKER_COLOURS.get(r.get("role"), OTHER))


def readable(c: tuple) -> tuple:
    """A speaker's tint, darkened (light grounds) or lightened (deep ones) until it reads at 4.5:1."""
    target, bg = G["text"], G["page"]
    while art.contrast(c, bg) < 4.5 and c != target:
        c = art.mix(c, target, 0.15) if art.contrast(art.mix(c, target, 0.15), bg) > art.contrast(c, bg) else target
    return c


OTHER = (200, 190, 175)
SPEAKER = {}   # word index -> colour, for quoted words in a cast book


def speakers(book: str, ch: int, text: str, words: list, offs: list) -> dict:
    """{word index: role} from the cast's tags (cached; no new requests), for books with character voices."""
    import yaml
    from ab import cast
    cfg = (yaml.safe_load((ROOT / "books" / f"{SLUG}.yaml").read_text(encoding="utf-8")) or {}).get("cast") or {}
    if book not in (cfg.get("books") or []):
        return {}
    runs, _ = cast.runs_for(book, ch, f"{NAMES[book]} {ch}", text, cfg, log=lambda *a: None)
    spans, depth, start = [], 0, None   # where each quotation run sits, found the way cast.split finds it
    for k, c in enumerate(text):
        if c == cast.OPEN:
            depth += 1
            if depth == 1:
                start = k + 1
        elif c == cast.CLOSE and depth:
            depth -= 1
            if depth == 0 and text[start:k].strip():
                spans.append((start, k))
    if depth and text[start:].strip():
        spans.append((start, len(text)))
    quotes = [r for r in runs if r["q"]]
    out = {}
    for (a, b), r in zip(spans, quotes):
        if r.get("role", "narrator") == "narrator":
            continue
        for i, o in enumerate(offs):
            first = o + next((n for n, c in enumerate(words[i]) if c.isalnum()), 0)
            if a <= first < b:
                out[i] = speaker_colour(r)
    return out


CUT = set()   # words cut from the one before, after a dash: no space between them in the captions


def caption(words: list, a: int, b: int) -> str:
    return "".join(("" if i == a or i in CUT else " ") + words[i] for i in range(a, b))


VERSES = {}   # word index -> verse number, for the chapter being drawn


def verse_mark(i: int, font) -> str:
    return f"{VERSES[i]}" if i in VERSES else ""


def num_font(font):
    return ImageFont.truetype(art.SANS.replace("segoeui.ttf", "segoeuib.ttf"), int(font.size * 0.85))


def word_w(d, i: int, words: list, font) -> float:
    """A word's width, with its verse number in front when it begins a verse."""
    w = d.textlength(words[i], font=font)
    if i in VERSES:
        w += d.textlength(verse_mark(i, font), font=num_font(font)) + 12
    return w


def word_times(mp3: Path, known: list) -> list:
    """Start time of each known word: Whisper's words matched to the text, gaps filled in between.
    Kept beside the chapter (_times/) so a layout change doesn't need Whisper again."""
    import hashlib
    import json
    key = hashlib.sha1((f"{mp3.stat().st_size}:{mp3.stat().st_mtime_ns}\n" + " ".join(known)).encode("utf-8")).hexdigest()[:16]
    cache = mp3.parent / "_times" / f"{mp3.stem}-{key}.json"
    if cache.exists():
        times = json.loads(cache.read_text(encoding="utf-8"))
        if not isinstance(times, dict):   # cached before tail(): hear the ending again once
            kk = [(check.words(w) or [""])[0] for w in known]
            times = {"tail": 1, "times": tail(mp3, known, kk, relisten(mp3, known, kk, list(times)))}
            cache.write_text(json.dumps(times), encoding="utf-8")
        if times.get("snap") != 1:
            times = {"tail": 1, "snap": 1, "times": snap(mp3, times["times"])}
            cache.write_text(json.dumps(times), encoding="utf-8")
        return times["times"]
    times = snap(mp3, _word_times(mp3, known))
    cache.parent.mkdir(exist_ok=True)
    cache.write_text(json.dumps({"tail": 1, "snap": 1, "times": times}), encoding="utf-8")
    return times


def snap(mp3: Path, times: list) -> list:
    """A word Whisper hears but gives no length to gets stamped in the silence after it ("Amen." in Our Sin,
    His Mercy 5 lit 0.8 s late, after it was over, 2026-12-10). A word whose time falls in silence moves forward
    to speech starting within 0.6 s, or else back to the start of the stretch of speech it sat after, when that
    stretch follows a pause and starts well after the word before."""
    import numpy as np
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(mp3), "-ac", "1", "-ar", "16000", "-f", "s16le", "-"],
                         capture_output=True, check=True).stdout
    a = np.frombuffer(raw, "<i2").astype(np.float32)
    fr = 320   # 20 ms frames
    rms = np.sqrt((a[: len(a) // fr * fr].reshape(-1, fr) ** 2).mean(axis=1))
    loud = rms > 0.05 * np.percentile(rms, 95)
    n = len(loud)
    times = list(times)
    for i, t in enumerate(times):
        k = min(n - 1, max(0, int(t * 50)))
        if loud[k:k + 4].any():   # speech within 80 ms: leave it
            continue
        nxt = next((j for j in range(k, min(n, k + 30)) if loud[j]), None)
        if nxt is not None:
            times[i] = nxt / 50
            continue
        if i == 0:
            continue
        j = k
        while j > 0 and not loud[j]:
            j -= 1
        while j > 0 and loud[j - 1]:
            j -= 1
        if j / 50 - times[i - 1] >= 0.25 and j >= 8 and not loud[j - 8:j].any():
            times[i] = j / 50
    return times


def _word_times(mp3: Path, known: list) -> list:
    segs, _ = check.model("en").transcribe(str(mp3), word_timestamps=True, beam_size=5)
    heard = [(w.word, w.start) for s in segs for w in s.words]
    hk = [check.words(w)[0] if check.words(w) else "" for w, _ in heard]
    kk = [(check.words(w) or [""])[0] for w in known]
    times = [None] * len(known)
    for a, b, n in difflib.SequenceMatcher(None, kk, hk, autojunk=False).get_matching_blocks():
        for i in range(n):
            times[a + i] = heard[b + i][1]
    fill(times, duration(mp3))
    return tail(mp3, known, kk, relisten(mp3, known, kk, times))


def fill(times: list, end: float = None) -> None:
    last = 0.0
    for i, t in enumerate(times):   # unmatched words: halfway between their matched neighbours
        if t is None:
            nxt = next((times[j] for j in range(i + 1, len(times)) if times[j] is not None), None)
            if nxt is None:   # unheard words at the end: spread over the rest of the audio, not crammed after the last one
                n = len(times) - i
                step = max(0.2, ((end or 0) - 1.5 - last) / (n + 1)) if end else 0.2
                for k in range(n):
                    times[i + k] = last + step * (k + 1)
                return
            times[i] = last + (nxt - last) * 0.5
        last = times[i]


def tail(mp3: Path, known: list, kk: list, times: list) -> list:
    """Whisper over a whole chapter drifts most at the end (the prayer, memory verse and reference), so the last
    words, back to a sentence start, are heard again on their own (Our Sin, His Mercy 3 and 8). Whisper may drop
    a short line from one clip and keep it from another, so three starting points are tried and the best kept."""
    import subprocess
    import tempfile
    end = duration(mp3)
    best = None
    a = max(0, len(times) - 12)
    while a > 0 and len(times) - a < 60 and not re.search(r"[.!?][”’\")]*$", known[a - 1]):
        a -= 1
    for lead in (0.3, 1.5, 4.0):
        t0 = max(0.0, times[max(0, a - 2)] - lead)
        with tempfile.TemporaryDirectory() as tmp:
            clip = Path(tmp) / "clip.wav"
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{t0:.2f}", "-i", str(mp3),
                            "-ac", "1", "-ar", "16000", str(clip)], check=True)
            segs, _ = check.model("en").transcribe(str(clip), word_timestamps=True, beam_size=5)
            heard = [(w.word, w.start + t0) for s in segs for w in s.words]
        hk = [check.words(w)[0] if check.words(w) else "" for w, _ in heard]
        new = [None] * (len(times) - a)
        for x, y, n in difflib.SequenceMatcher(None, kk[a:], hk, autojunk=False).get_matching_blocks():
            for k in range(n):
                new[x + k] = heard[y + k][1]
        got = sum(t is not None for t in new)
        if got >= len(new) // 2 and (best is None or got / len(new) > best[0]):
            best = (got / len(new), a, new)
    if best is None:
        return times
    _, a, new = best
    times = list(times)
    for k, t in enumerate(new):
        times[a + k] = t
    for k in range(a + 1, len(times)):   # keep the times in order
        if times[k] is not None and times[k - 1] is not None and times[k] < times[k - 1]:
            times[k] = None
    fill(times, end)
    return times


def relisten(mp3: Path, known: list, kk: list, times: list) -> list:
    """Whisper over a whole chapter sometimes loses its place near the end and stamps a run of words at one
    moment (Our Sin, His Mercy 16: the memory verse lit 4 s late, then all at once). Each run of 5+ words read
    faster than 8 a second is heard again on its own, from the last good word to the next one (or the end)."""
    import subprocess
    import tempfile
    end = duration(mp3)
    i = 0
    while i < len(times) - 1:
        j = i
        while j + 1 < len(times) and times[j + 1] - times[j] < 0.125:
            j += 1
        if j - i >= 4:
            a = max(0, i - 1)
            b = j + 1
            # the words just before the run are often stretched over its missing time: hear the whole sentence
            while a > 0 and i - a < 40 and not re.search(r"[.!?][”’\")]*$", known[a - 1]):
                a -= 1
            t0 = max(0.0, times[max(0, a - 2)] - 0.3)   # Whisper pins the first word it hears to the clip start
            t1 = times[b] + 0.5 if b < len(times) else end
            with tempfile.TemporaryDirectory() as tmp:
                clip = Path(tmp) / "clip.wav"
                subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{t0:.2f}", "-to", f"{t1:.2f}", "-i", str(mp3),
                                "-ac", "1", "-ar", "16000", str(clip)], check=True)
                segs, _ = check.model("en").transcribe(str(clip), word_timestamps=True, beam_size=5)
                heard = [(w.word, w.start + t0) for s in segs for w in s.words]
            hk = [check.words(w)[0] if check.words(w) else "" for w, _ in heard]
            new = [None] * (b - a)
            for x, y, n in difflib.SequenceMatcher(None, kk[a:b], hk, autojunk=False).get_matching_blocks():
                for k in range(n):
                    new[x + k] = heard[y + k][1]
            if sum(t is not None for t in new) >= (b - a) // 2:
                for k, t in enumerate(new):
                    times[a + k] = t
                for k in range(a + 1, min(b + 1, len(times))):   # keep the times in order
                    if times[k] is not None and times[k - 1] is not None and times[k] < times[k - 1]:
                        times[k] = None
                fill(times)
        i = j + 1
    return times


def fit_panel(spec: dict, right: bool) -> None:
    """The picture takes its full height (up to 65% of the width); the text panel takes the rest.
    A wide panel gets larger type, with lines kept to a readable length."""
    global PANEL, X, MAX_W, SIZE, LEAD
    src = Image.open(ROOT / "art" / "bible" / spec["pic"])
    pic_w = min(H * src.width / src.height, W * (1 - MIN_PANEL) - int(H * 0.04)) + int(H * 0.04)
    PANEL = max(MIN_PANEL, 1 - pic_w / W)
    pw, margin = int(W * PANEL), 70
    SIZE, LEAD = (46, 68) if pw >= 900 else (40, 60)
    MAX_W = min(pw - 2 * margin, MAX_LINE)
    X = (W - pw + margin) if right else margin


def base(spec: dict, right: bool = False) -> Image.Image:
    """The whole engraving, uncropped, on the right of the text panel, scaled to fit its area and flush with
    the right edge of the frame (Michael, 2026-12-27)."""
    src = Image.open(ROOT / "art" / "bible" / spec["pic"]).convert("L")
    pad = int(H * 0.04)                               # between text and picture: it runs the full height, to the edge
    aw, ah = W - int(W * PANEL) - pad, H
    scale = min(aw / src.width, ah / src.height)
    pic = src.resize((int(src.width * scale), int(src.height * scale)), Image.LANCZOS)
    pic = ImageOps.colorize(ImageOps.autocontrast(pic, cutoff=1), black=art.NIGHT, white=art.CREAM, mid=(118, 102, 80))
    canvas = Image.new("RGB", (W, H), G["page"])
    canvas.paste(pic, (0 if right else W - pic.width, (ah - pic.height) // 2))
    return canvas


ART = ROOT / "art"                         # nature/ is the shared photo library (index.json); the JPGs are not in git
PHOTO_PANEL = 0.36                         # the text panel's share of the width beside a photo


PHOTO_BOOKS = {"psa": "psalms", "sng": "song"}  # books whose chapters show nature photos (art/<folder>/picks.json)


def photos(book: str, ch: int) -> list:
    """The chapter's photos in verse order (books in PHOTO_BOOKS), or [] for the engraving."""
    import json
    folder = PHOTO_BOOKS.get(book)
    f = ART / folder / "picks.json" if folder else None
    if not f or not f.exists():
        return []
    got = json.loads(f.read_text(encoding="utf-8")).get(f"{ch:03d}") or []
    got = [got] if isinstance(got, dict) else got
    got = [dict(p, **{"from": p.get("from", 1), "pic": p["pic"] if "/" in p["pic"] else folder + "/" + p["pic"]}) for p in got]
    got = [p for p in got if (ART / p["pic"]).exists()]
    return sorted(got, key=lambda p: p["from"])


def fit_fixed(panel: float) -> None:
    """A fixed text panel (photos fill the rest, cropped)."""
    global PANEL, X, MAX_W, SIZE, LEAD
    PANEL = panel
    pw, margin = int(W * PANEL), 70
    SIZE, LEAD = (46, 68) if pw >= 900 else (40, 60)
    MAX_W = min(pw - 2 * margin, MAX_LINE)
    X = margin


def base_photo(p: dict) -> Image.Image:
    """The photo in full colour, cropped to fill everything right of the text panel, with where it was
    taken in small italic type at the bottom right (Michael 2026-12-11)."""
    from PIL import ImageFilter
    src = Image.open(ART / p["pic"]).convert("RGB")
    x0 = int(W * PANEL)
    pic = ImageOps.fit(src, (W - x0, H), Image.LANCZOS, centering=tuple(p.get("focus", (0.5, 0.5))))
    canvas = Image.new("RGB", (W, H), G["page"])
    canvas.paste(pic, (x0, 0))
    if p.get("caption"):
        f = ImageFont.truetype(art.SERIF_I, 22)
        d = ImageDraw.Draw(canvas)
        xy = (W - 28 - d.textlength(p["caption"], font=f), H - 46)
        sh = Image.new("L", (W, H), 0)
        ImageDraw.Draw(sh).text(xy, p["caption"], font=f, fill=200)
        canvas.paste((0, 0, 0), (0, 0), sh.filter(ImageFilter.GaussianBlur(3)))
        d.text(xy, p["caption"], font=f, fill=(240, 234, 220))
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


def header(img: Image.Image, name: str, ch) -> None:
    d = ImageDraw.Draw(img)
    size = 108
    b = badge(size)
    img.paste(b, (X, 64), b)
    tx = X + size + 26
    art._tracked(d, (tx + 2, 74), "BEREAN STANDARD BIBLE", ImageFont.truetype(art.SANS, 19), G["page_accent"], 4)
    cf = ImageFont.truetype(art.SERIF_I, 32)
    label = f"Chapter {ch}" if ch else ""
    room = X + MAX_W - tx - (d.textlength(label, font=cf) + 18 if label else 0)
    size_t = 52                                        # long names (Lamentations) shrink to fit the panel
    while size_t > 30 and d.textlength(name.upper(), font=ImageFont.truetype(art.SERIF_B, size_t)) + len(name) * 2 > room:
        size_t -= 2
    tf = ImageFont.truetype(art.SERIF_B, size_t)
    w = art._tracked(d, (tx, 100 + (52 - size_t) // 2), name.upper(), tf, G["text"], 2)
    if label:
        d.text((tx + w + 18, 114), label, font=cf, fill=G["text"])
    d.line((X + 4, 210, X + 4 + 100, 210), fill=G["page_accent"], width=3)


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
    img = Image.new("RGB", (W, H), G["bg"])
    d = ImageDraw.Draw(img)
    b = badge(200)
    img.paste(b, ((W - 200) // 2, 230), b)
    big = ImageFont.truetype(art.SERIF_B, 96)
    site = "BOOKS.FREELY.GIVING"
    sw = sum(d.textlength(c, font=big) + 6 for c in site) - 6
    art._tracked(d, ((W - sw) / 2, 500), site, big, G["text"], 6)
    d.line(((W - 140) // 2, 650, (W + 140) // 2, 650), fill=G["accent"], width=3)
    small = ImageFont.truetype(art.SANS, 40)
    line = "MORE FREE CHRISTIAN RESOURCES"
    lw = sum(d.textlength(c, font=small) + 8 for c in line) - 8
    art._tracked(d, ((W - lw) / 2, 690), line, small, G["text"], 8)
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
        space = d.textlength(" ", font=font)
        if cur and sum(word_w(d, j, words, font) for j in cur + [i]) + space * len(cur) > MAX_W - ind:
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


def chapter(book: str, ch: int, yt: Path, single: bool = False) -> tuple:
    """One chapter: ([(png, seconds)], audio length, [(start, end, caption)]), times from the chapter's start."""
    name = NAMES[book]
    mp3 = yt.parent / f"{book}-{ch:03d}.mp3"
    words, starts = chapter_words(book, ch)
    pad = chapter_pad(mp3, words)
    times = [t + pad for t in word_times(mp3, words)]   # the chapter's audio starts after `pad` seconds of quiet
    audio_len = duration(mp3) + pad
    sents, start = [], 0
    for i, w in enumerate(words):
        # a new verse also starts a new highlight: a genealogy (Ruth 4:18-22) is one sentence of commas
        if re.search(r"[.!?][”’\"]*$", w) or i + 1 in VERSES or i == len(words) - 1:
            sents.append((start, i + 1))
            start = i + 1

    shots_photos = photos(book, ch)
    right = False                                     # text always on the left, picture on the right
    if shots_photos:   # Psalms: nature photos in full colour, several a psalm, each from its first verse
        fit_fixed(PHOTO_PANEL)
        bgs = []
        for p in shots_photos:
            b_ = base_photo(p)
            header(b_, name, None if single else ch)
            bgs.append((p["from"], b_))
        spec = {"pic": str(ART / shots_photos[0]["pic"]), "focus": shots_photos[0].get("focus", (0.5, 0.5))}
        bart = {"credit": shots_photos[0]["caption"]}
    else:
        bart = bible_art.book_art()[book]
        chs = bart.get("chapters") or {}
        spec = chs.get(str(ch)) or chs.get(ch) or bart["thumb"]   # a chapter's own picture, else the book's
        fit_panel(spec, right)
        b_ = base(spec, right)
        header(b_, name, None if single else ch)
        bgs = [(0, b_)]
    font = ImageFont.truetype(art.SERIF, SIZE)
    bg = bgs[0][1]
    verse_at = {}   # word index -> its verse number
    v = 1
    for i in range(len(words)):
        v = VERSES.get(i, v)
        verse_at[i] = v

    def bg_for(si: int) -> Image.Image:
        v_ = verse_at[sents[si][0]]
        return [b_ for f, b_ in bgs if f <= v_][-1] if any(f <= v_ for f, _ in bgs) else bgs[0][1]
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
                          "Audio Bible" if single else f"Chapter {ch}", focus=tuple(spec.get("focus", (0.5, 0.5))), zoom=spec.get("zoom", 1.0),
                          credit=bart.get("credit", ""), g=G, colour=bool(shots_photos))
    shots, cues = [(title, times[0], f"title-{ch}")], []
    for si, (a, b) in enumerate(sents):
        img = bg_for(si).copy()
        d = ImageDraw.Draw(img)
        y = TOP
        for ind, gap, ln in page_lines[page_of[si]]:
            y += gap
            x = X + ind
            for i in ln:
                colour = (SPEAKER[i] if i in SPEAKER else G["text"]) if a <= i < b else G["read"] if i < a else G["soon"]
                if i in VERSES:   # bold gold verse number, nearly the text size
                    nf = num_font(font)
                    d.text((x, y + 1), verse_mark(i, font), font=nf, fill=G["num"] if i >= a else G["dim_num"])
                    x += d.textlength(verse_mark(i, font), font=nf) + 12
                d.text((x, y), words[i], font=font, fill=colour)
                x += d.textlength(words[i] + " ", font=font)
            y += LEAD
        png = frames / f"{si + 1:04d}.png"
        img.save(png, "PNG", optimize=True)
        end = times[sents[si + 1][0]] if si + 1 < len(sents) else audio_len
        shots.append((png, end - times[a], f"page-{ch}-{page_of[si]}"))
        # captions: the sentence in pieces of at most two 42-character lines, each timed by its first word
        k = a
        while k < b:
            n = 1
            while k + n < b and len(textwrap.wrap(caption(words, k, k + n + 1), 42, break_on_hyphens=False)) <= 2:
                n += 1
            cues.append([times[k], None, "\n".join(textwrap.wrap(caption(words, k, k + n), 42, break_on_hyphens=False))])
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


FADE, FADE_STEPS = 0.6, 8   # seconds, frames: one scene melts into the next


def with_fades(shots: list, folder: Path) -> list:
    """Where the scene changes (title card, a new page, the next chapter, the closing card), the next one
    fades in over the last FADE seconds of the one before. The changes still land on the same moment."""
    folder.mkdir(parents=True, exist_ok=True)
    out = []
    for n, (png, dur, scene) in enumerate(shots):
        nxt = shots[n + 1] if n + 1 < len(shots) else None
        if not nxt or nxt[2] == scene:
            out.append((png, dur, scene))
            continue
        f = min(FADE, dur / 2)
        out.append((png, dur - f, scene))
        a, b = Image.open(png).convert("RGB"), Image.open(nxt[0]).convert("RGB")
        page_turn = scene.startswith("page-") and nxt[2].rsplit("-", 1)[0] == scene.rsplit("-", 1)[0]
        dark = Image.new("RGB", a.size, G["page"])
        for k in range(1, FADE_STEPS + 1):
            mid = folder / f"{n:04d}-{k}.png"
            x = k / (FADE_STEPS + 1)
            if page_turn:            # same picture, new page: the text melts into the next
                img = Image.blend(a, b, x)
            elif x < 0.5:            # a new scene: fade out to dark ...
                img = Image.blend(a, dark, x * 2)
            else:                    # ... and in again
                img = Image.blend(dark, b, x * 2 - 1)
            img.save(mid, "PNG")
            out.append((mid, f / FADE_STEPS, scene))
    return out


LEAD_IN = 1.0      # quiet seconds on the first title card before the reading starts
TITLE_HOLD = 2.0   # every chapter card is fully shown this long before it fades into the text


def chapter_pad(mp3: Path, words: list) -> float:
    """Quiet added before a chapter's audio so its title card holds TITLE_HOLD seconds, then fades."""
    return max(0.0, TITLE_HOLD + FADE - word_times(mp3, words)[0])


# ffmpeg's concat reader drops the last picture's time, so the end card vanished (Ruth 8.8 s, Our Sin,
# His Mercy 5 s) when the output -r did the frame rate: the fps filter keeps it, and -t cuts the video at its true length.
HOLD = "[0:v]fps=24,tpad=stop_mode=clone:stop_duration=60[v];"


URLS = ("BOOKS.FREELY.GIVING", "CONFESS.CATECHIZE.ING")   # small, bottom right, on every video, by turns (Michael, 2026-12-27)
URL_SECS, URL_FADE = 60, 0.6


def url_loop(folder: Path) -> Path:
    """The site addresses as a small see-through clip, each shown for a minute; ffmpeg repeats it over the video."""
    from PIL import ImageFilter
    f, gap, pad = ImageFont.truetype(art.SANS.replace("segoeui.ttf", "segoeuib.ttf"), 24), 3, 14
    probe = ImageDraw.Draw(Image.new("L", (1, 1)))
    wide = [sum(probe.textlength(c, font=f) + gap for c in u) - gap for u in URLS]
    size = (int(max(wide)) + 2 * pad + 1) // 2 * 2, 60
    ins, flt = [], ""
    for k, (u, w) in enumerate(zip(URLS, wide)):
        xy = (size[0] - pad - w, 12)
        sh = Image.new("L", size, 0)
        art._tracked(ImageDraw.Draw(sh), xy, u, f, 255, gap)
        sh = sh.filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.GaussianBlur(4))
        img = Image.new("RGBA", size, (0, 0, 0, 0))
        img.putalpha(sh)
        art._tracked(ImageDraw.Draw(img), xy, u, f, art.CREAM + (255,), gap)
        png = folder / f"url-{k}.png"
        img.save(png)
        ins += ["-loop", "1", "-framerate", "24", "-t", str(URL_SECS), "-i", str(png)]
        flt += (f"[{k}:v]format=rgba,fade=t=in:d={URL_FADE}:alpha=1,"
                f"fade=t=out:st={URL_SECS - URL_FADE}:d={URL_FADE}:alpha=1[u{k}];")
    mov = folder / "urls.mov"
    subprocess.run(["ffmpeg", "-y", "-v", "error", *ins, "-filter_complex",
                    flt + "".join(f"[u{k}]" for k in range(len(URLS))) + f"concat=n={len(URLS)}:v=1:a=0[v]",
                    "-map", "[v]", "-c:v", "png", "-pix_fmt", "rgba", str(mov)], check=True)
    return mov


def with_urls(k: int, until: float, right: int, bottom: int) -> str:
    """HOLD, then the addresses from input k with this much room right and below, gone before the closing card."""
    return (HOLD.replace("[v];", "[pics];")
            + f"[{k}:v]fade=t=out:st={until - FADE:.3f}:d={FADE / 2}:alpha=1[urls];"
            + f"[pics][urls]overlay=W-w-{right}:H-h-{bottom}:eof_action=pass:format=auto,format=yuv420p[v];")


def frame_list(shots: list, fps: int = 24) -> str:
    """The concat list, each picture's time rounded on the running total to whole frames. Rounded one by
    one, the 0.075 s fade steps each lost a part-frame and the end card fell off (Our Sin, His Mercy: 5 s)."""
    out, t, done = [], 0.0, 0
    for p, d, _ in shots:
        t += d
        n = round(t * fps) - done
        if n > 0:
            out.append(f"file '{p.as_posix()}'\nduration {n / fps:.6f}\n")
            done += n
    return "".join(out)


def main() -> None:
    """python readalong.py jon (or a part: psa-1-41) -> the YouTube video (read-along), captions.srt and description times."""
    from youtube import stamp
    global G
    part = bible_parts.get(sys.argv[1])
    book = part.book
    G = art.ground(book)
    yt = ROOT / "out" / f"{SLUG}-{part.code}" / "youtube"
    chapters = sorted(int(p.stem.split("-")[1]) for p in yt.parent.glob(f"{book}-[0-9][0-9][0-9].mp3"))
    shots, cues, offsets, t = [], [], [], LEAD_IN
    for ch in chapters:
        s, length, c = chapter(book, ch, yt, single=len(chapters) == 1)
        if not shots:
            s[0] = (s[0][0], s[0][1] + LEAD_IN, s[0][2])
        shots += s
        cues += [(a + t, b + t, txt) for a, b, txt in c]
        offsets.append(0.0 if ch == chapters[0] else t)
        t += length
    closing = end_card(yt / "_readalong" / "end.png")
    line = duration(END_LINE)
    end_secs = END_BEFORE + line + END_AFTER
    shots.append((closing, end_secs, "end"))
    shots = with_fades(shots, yt / "_readalong" / "fade")
    total = t + end_secs

    lst = yt / "_readalong" / "_list.txt"
    lst.write_text(frame_list(shots)
                   + f"file '{closing.as_posix()}'\n", encoding="utf-8")
    # audio: a second of quiet, each chapter after its title-card quiet, then the closing line
    ins = ["-f", "lavfi", "-t", f"{LEAD_IN}", "-i", "anullsrc=r=44100:cl=mono"]
    pads = []
    for ch in chapters:
        mp3 = yt.parent / f"{book}-{ch:03d}.mp3"
        ins += ["-i", str(mp3)]
        pads.append(chapter_pad(mp3, chapter_words(book, ch)[0]))
    ins += ["-i", str(END_LINE)]
    urls = ["-stream_loop", "-1", "-t", f"{t:.3f}", "-i", str(url_loop(yt / "_readalong"))]
    n = len(chapters) + 2
    flt = "".join(f"[{i + 1}:a]aresample=44100,aformat=channel_layouts=mono"
                  + (f",adelay={int(pads[i - 1] * 1000)}:all=1" if 1 <= i <= len(chapters) and pads[i - 1] else "")
                  + f"[a{i}];" for i in range(n))   # input 0 is the pictures; chapters get their title-card quiet
    flt += f"[a{n - 1}]adelay={int(END_BEFORE * 1000)}:all=1,apad=pad_dur={END_AFTER}[e];"
    flt += "".join(f"[a{i}]" for i in range(n - 1)) + f"[e]concat=n={n}:v=0:a=1[out]"
    mp4 = yt / f"{part.name} - BSB Audiobook & Readalong.mp4"   # named as the YouTube title
    for p in yt.glob("*.mp4"):
        if p != mp4 and not p.name.startswith("readalong-"):
            p.unlink()
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(lst), *ins, *urls,
                    "-filter_complex", with_urls(n + 1, t, 14, 36) + flt, "-map", "[v]", "-map", "[out]", "-t", f"{total:.3f}", "-r", "24",
                    "-c:v", "libx264", "-tune", "stillimage", "-g", "1200", "-preset", "medium", "-crf", "28", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(mp4)], check=True)
    (yt / "captions.srt").write_text("".join(f"{i}\n{stamp(a, True)} --> {stamp(b, True)}\n{txt}\n\n"
                                             for i, (a, b, txt) in enumerate(cues, 1)), encoding="utf-8")
    desc = yt / "description.txt"
    lines = desc.read_text(encoding="utf-8").split("\n")
    k = lines.index("Chapters") + 1
    lines[k:k + len(chapters)] = [f"{stamp(o)} {NAMES[book]}" + ("" if len(chapters) == 1 else f" {ch}")
                                  for o, ch in zip(offsets, chapters)]
    desc.write_text("\n".join(lines), encoding="utf-8")
    print(f"{mp4.name}  {total / 60:.1f} min, {mp4.stat().st_size / 1e6:.0f} MB; captions {len(cues)} cues")


if __name__ == "__main__":
    main()
