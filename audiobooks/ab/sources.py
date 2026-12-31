"""Read a book into chapters of spoken blocks.

A book is {"slug", "title", "author", "lang", "chapters": [{"title", "blocks": [Block]}]}
where a Block is {"kind": "h" | "p", "text": str}. Text is still print text here;
speech.py turns it into what the narrator reads.

Sources, best first:
  html   the Read Online HTML in data/src/books/<slug>/content/ (complete; footnotes inline)
  epub   the book's EPUB (69 of 87 books have one)
  bsb    the modified BSB master, C:/code/confession/shared/data/bsb.json

The Election of Infants EPUB (2026-11) drops body text after footnote calls, so html wins
whenever both exist, and `compare_sources` reports any book whose sources disagree.
"""
from __future__ import annotations

import json
import re
import zipfile
from pathlib import Path

import yaml
from bs4 import BeautifulSoup, NavigableString, Tag, XMLParsedAsHTMLWarning
import warnings

warnings.filterwarnings("ignore", category=XMLParsedAsHTMLWarning)

REPO = Path(__file__).resolve().parents[2]
BOOKS = REPO / "data" / "src" / "books"
BSB_JSON = Path("C:/code/confession/shared/data/bsb.json")
OVERRIDES = Path(__file__).resolve().parents[1] / "books"

# Never read aloud.
SKIP_TAGS = {"script", "style", "nav", "input", "sup", "img", "svg", "s", "del", "figure", "table", "button"}   # buttons: page controls ("Contents"), never text
SKIP_CLASSES = {
    "copyright", "toc", "half-title", "title-page", "scripture-index", "index",
    "fn-body", "fn-num", "fn-call", "fn-toggle", "fg-badge", "part-glyph", "chapter-glyph",
    "colophon", "ix-ref", "ix-locs",
}
BLOCK_TAGS = {"p", "li", "h1", "h2", "h3", "h4", "h5", "h6", "blockquote", "div", "section",
              "header", "main", "article", "ul", "ol", "dl", "dt", "dd", "aside", "footer"}
HEADINGS = {"h1", "h2", "h3", "h4", "h5", "h6"}


def book_yaml(slug: str) -> dict:
    return yaml.safe_load((BOOKS / slug / "book.yaml").read_text(encoding="utf-8"))[0]


# book.yaml `audio:` (2026-12-02). not-ready and ready are set by hand (or by Courtney's
# "audioReady" via sync:fgb); recorded by nightly.py when a book is built; published by
# publish.py; external = the book links someone else's audiobook. Only `ready` is recorded.
AUDIO_STATES = ("not-ready", "ready", "recorded", "published", "external")
_AUDIO_LINE = re.compile(r"^  audio: *(\S*) *$", re.M)


def audio_state(slug: str) -> str:
    return book_yaml(slug).get("audio") or "not-ready"


def set_audio(slug: str, state: str) -> None:
    """Change book.yaml's `audio:` line in place (the rest of the file is left byte for byte)."""
    assert state in AUDIO_STATES, state
    f = BOOKS / slug / "book.yaml"
    text = f.read_text(encoding="utf-8")
    if _AUDIO_LINE.search(text):
        text = _AUDIO_LINE.sub(f"  audio: {state}", text, count=1)
    else:
        text = re.sub(r"^(  license: .*)$", rf"\1\n  audio: {state}", text, count=1, flags=re.M)
    with f.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def overrides(slug: str) -> dict:
    f = OVERRIDES / f"{slug}.yaml"
    return yaml.safe_load(f.read_text(encoding="utf-8")) or {} if f.exists() else {}


def author_name(meta: dict, flag: str | None = None) -> str:
    """Names of the authors, or of the credits carrying `flag` (e.g. "audioPrepared")."""
    names = []
    for c in meta.get("credits", []):
        if (not c.get(flag)) if flag else c.get("role") != "author":
            continue
        if c.get("name"):
            names.append(c["name"])
            continue
        p = REPO / "data" / "src" / c["person"] / "person.yaml"
        if p.exists():
            pr = yaml.safe_load(p.read_text(encoding="utf-8"))[0]
            names.append(pr.get("name") or _clean(f"{pr.get('firstName', '')} {pr.get('lastName', '')}"))
        else:
            names.append(c["person"].replace("-", " ").title())
    return " and ".join(names)


def _skip(el: Tag) -> bool:
    if el.name in SKIP_TAGS:
        return True
    if el.name == "aside" and "footnote" in (el.get("epub:type") or ""):
        return True
    return bool(SKIP_CLASSES & set(el.get("class") or []))


def _clean(s: str) -> str:
    s = re.sub(r"\s+", " ", s).strip()
    return re.sub(r"^(\d+)\.(?=[A-Za-z“\"])", r"\1. ", s)   # "1.What is ..." (no space) trips the narrator


ITALIC_TAGS = {"em", "i", "cite"}
I_OPEN, I_CLOSE = "⟦", "⟧"   # ⟦italics⟧ in a block's "rich" text, for the narration prep (ab/prep.py)


def _inline_text(el: Tag, rich: bool = False) -> str:
    out = []
    for node in el.children:
        if type(node) is NavigableString:  # not Comment, CData, etc.
            out.append(str(node))
        elif isinstance(node, Tag) and node.name == "br":
            out.append(" ")
        elif isinstance(node, Tag) and not _skip(node) and node.name not in BLOCK_TAGS:
            inner = _inline_text(node, rich)
            out.append(f"{I_OPEN}{inner}{I_CLOSE}" if rich and node.name in ITALIC_TAGS and inner.strip() else inner)
    return "".join(out)


def _block(kind: str, el: Tag, text: str) -> dict:
    """A block; "rich" keeps the italics (⟦…⟧) when the paragraph has any."""
    b = {"kind": kind, "text": text}
    if kind == "p" and el.find(list(ITALIC_TAGS)) is not None:
        r = _clean(_inline_text(el, rich=True))
        if I_OPEN in r:
            b["rich"] = _numbered(el, r)
    return b


def _has_block_child(el: Tag) -> bool:
    return any(isinstance(c, Tag) and c.name in BLOCK_TAGS and not _skip(c) for c in el.children)


def _numbered(el: Tag, t: str) -> str:
    """Items of an ordered list keep their number: "2. We know that ..." """
    if el.name == "li" and el.parent is not None and el.parent.name == "ol":
        start = int(el.parent.get("start", 1) or 1)
        return f"{el.parent.find_all('li', recursive=False).index(el) + start}. {t}"
    return t


def blocks_of(el: Tag, out: list | None = None) -> list:
    """Flatten an element into heading/paragraph blocks in reading order."""
    out = [] if out is None else out
    if _skip(el):
        return out
    if el.name in HEADINGS:
        t = _clean(_inline_text(el))
        if t:
            out.append({"kind": "h", "text": t})
        return out
    if not _has_block_child(el):
        t = _clean(_inline_text(el))
        if t:
            out.append(_block("p", el, _numbered(el, t)))
        return out
    # Mixed: inline text before/among block children (e.g. <li>text<ul>...</ul></li>).
    pending, first = [], True
    for c in el.children:
        if isinstance(c, Tag) and c.name in BLOCK_TAGS:
            t = _clean("".join(pending))
            if t:
                out.append({"kind": "p", "text": _numbered(el, t) if first else t})
                first = False
            pending = []
            blocks_of(c, out)
        elif isinstance(c, Tag):
            if not _skip(c):
                pending.append(_inline_text(c))
        elif type(c) is NavigableString:
            pending.append(str(c))
    t = _clean("".join(pending))
    if t:
        out.append({"kind": "p", "text": t})
    return out


def _title_of(blocks: list, fallback: str) -> str:
    heads = [b["text"] for b in blocks[:4] if b["kind"] == "h"]
    return heads[0] if heads else fallback


def _header_blocks(sec: Tag) -> list:
    """A chapter header (number, title, passage) read as one heading line."""
    head = sec.find(["header"], recursive=False)
    if not head:
        return []
    parts = [_clean(_inline_text(c)) for c in head.find_all(True, recursive=False) if not _skip(c)]
    parts = [p for p in parts if p]
    head.extract()
    return [{"kind": "h", "text": join_heading(parts)}] if parts else []


def join_heading(parts: list) -> str:
    """["Chapter 1", "Blessed!", "Psalm 119:1–4"] -> "Chapter 1. Blessed! Psalm 119:1–4." """
    return " ".join(p if p[-1] in ".!?:;" else p + "." for p in parts)


def _chapter_title(sec: Tag) -> str:
    """Display title for the player: "1. Blessed!" from the header's number and title."""
    num = sec.select_one(".chapter-num")
    ttl = sec.select_one(".chapter-title")
    if ttl is None:
        return ""
    t = _clean(_inline_text(ttl))
    n = re.sub(r"^\D*", "", _clean(_inline_text(num))) if num is not None else ""
    return f"{n}. {t}" if n else t


def from_html(path: Path, split: str | None = None) -> list:
    soup = BeautifulSoup(path.read_text(encoding="utf-8"), "html.parser")
    body = soup.body or soup
    chapters = []
    if body.select("section.chapter"):
        # markdown-book kit: front/back .matter sections, .part openers, .chapter sections.
        pending_part = []
        for sec in body.find_all("section"):
            cls = set(sec.get("class") or [])
            if _skip(sec) or sec.find_parent("section"):
                continue
            if "part" in cls:
                pending_part = [{"kind": "h", "text": join_heading([
                    _clean(_inline_text(c)) for c in sec.find_all(True, recursive=False)
                    if not _skip(c) and _clean(_inline_text(c))])}]
                continue
            if not ({"chapter", "matter", "dedication"} & cls):
                continue
            display = _chapter_title(sec)
            head = _header_blocks(sec)
            blocks = pending_part + head + blocks_of(sec)
            pending_part = []
            if blocks:
                title = display or (head[0]["text"].rstrip(".") if head else _title_of(blocks, sec.get("id") or "Section"))
                chapters.append({"title": title, "blocks": blocks})
        return chapters

    # Booklet / generic: split the main text at its most frequent top heading level.
    main = body.find("main") or body
    blocks = blocks_of(main)
    levels = [b for b in main.find_all(list(HEADINGS)) if not _skip(b)]
    counts = {}
    for h in levels:
        counts[h.name] = counts.get(h.name, 0) + 1
    explicit = bool(split)
    split = split or next((h for h in ["h1", "h2", "h3"] if counts.get(h, 0) >= 2), None)   # books/SLUG.yaml `split:`
    split_texts = {_clean(_inline_text(h)) for h in main.find_all(split)} if split else set()
    cur = {"title": "Introduction", "blocks": []}
    for b in blocks:
        if b["kind"] == "h" and b["text"] in split_texts:
            carry = []
            if cur["blocks"] and all(x["kind"] == "h" for x in cur["blocks"]):
                carry = cur["blocks"]          # only a heading so far (the book's title): it opens the next chapter
            elif cur["blocks"]:
                if explicit and not chapters and cur["blocks"][0]["kind"] == "h":
                    cur["title"] = cur["blocks"][0]["text"]   # the title page, named by its own heading
                chapters.append(cur)
            cur = {"title": b["text"], "blocks": carry}
        cur["blocks"].append(b)
    if cur["blocks"]:
        chapters.append(cur)
    for sec in body.find_all("section"):
        if "matter" in (sec.get("class") or []) and not sec.find_parent("main") and not _skip(sec):
            bl = blocks_of(sec)
            if bl:
                chapters.append({"title": _title_of(bl, "Afterword"), "blocks": bl})
    return chapters


def from_epub(path: Path) -> list:
    z = zipfile.ZipFile(path)
    opf_name = re.search(r'full-path="([^"]+)"', z.read("META-INF/container.xml").decode()).group(1)
    opf = BeautifulSoup(z.read(opf_name), "html.parser")
    base = opf_name.rsplit("/", 1)[0] + "/" if "/" in opf_name else ""
    items = {i["id"]: i["href"] for i in opf.find_all("item")}
    chapters = []
    for ref in opf.find_all("itemref"):
        href = items.get(ref["idref"], "")
        if not href.endswith((".xhtml", ".html", ".htm")) or re.search(r"(cover|nav|toc|copyright|title)", href):
            continue
        html = z.read(base + href).decode("utf-8", "replace")
        soup = BeautifulSoup(html, "html.parser")
        bl = blocks_of(soup.body or soup)
        if bl:
            chapters.append({"title": _title_of(bl, href.rsplit(".", 1)[0]), "blocks": bl})
    return chapters


BOOK_NAMES = json.loads((Path(__file__).parent / "bible_books.json").read_text(encoding="utf-8"))


def from_bsb(only: list | None = None) -> list:
    data = json.loads(BSB_JSON.read_text(encoding="utf-8"))
    chapters = []
    for code, chs in data.items():
        if only and code not in only:
            continue
        b = BOOK_NAMES[code]
        for ch in chs:
            n = ch[0]["chapter"]
            if len(chs) == 1:
                heading, title = b["spoken"], b["name"]
            elif code == "psa":
                heading, title = f"Psalm {n}", f"Psalm {n}"
            else:
                heading, title = f"{b['spoken']} {n}", f"{b['name']} {n}"   # "Jonah 4" (Michael, 2026-12-03)
            text = " ".join(v["text"] for v in ch)
            blocks = [{"kind": "h", "text": heading + "."}]
            if ch[0].get("title"):        # a psalm's superscription ("A Psalm of David...")
                blocks.append({"kind": "p", "text": ch[0]["title"]})
            if code == "psa" and n == 119:  # the acrostic: each 8 verses open with the next Hebrew letter
                from .speech import HEBREW_LETTERS
                for i, name in enumerate(HEBREW_LETTERS):
                    blocks.append({"kind": "h", "text": HEBREW_LETTERS[name] + ".", "gap": 1.5})
                    blocks.append({"kind": "p", "text": " ".join(v["text"] for v in ch[i * 8:i * 8 + 8]),
                                   "gap": 1.6})   # 0.6 before the next letter was too short (Michael 2026-12-30)
                text = None
            chapters.append({
                "title": title,
                "book": code, "chapter": n,
                "blocks": blocks + ([{"kind": "p", "text": text}] if text else []),
            })
    return chapters


COMMON_SHORT = {"A", "AN", "OF", "THE", "TO", "IN", "ON", "AND", "FOR", "OR", "BY", "MY", "OUR", "SIN",
                "GOD", "WE", "US", "IS", "BE", "AT", "AS", "HIS", "HER", "ALL", "NOT", "ONE", "TWO", "WHO", "YOU",
                "DE", "LA", "EL", "LOS", "LAS", "Y", "EN", "CON", "POR", "SU", "MI", "UN", "UNA", "AL", "DEL",
                "QUE", "NO", "SE", "TU", "ES", "LO", "SUS", "DIOS", "UNO", "DOS"}


def _unspace(line: str) -> str:
    """Letter-spaced capitals from Typst/InDesign: "D E VOT I O N  1 0" -> "DEVOTION 10",
    "PRAY ER" -> "PRAYER"."""
    s = line.strip()
    if not s or s != s.upper() or not re.search(r"[A-Z]", s):
        return s
    if re.search(r"\b[A-Z0-9] [A-Z0-9]\b", s):
        return " ".join(w.replace(" ", "") for w in re.split(r"\s{2,}", s))
    toks = s.split(" ")
    out = []
    for t in toks:
        if out and len(t) <= 3 and t.isalpha() and t not in COMMON_SHORT and out[-1].isalpha():
            out[-1] += t
        else:
            out.append(t)
    return " ".join(out)


def from_pdf(path: Path, cfg: dict) -> list:
    """Typeset PDFs with no HTML or EPUB. Font size decides headings; a line matching
    cfg["chapter"] (default DEVOTION/CHAPTER n) starts a chapter, as does a page that opens
    with a heading. A page whose first line matches cfg["part"] is a part opener: only its
    label and title are read, not the list of what follows."""
    import fitz
    from collections import Counter
    doc = fitz.open(str(path))
    skip = {int(p) for p in cfg.get("skip_pages", [])}
    chapter_re = re.compile(cfg.get("chapter", r"^(DEVOTION|CHAPTER|LESSON)\s+\d+\b"), re.I)
    part_re = re.compile(cfg.get("part", r"^PART\s+\w+"), re.I)
    pages = []
    sizes = Counter()
    for pno in range(doc.page_count):
        if pno + 1 in skip:
            continue
        lines = []
        for b in doc[pno].get_text("dict")["blocks"]:
            for ln in b.get("lines", []):
                text = "".join(sp["text"] for sp in ln["spans"]).strip()
                if not text or re.fullmatch(r"\d{1,4}", text) or set(text) <= set("✦*•·"):
                    continue
                size = round(max(sp["size"] for sp in ln["spans"]), 1)
                lines.append({"text": _unspace(text), "size": size, "y0": ln["bbox"][1], "y1": ln["bbox"][3]})
                sizes[size] += len(text)
        if lines:
            pages.append(lines)
    body = sizes.most_common(1)[0][0] if sizes else 12

    def kind(ln):
        if ln["size"] >= body * 1.3:
            return "h"
        if ln["size"] <= body * 0.8 and ln["text"] == ln["text"].upper() and re.search("[A-Z]", ln["text"]):
            return "h"
        return "p"

    chapters, cur, pending = [], None, []
    for lines in pages:
        first = lines[0]
        if part_re.match(first["text"]):
            top = max(ln["size"] for ln in lines)
            last = max(i for i, ln in enumerate(lines) if ln["size"] == top)
            title = " ".join(ln["text"] for ln in lines[1:last + 1])
            pending = [{"kind": "h", "text": join_heading([first["text"].title(), title])}]
            continue
        starts_chapter = chapter_re.match(first["text"]) or kind(first) == "h" and first["size"] >= body * 1.3
        blocks, prev, last = [], None, None
        for ln in lines:
            k = kind(ln)
            gap = ln["y0"] - last["y1"] if last else 999
            same_heading = k == "h" and prev is not None and prev["kind"] == "h" and prev["size"] == ln["size"]
            if (k == "h" and not same_heading) or prev is None or (prev["kind"] == "h" and not same_heading)                     or gap > 0.45 * ln["size"] or gap < -2:
                blocks.append({"kind": k, "text": ln["text"], "size": ln["size"]})
            else:
                t = prev["text"]
                prev["text"] = t[:-1] + ln["text"] if t.endswith("-") and not t.endswith(" -") else f"{t} {ln['text']}"
            prev, last = blocks[-1], ln
        if starts_chapter or cur is None:
            heads = [b["text"] for b in blocks if b["kind"] == "h"][:2]
            if chapter_re.match(first["text"]) and len(heads) > 1:
                n = re.search(r"\d+", heads[0]).group(0)
                title = f"{n}. {heads[1]}"
                blocks = [{"kind": "h", "text": join_heading([heads[0].title(), heads[1]])}] + blocks[2:]
            else:
                title = heads[0] if heads else first["text"]
            cur = {"title": title, "blocks": pending + blocks}
            pending = []
            chapters.append(cur)
        else:
            cur["blocks"] += blocks
    return chapters


def load(slug: str, source: str | None = None, bible_books: list | None = None) -> dict:
    meta = book_yaml(slug)
    ov = overrides(slug)
    source = source or ov.get("source")
    content = BOOKS / slug / "content"
    htmls = sorted(content.glob("*.html")) if content.exists() else []
    epubs = sorted(content.glob("*.epub")) if content.exists() else []
    if slug == "berean-standard-bible" or source == "bsb":
        chapters, used = from_bsb(bible_books or ov.get("books")), "bsb"
    elif (source in (None, "html")) and htmls:
        chapters, used = from_html(htmls[0], ov.get("split")), htmls[0].name
    elif (source in (None, "epub")) and epubs:
        chapters, used = from_epub(epubs[0]), epubs[0].name
    elif (source in (None, "pdf")) and content.exists() and sorted(content.glob("*.pdf")):
        pdf = sorted(content.glob("*.pdf"))[0]
        chapters, used = from_pdf(pdf, ov.get("pdf", {})), pdf.name
    else:
        raise SystemExit(f"{slug}: no html, epub, pdf or bsb source found in {content}")
    skip = set(ov.get("skip_chapters", []))
    chapters = [c for c in chapters if c["title"] not in skip]
    for c in chapters:   # `join:` paragraph endings the source breaks mid-sentence (the next one is read on)
        bl = c["blocks"]
        k = 1
        while k < len(bl):
            if any(bl[k - 1]["text"].endswith(j) for j in ov.get("join", [])):
                bl[k - 1] = {**bl[k - 1], "text": f'{bl[k - 1]["text"]} {bl[k]["text"]}'}
                del bl[k]
            else:
                k += 1
    return {
        "slug": slug,
        "title": meta["title"],
        "author": author_name(meta) if slug != "berean-standard-bible" else "",
        "lang": meta.get("lang", "en"),
        "source": used,
        "chapters": chapters,
    }


def word_count(chapters: list) -> int:
    return sum(len(b["text"].split()) for c in chapters for b in c["blocks"])


def compare_sources(slug: str) -> str | None:
    """Warn when the EPUB and the HTML disagree by more than 3% in words."""
    content = BOOKS / slug / "content"
    htmls, epubs = sorted(content.glob("*.html")), sorted(content.glob("*.epub"))
    if not (htmls and epubs):
        return None
    h, e = word_count(from_html(htmls[0])), word_count(from_epub(epubs[0]))
    if h and abs(h - e) / h > 0.03:
        return f"{slug}: EPUB has {e} words, Read Online HTML has {h} ({(e - h) / h:+.0%}). Check the EPUB."
    return None
