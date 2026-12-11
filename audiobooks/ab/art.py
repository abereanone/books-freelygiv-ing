"""Artwork made from a book's cover.

square()  3000x3000 podcast art (Apple, Spotify, Amazon need square, 1400-3000 px; the covers
          are portrait): the cover, sharp, over a blurred and darkened copy of itself, with a
          small "Audiobook" line underneath.
frame()   1920x1080 video card: cover on the left, book title on the right, and the current
          chapter title under it. One per chapter; the YouTube video shows each in turn.
"""
from __future__ import annotations

import textwrap
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

FONTS = Path("C:/Windows/Fonts")
SERIF, SERIF_B, SERIF_I = (str(FONTS / f) for f in ("georgia.ttf", "georgiab.ttf", "georgiai.ttf"))
SANS = str(FONTS / "segoeui.ttf")
INK, MUTED, PAPER = (26, 26, 26), (107, 107, 107), (250, 247, 240)
LABEL = {"en": "AUDIOBOOK", "es": "AUDIOLIBRO"}


def _backdrop(cover: Image.Image, size: tuple) -> Image.Image:
    bg = ImageOps.fit(cover, size, Image.LANCZOS)
    bg = bg.filter(ImageFilter.GaussianBlur(max(size) // 40))
    return ImageEnhance.Brightness(bg).enhance(0.45)


def _shadow(canvas: Image.Image, box: tuple, radius: int) -> None:
    x0, y0, x1, y1 = box
    sh = Image.new("L", canvas.size, 0)
    ImageDraw.Draw(sh).rectangle((x0 + radius // 3, y0 + radius // 2, x1 + radius // 3, y1 + radius // 2), fill=150)
    sh = sh.filter(ImageFilter.GaussianBlur(radius))
    canvas.paste(Image.new("RGB", canvas.size, (0, 0, 0)), (0, 0), sh)


def square(cover_path: Path, out: Path, lang: str = "en", size: int = 3000) -> Path:
    cover = Image.open(cover_path).convert("RGB")
    canvas = _backdrop(cover, (size, size))
    h = int(size * 0.76)
    w = int(cover.width * h / cover.height)
    if w > size * 0.8:
        w = int(size * 0.8)
        h = int(cover.height * w / cover.width)
    x, y = (size - w) // 2, int(size * 0.07)
    _shadow(canvas, (x, y, x + w, y + h), size // 60)
    canvas.paste(cover.resize((w, h), Image.LANCZOS), (x, y))
    d = ImageDraw.Draw(canvas)
    f = ImageFont.truetype(SANS, size // 34)
    label = LABEL.get(lang, LABEL["en"])
    spaced = " ".join(label)  # letter-spaced caps
    tw = d.textlength(spaced, font=f)
    d.text(((size - tw) / 2, y + h + (size - y - h) * 0.34), spaced, font=f, fill=(240, 236, 226))
    out.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out, "JPEG", quality=88, optimize=True, progressive=True)
    return out


def _fit_text(d, text: str, font_path: str, max_w: int, start: int, min_size: int, max_lines: int):
    size = start
    while size >= min_size:
        f = ImageFont.truetype(font_path, size)
        avg = d.textlength("abcdefghijklmnopqrstuvwxyz", font=f) / 26
        lines = textwrap.wrap(text, width=max(8, int(max_w / avg)))
        if len(lines) <= max_lines and all(d.textlength(ln, font=f) <= max_w for ln in lines):
            return f, lines
        size -= 4
    f = ImageFont.truetype(font_path, min_size)
    avg = d.textlength("abcdefghijklmnopqrstuvwxyz", font=f) / 26
    lines = textwrap.wrap(text, width=max(8, int(max_w / avg)))[:max_lines]
    return f, lines


def frame(cover_path: Path, out: Path, title: str, author: str, chapter: str,
          size: tuple = (1920, 1080)) -> Path:
    W, H = size
    cover = Image.open(cover_path).convert("RGB")
    canvas = Image.new("RGB", size, PAPER)
    ch = int(H * 0.78)
    cw = int(cover.width * ch / cover.height)
    cx, cy = int(W * 0.07), (H - ch) // 2
    _shadow(canvas, (cx, cy, cx + cw, cy + ch), 18)
    canvas.paste(cover.resize((cw, ch), Image.LANCZOS), (cx, cy))
    d = ImageDraw.Draw(canvas)
    tx = cx + cw + int(W * 0.06)
    max_w = W - tx - int(W * 0.06)
    tf, tlines = _fit_text(d, title, SERIF_B, max_w, 76, 44, 3)
    af = ImageFont.truetype(SERIF_I, 38)
    cf, clines = _fit_text(d, chapter, SERIF, max_w, 56, 34, 4)
    line_h = lambda f: int(f.size * 1.22)  # noqa: E731
    block = len(tlines) * line_h(tf) + (line_h(af) if author else 0) + 70 + len(clines) * line_h(cf)
    y = (H - block) // 2
    for ln in tlines:
        d.text((tx, y), ln, font=tf, fill=INK)
        y += line_h(tf)
    if author:
        d.text((tx, y + 6), author, font=af, fill=MUTED)
        y += line_h(af)
    y += 30
    d.line((tx, y, tx + 120, y), fill=(190, 182, 166), width=3)
    y += 40
    for ln in clines:
        d.text((tx, y), ln, font=cf, fill=INK)
        y += line_h(cf)
    out.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out, "PNG", optimize=True)
    return out


# --- Bible books: an engraving card (Doré, public domain) -----------------------------------
NIGHT, CREAM, GOLD, DIM = (16, 18, 22), (240, 230, 208), (201, 164, 92), (150, 140, 120)


# Bible videos: each section of the Bible has its own ground colour (Michael 2026-12-10), so a viewer can
# tell at a glance where a book sits. Light grounds take dark ink, deep ones cream; each pair reads at 4.9:1 or more.
SECTIONS = [
    ("gen exo lev num deu", "#9A3F2E"),                  # Law: brick
    ("jos jdg rut", "#E0B03E"),                          # History I: mustard
    ("1sa 2sa 1ki 2ki 1ch 2ch", "#55682A"),              # History II: olive
    ("ezr neh est", "#D7895A"),                          # Return: apricot
    ("job", "#4F5F72"),                                  # Job: slate
    ("psa", "#2F5DA8"),                                  # Psalms: royal blue
    ("pro ecc sng", "#A9C394"),                          # Wisdom: sage
    ("isa jer lam ezk dan", "#17625F"),                  # Major prophets: teal
    ("hos jol amo oba jon mic nah hab zep hag zec mal", "#7FB5DE"),   # Minor prophets: sky
    ("mat mrk luk jhn", "#A8323E"),                      # Gospels: crimson
    ("act", "#2F6E45"),                                  # Acts: green
    ("rom 1co 2co gal eph php col 1th 2th", "#3E4A9A"),  # Paul to churches: indigo
    ("1ti 2ti tit phm", "#B7A8E0"),                      # Paul to pastors: lavender
    ("heb jas 1pe 2pe 1jn 2jn 3jn jud", "#E8914A"),      # General letters: orange
    ("rev", "#6B3F8F"),                                  # Revelation: purple
]
INK = (28, 24, 20)
LIGHT_GOLD, DARK_GOLD = (240, 204, 128), (96, 60, 18)


def _lum(c) -> float:
    f = lambda v: (v / 255) / 12.92 if v / 255 <= 0.03928 else ((v / 255 + 0.055) / 1.055) ** 2.4
    return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2])


def contrast(a, b) -> float:
    hi, lo = sorted((_lum(a), _lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def mix(a, b, t: float) -> tuple:
    """a moved t of the way toward b."""
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def ground(book: str = None) -> dict:
    """Colours for a Bible book's cards and read-along: bg, text (the line being read), accent (label, rule,
    verse numbers), soon (text still to come), read (text already read), dim_accent. No book: the night theme."""
    hexc = next((h for codes, h in SECTIONS if book in codes.split()), None) if book else None
    if not hexc:
        return dict(bg=NIGHT, text=CREAM, accent=GOLD, soon=(150, 142, 128), read=(86, 82, 76),
                    num=(232, 190, 105), dim_num=(150, 124, 74), dim=DIM, light=False, page=NIGHT, page_accent=GOLD)
    bg = tuple(int(hexc[i:i + 2], 16) for i in (1, 3, 5))
    text = CREAM if contrast(bg, CREAM) >= contrast(bg, INK) else INK
    acc = max((LIGHT_GOLD, DARK_GOLD), key=lambda c: contrast(bg, c))
    # the read-along page: the same colour, deepened (cream text) or paled (ink text) until the text reads
    # at 9:1, so the lines still to come keep 5:1 or more, as they did on night
    far = (0, 0, 0) if text == CREAM else (255, 255, 255)
    page, t = bg, 0.0
    while contrast(page, text) < 9 and t < 0.9:
        t += 0.05
        page = mix(bg, far, t)
    pacc = max((LIGHT_GOLD, DARK_GOLD, GOLD), key=lambda c: contrast(page, c))
    return dict(bg=bg, text=text, accent=acc, dim=mix(text, bg, 0.4), light=text == INK,
                page=page, page_accent=pacc, soon=mix(text, page, 0.25 if text == INK else 0.3), read=mix(text, page, 0.6),
                num=pacc, dim_num=mix(pacc, page, 0.5))


def _tracked(d, xy, text: str, font, fill, spacing: float) -> int:
    """Letter-spaced text; returns its width."""
    x, y = xy
    for ch in text:
        d.text((x, y), ch, font=font, fill=fill)
        x += d.textlength(ch, font=font) + spacing
    return int(x - xy[0] - spacing)


def engraving(picture: Path, out: Path, title: str, label: str, line: str, focus: tuple = (0.5, 0.5),
              zoom: float = 1.0, credit: str = "", size: tuple = (1920, 1080), g: dict = None,
              big: bool = False, colour: bool = False) -> Path:
    """A dark card: the engraving, tinted ink-and-parchment, fills the right two thirds and fades into a
    night panel on the left that holds a gold label, the title in large capitals, and one line under it.
    focus is the point of the picture (fractions) to keep in view; zoom > 1 crops closer."""
    W, H = size
    g = g or ground()
    pw = int(W * (0.50 if big else 0.66))   # big: the thumbnail, the book's name the largest thing on it
    src = Image.open(picture).convert("RGB" if colour else "L")   # colour: a photo (Psalms), not an engraving
    aspect = pw / H
    cw = min(src.width / zoom, src.height * aspect / zoom)
    ch_ = cw / aspect
    cx = min(max(focus[0] * src.width - cw / 2, 0), src.width - cw)
    cy = min(max(focus[1] * src.height - ch_ / 2, 0), src.height - ch_)
    pic = src.crop((int(cx), int(cy), int(cx + cw), int(cy + ch_))).resize((pw, H), Image.LANCZOS)
    if not colour:
        pic = ImageOps.autocontrast(pic, cutoff=1)
        pic = ImageOps.colorize(pic, black=NIGHT, white=CREAM, mid=(118, 102, 80))
    canvas = Image.new("RGB", size, g["bg"])
    canvas.paste(pic, (W - pw, 0))
    fade = int(W * 0.16)                                   # picture melts into the panel
    grad = ImageOps.invert(Image.linear_gradient("L").rotate(90)).resize((fade, H))   # solid at the panel side
    canvas.paste(Image.new("RGB", (fade, H), g["bg"]), (W - pw, 0), grad)
    if g["bg"] == NIGHT:
        shade = Image.linear_gradient("L").resize((W, H)).point(lambda v: int(v * 0.35))   # darker toward the foot
        canvas.paste(Image.new("RGB", size, NIGHT), (0, 0), shade)

    d = ImageDraw.Draw(canvas)
    x = int(W * 0.06)
    max_w = int(W * (0.56 if big else 0.40))
    lf = ImageFont.truetype(SANS, int(H * 0.030))
    size_t = int(H * (0.34 if big else 0.22))
    tf = ImageFont.truetype(SERIF_B, size_t)
    caps = title.upper()
    while size_t > 40 and d.textlength(caps, font=tf) + len(caps) * size_t * 0.04 > max_w:
        size_t -= 4
        tf = ImageFont.truetype(SERIF_B, size_t)
    sf = ImageFont.truetype(SERIF_I, int(H * 0.058))
    block = int(H * 0.03) + int(H * 0.05) + size_t + int(H * 0.06) + int(H * 0.07)
    y = (H - block) // 2
    _tracked(d, (x + 4, y), label.upper(), lf, g["accent"], H * 0.006)
    y += int(H * 0.03) + int(H * 0.035)
    _tracked(d, (x, y), caps, tf, g["text"], size_t * 0.04)
    y += size_t + int(H * 0.045)
    d.line((x + 4, y, x + 4 + int(W * 0.06), y), fill=g["accent"], width=max(2, H // 360))
    y += int(H * 0.03)
    d.text((x + 2, y), line, font=sf, fill=g["text"])
    if credit:
        cf = ImageFont.truetype(SERIF_I, max(14, int(H * 0.018)))
        d.text((W - int(W * 0.015) - d.textlength(credit, font=cf), H - int(H * 0.04)), credit, font=cf, fill=(240, 234, 220) if colour else DIM)   # it sits on the picture
    out.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out, "PNG", optimize=True)
    return out


def engraving_banner(picture: Path, out: Path, height: int = 640) -> Path:
    """The same tinted engraving, no text, whole (never cropped: a wide strip cut heads off, Michael
    2026-12-04): a light WebP for the site's Bible audio page, `height` px tall (2x its CSS height)."""
    src = Image.open(picture).convert("L")
    size = (round(src.width * height / src.height), height)
    pic = src.resize(size, Image.LANCZOS)
    pic = ImageOps.colorize(ImageOps.autocontrast(pic, cutoff=1), black=NIGHT, white=CREAM, mid=(118, 102, 80))
    out.parent.mkdir(parents=True, exist_ok=True)
    pic.save(out, "WEBP", quality=55, method=6)
    return out
