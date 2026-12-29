"""Are the Bible videos in the right order in our playlists? (Michael, 2026-12-29)

    python audiobooks/playlist_audit.py

Read only. On YouTube and Let's Church, each of the three Bible playlists (BSB - Berean Standard Bible, BSB - OT,
BSB - NT) must hold every Bible video on that channel that belongs in it, once, in Bible order (a split book's parts in
chapter order). Playlists are found by name on the public channel pages, so no sign-in or links are needed.
Prints one block per playlist that needs a change, with the right order, or "Playlists: all in order."
Exit code 1 when something could not be read, so a silent page change is never taken for good news.
"""
from __future__ import annotations

import html
import json
import re
import sys
import urllib.error

import yaml

import bible_parts
import channel_videos as cv

WANT = {"BSB - Berean Standard Bible": None, "BSB - OT": "OT", "BSB - NT": "NT"}
ORDER = {code: i for i, code in enumerate(cv.BIBLE_BOOKS)}
FIRST_NT = ORDER["mat"]


def place(title: str) -> tuple | None:
    """Where a video belongs: (book number, first chapter), or None when it is not a Bible video."""
    code = bible_parts.from_title(title)
    if not code:
        return None
    p = bible_parts.get(code)
    return (ORDER[p.book], p.first)


def problems(videos: list[tuple], expected: dict, testament: str | None) -> list[str]:
    """videos: [(id, title)] in playlist order. expected: {id: title}, every Bible video on the channel."""
    def belongs(t: str) -> bool:
        return bool(place(t)) and (testament is None or (place(t)[0] >= FIRST_NT) == (testament == "NT"))
    def name(t: str) -> str:
        return bible_parts.get(bible_parts.from_title(t)).name
    out, seen = [], set()
    for i, t in videos:
        if not place(t):
            out.append(f"not recognised as a Bible book: {t}")
        elif not belongs(t):
            out.append(f"doesn't belong here: {name(t)}")
        elif i in seen:
            out.append(f"in the list twice: {name(t)}")
        seen.add(i)
    missing = [name(t) for i, t in expected.items() if belongs(t) and i not in seen]
    if missing:
        out.append("missing: " + ", ".join(missing))
    known = [t for _, t in videos if place(t)]
    if known != sorted(known, key=place):
        out.append("out of order now: " + ", ".join(name(t) for t in known))
    if out:
        right = {i: t for i, t in [*expected.items(), *videos] if belongs(t)}
        out.append("right order: " + ", ".join(name(t) for t in sorted(right.values(), key=place)))
    return out


def yt_items(url: str) -> list[tuple]:
    """[(id, title)] of the videos or playlists a YouTube page shows, in order."""
    m = re.search(r"var ytInitialData = (\{.*?\});</script>", cv.fetch(url), re.S)
    if not m:
        raise ValueError("YouTube's page has changed")
    data, out = json.loads(m.group(1)), []

    def walk(o):
        if isinstance(o, dict):
            if "lockupViewModel" in o:
                v = o["lockupViewModel"]
                out.append((v["contentId"], v["metadata"]["lockupMetadataViewModel"]["title"]["content"]))
            elif "playlistVideoRenderer" in o:
                v = o["playlistVideoRenderer"]
                out.append((v["videoId"], v["title"]["runs"][0]["text"]))
            else:
                for x in o.values():
                    walk(x)
        elif isinstance(o, list):
            for x in o:
                walk(x)
    walk(data)
    if len(out) >= 100:
        raise ValueError("a playlist has 100 or more videos; only the first page is read")
    return out


def youtube() -> tuple[dict, dict]:
    """({playlist name: [(id, title)]}, {id: title} of the channel's newest videos)."""
    channel = cv.YOUTUBE.split("channel_id=")[1]
    lists = {t.strip(): i for i, t in yt_items(f"https://www.youtube.com/channel/{channel}/playlists")}
    got = {n: yt_items(f"https://www.youtube.com/playlist?list={lists[n]}") for n in WANT if n in lists}
    return got, {u.split("v=")[1]: t for t, u in cv.youtube()}


def lets_church() -> tuple[dict, dict]:
    page = cv.fetch(cv.LETS_CHURCH)
    lists = {html.unescape(t): (kind.lower(), i) for i, t, kind in
             re.findall(r'id:"(\w+)",title:"([^"]+)",type:"(PLAYLIST|SERIES)"', page)}
    got = {}
    for n in WANT:
        if n in lists:
            p = cv.fetch("https://lets.church/{}/{}".format(*lists[n]))
            if re.search(r'nextCursor:"', p):
                raise ValueError("a playlist has more than one page; only the first is read")
            found = re.findall(r'href="/media/([A-Za-z0-9]+)[^"]*"[^>]*>([^<]+)</a>', p)
            if not found and "uploadCount:0" not in p:
                raise ValueError("the playlist page has changed")
            got[n] = [(i, html.unescape(t)) for i, t in found]
    return got, {u.rsplit("/", 1)[1]: t for t, u in cv.lets_church()}


def linked(site: str) -> dict:
    """{id: title} of the Bible videos BFG already links on this site (YouTube's feed shows only the newest 15)."""
    videos = yaml.safe_load(cv.BSB.read_text(encoding="utf-8"))[0].get("videos") or {}
    out = {}
    for book, links in videos.items():
        for label, url in links.items():
            if label == site or label.startswith(site + " "):
                code = next((c for c in bible_parts.codes(book) if bible_parts.get(c).label(site) == label), book)
                out[re.split(r"v=|/", url)[-1]] = f"{bible_parts.get(code).name} - BSB Audiobook & Readalong"
    return out


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    bad = failed = False
    for site, read in (("YouTube", youtube), ("Let's Church", lets_church)):
        try:
            lists, posted = read()
        except (OSError, ValueError, KeyError, urllib.error.URLError) as e:
            print(f"COULD NOT READ {site}: {type(e).__name__}: {e}")
            failed = True
            continue
        expected = {**linked(site), **{i: t for i, t in posted.items() if place(t)}}
        for name, testament in WANT.items():
            if name not in lists:
                print(f"COULD NOT FIND the playlist {name} on {site}")
                failed = True
                continue
            if found := problems(lists[name], expected, testament):
                bad = True
                print(f"{site}, {name}:")
                print("\n".join(f"- {x}" for x in found))
    if not bad and not failed:
        print("Playlists: all in order.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
