"""YouTube and Let's Church: find the videos posted on our channels and link each one from BFG and the status sheet.

    python channel_videos.py            # show what would change
    python channel_videos.py --write    # change book.yaml files and status.html

A book's video ("<title> - Audiobook & Readalong", "<title> Audiobook" / "<title> (audiobook)") becomes a "YouTube" or "Let's Church"
source on its Audiobook button. A Bible book's video ("<Book> - Berean Standard Audio Bible", or "<Book> - BSB Audio", "<Book> - BSB Audiobook & Readalong") goes
under `videos:` in the BSB book.yaml, which the Bible's audio page shows beside that book.
status.html gets "Up", linked, in that site's column. Videos already linked are left alone, so it is
safe to run any time. A link to a video since removed from the channel is replaced by the new one. YouTube's public feed lists only the newest 15 videos: run it often enough.
"""
from __future__ import annotations

import html
import json
import re
import sys
import urllib.request
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent
BOOKS = ROOT.parent / "data" / "src" / "books"
STATUS = ROOT.parent / "public" / "audiobook-status.html"
BSB = BOOKS / "berean-standard-bible" / "book.yaml"
BIBLE_BOOKS = json.loads((ROOT / "ab" / "bible_books.json").read_text(encoding="utf-8"))
YOUTUBE = "https://www.youtube.com/feeds/videos.xml?channel_id=UC217b7DWEdxdGwdQoVt4MEA"
LETS_CHURCH = "https://lets.church/channel/freely-given-audio-books"


def norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def fetch(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    return urllib.request.urlopen(req, timeout=30).read().decode("utf-8")


def youtube() -> list[tuple[str, str]]:
    """(title, url) for the channel's newest 15 videos."""
    feed = fetch(YOUTUBE)
    return [(html.unescape(t).strip(), f"https://www.youtube.com/watch?v={v}")
            for v, t in re.findall(r"<yt:videoId>([^<]+)</yt:videoId>.*?<title>([^<]+)</title>", feed, re.S)]


def lets_church() -> list[tuple[str, str]]:
    """(title, url) for every video on the channel page."""
    page = fetch(LETS_CHURCH)
    found = dict.fromkeys((html.unescape(t).strip(), f"https://lets.church/media/{i}")
                          for i, t in re.findall(r'href="/media/([A-Za-z0-9]+)">([^<]+)</a>', page))
    count = re.search(r"uploadCount:(\d+)", page)
    if count and int(count.group(1)) > len(found):
        print(f"WARNING: Let's Church has {count.group(1)} uploads but the page showed {len(found)}; "
              "the rest are on later pages this script does not read yet")
    return list(found)


SITES = (("YouTube", youtube), ("Let's Church", lets_church))


def book_titles() -> dict[str, tuple[str, Path]]:
    out = {}
    for p in BOOKS.glob("*/book.yaml"):
        b = (yaml.safe_load(p.read_text(encoding="utf-8")) or [{}])[0]
        if b.get("title"):
            out[norm(b["title"])] = (b["title"], p)
    return out


def add_source(path: Path, name: str, url: str, live: set) -> bool:
    """Add a source to the book's Audiobook button, after YouTube (else after Listen). A link for that site
    to a video no longer on the channel (`live`: the channel's current URLs) is replaced."""
    lines = path.read_text(encoding="utf-8").split("\n")
    if any(url in ln for ln in lines):
        return False
    start = next(i for i, ln in enumerate(lines) if ln.strip() == "- type: audiobook")
    after, indent = None, ""
    for i in range(start + 1, len(lines)):
        s = lines[i].strip()
        if s.startswith("- type:"):
            break
        if s == f"- name: {name}":
            old = lines[i + 1].strip().removeprefix("url:").strip()
            if old in live:
                print(f"  {path.parent.name}: has a different {name} link, still on the channel; left alone")
                return False
            lines[i + 1] = lines[i + 1].replace(old, url)
            path.write_bytes("\n".join(lines).encode("utf-8"))
            print(f"  {path.parent.name}: replaced {old} (no longer on the channel)")
            return True
        if s in ("- name: Listen (MP3)", "- name: YouTube"):
            after, indent = i + 1, lines[i][: len(lines[i]) - len(lines[i].lstrip())]
    if after is None:
        raise SystemExit(f"{path}: no Listen (MP3) source on the Audiobook button")
    lines[after + 1:after + 1] = [f"{indent}- name: {name}", f"{indent}  url: {url}"]
    path.write_bytes("\n".join(lines).encode("utf-8"))
    return True


def add_bible_video(code: str, name: str, url: str, live: set) -> bool:
    text = BSB.read_text(encoding="utf-8")
    if url in text:
        return False
    if "\n  videos:" not in text:   # kept as the file's last key, so new books are appended
        text = text.rstrip("\n") + "\n  videos:   # each Bible book's videos, shown on the Bible's audio page (channel_videos.py)\n"
    lines = text.rstrip("\n").split("\n")
    if f"    {code}:" in lines:   # after that book's last link
        i = lines.index(f"    {code}:") + 1
        while i < len(lines) and lines[i].startswith("      "):
            if lines[i].startswith(f"      {name}: "):
                old = lines[i].split(": ", 1)[1].strip()
                if old in live:
                    print(f"  BSB {code}: has a different {name} link, still on the channel; left alone")
                    return False
                print(f"  BSB {code}: replaced {old} (no longer on the channel)")
                lines[i] = f"      {name}: {url}"
                break
            i += 1
        else:
            lines.insert(i, f"      {name}: {url}")
    else:
        lines += [f"    {code}:", f"      {name}: {url}"]
    text = "\n".join(lines) + "\n"
    BSB.write_bytes(text.encode("utf-8"))
    return True


def mark_status(title: str, name: str, url: str) -> bool:
    """status.html: the row for this book gets Up, linked, in that site's column."""
    s = STATUS.read_text(encoding="utf-8")
    for row in re.findall(r"        <tr>\n.*?        </tr>\n", s, re.S):
        cell = re.search(r'<td class="book">([^<]+)', row)
        if not cell or norm(cell.group(1)) != norm(title):
            continue
        new = re.sub(f'<td data-label="{name}">.*?</td>',
                     f'<td data-label="{name}"><a class="pill ok" href="{url}">Up</a></td>', row)
        if new == row:
            return False
        out = s.replace(row, new)
        if b"\r\n" in STATUS.read_bytes():          # keep the file's CRLF line endings (read_text drops them)
            out = out.replace("\n", "\r\n")
        STATUS.write_bytes(out.encode("utf-8"))
        return True
    print(f"  status.html: no row for {title}")
    return False


def main() -> None:
    write = "--write" in sys.argv
    books = book_titles()
    names = {norm(v["name"]): k for k, v in BIBLE_BOOKS.items()}
    for site, get in SITES:
        videos = get()
        live = {u for _, u in videos}
        for title, url in videos:
            title = re.sub(r"\s+", " ", title).strip()   # "Jude -  BSB ..." (two spaces); "Zephaniah BSB ..." (no dash)
            bible = re.fullmatch(r"(.+?)(?: -)? (?:Berean Standard Audio Bible|BSB Audio(?: Bible)?|BSB Audiobook(?: (?:&|and) Read-?along)?)", title, re.I)
            if bible and norm(bible.group(1)) in names:
                code, row = names[norm(bible.group(1))], bible.group(1)
                where, path = f"BSB videos: {code}", BSB
                changed = write and add_bible_video(code, site, url, live)
            else:
                key = norm(re.sub(r"\s*(?:-\s*)?\(?(audiobook|audiolibro)(?:\s*(?:&|and)\s*read-?along)?\)?\s*$", "", title, flags=re.I))
                if key not in books:
                    print(f"? {site}: {title}  {url}: no book with that title")
                    continue
                row, path = books[key]
                where = f"{path.parent.name} Audiobook button"
                changed = write and add_source(path, site, url, live)
            already = url in path.read_text(encoding="utf-8")
            marked = write and mark_status(row, site, url)
            state = "added" if changed else "already linked" if already else "would add"
            print(f"{site}: {title}\n  {url}\n  {where}: {state}" + ("; status.html marked Up" if marked else ""))


if __name__ == "__main__":
    main()
