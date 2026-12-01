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
