"""Stitch segments into chapter MP3s, a whole-book M4B with chapter marks, and audio.json.

Pauses: after a heading 1.0 s, between paragraphs 0.6 s, at the end of a chapter 1.5 s.
Loudness: -16 LUFS, peaks under -1.5 dBTP (podcast and YouTube norm). Web MP3s are
64 kbps mono 44.1 kHz.
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import unicodedata
from pathlib import Path

import numpy as np

from .tts import RATE, read_wav, write_wav

PAUSE = {"h": 1.0, "p": 0.6, "end": 1.5}
LOUDNORM = "loudnorm=I=-16:TP=-1.5:LRA=11"


def slugify(s: str, n: int = 48) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    s = re.sub(r"[^a-zA-Z0-9]+", "-", s).strip("-").lower()
    return s[:n].rstrip("-") or "chapter"


def run(cmd: list) -> None:
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode:
        raise SystemExit(f"ffmpeg failed: {' '.join(map(str, cmd[:6]))} ...\n{r.stderr[-1500:]}")


def probe(path: Path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                       capture_output=True, text=True)
    return float(r.stdout.strip() or 0)


CAST_GAP = {"same": 0.22, "turn": 0.38}   # cast runs: same voice continuing, or the voice changing
TARGET_RMS = 10 ** (-20 / 20)              # cast runs: every voice brought to the same speaking level


def md5(path: Path) -> str:
    """First 10 hex digits of the file's MD5 (= R2's ETag for it). The site puts it on the file's URL
    (?v=...), so a re-recorded chapter gets a new address and no browser plays a cached old copy."""
    return hashlib.md5(path.read_bytes()).hexdigest()[:10]


def tidy(a: np.ndarray) -> np.ndarray:
    """A cast run: silence trimmed to 40 ms each end, speech level matched across voices."""
    win = int(0.01 * RATE)
    if len(a) < win * 4:
        return a
    frames = np.sqrt(np.mean(a[:len(a) // win * win].reshape(-1, win) ** 2, axis=1))
    loud = np.nonzero(frames > 10 ** (-45 / 20))[0]
    if not len(loud):
        return a
    # A click after a long silence is not speech: one in the last 10 ms of a v3 clip kept 3 s of
    # silence after Psalm 2:9 (2026-12-20). Drop short loud runs (< 50 ms) that follow > 0.5 s of quiet.
    while len(loud) > 1:
        gaps = np.nonzero(np.diff(loud) > 50)[0]
        if not len(gaps) or len(loud) - gaps[-1] - 1 >= 5:
            break
        loud = loud[:gaps[-1] + 1]
    a = a[max(0, loud[0] * win - int(0.04 * RATE)):min(len(a), (loud[-1] + 1) * win + int(0.04 * RATE))]
    speech = frames[loud[0]:loud[-1] + 1]
    speech = speech[speech > 10 ** (-40 / 20)]
    rms = float(np.sqrt(np.mean(speech ** 2))) if len(speech) else 0
    if rms:
        gain = min(TARGET_RMS / rms, 10 ** (12 / 20))      # at most +12 dB
        peak = float(np.max(np.abs(a))) or 1
        a = a * min(gain, 0.97 / peak)
    return a


def drop_end_click(a: np.ndarray) -> np.ndarray:
    """v3 sometimes leaves a click in the last few hundredths of a second, after the silence that follows the words
    ("Psalm 119", "Daleth"; Michael 2026-12-30). Cut it, keeping the silence. Speech that runs to the end is untouched."""
    w = int(0.01 * RATE)
    n = len(a) // w
    if n < 30:
        return a
    tail = a[len(a) - n * w:]
    quiet = np.sqrt(np.mean(tail.reshape(-1, w) ** 2, axis=1)) < 10 ** (-65 / 20)
    k = 0
    while k <= 8 and not quiet[n - 1 - k]:
        k += 1
    if not 0 < k <= 8 or not quiet[n - k - 20:n - k].all():      # at most 80 ms, after at least 0.2 s of silence
        return a
    return a[:len(a) - (k + 2) * w]                              # and the 20 ms in which it builds up


FADE_END = 0.08   # seconds


def fade_end(a: np.ndarray) -> np.ndarray:
    """ElevenLabs sometimes stops a short line mid-sound (Catechism of Suffering, 2026-12-05); a cut that ends
    loud clicks into the pause after it. Only a loud ending is faded; a line that already trails off is left alone."""
    n = min(len(a), int(FADE_END * RATE))
    if n and float(np.sqrt(np.mean(a[-n // 2:] ** 2))) > 0.03:
        a = a.copy()
        a[-n:] *= np.linspace(1.0, 0.0, n, dtype=np.float32)
    return a


def chapter_wav(segs: list, out: Path) -> list:
    """Concatenate one chapter's segment WAVs with pauses. Returns [(start, end, seg_id)]."""
    parts, t, timeline = [], 0.0, []
    cast = any(s.get("cast") for s in segs)
    for i, s in enumerate(segs):
        a = read_wav(Path(s["wav"]))
        if cast:                                     # a dramatized chapter: every segment levelled alike
            a = tidy(a)
        a = fade_end(drop_end_click(a))
        timeline.append((round(t, 3), round(t + len(a) / RATE, 3), s["id"]))
        parts.append(a)
        t += len(a) / RATE
        gap = PAUSE["end"] if i == len(segs) - 1 else PAUSE[s["kind"]] if not s.get("cont") else 0.25
        if s.get("cast") and s.get("cont") and i + 1 < len(segs):
            gap = CAST_GAP["same" if segs[i + 1].get("voice") == s.get("voice") else "turn"]
        if s.get("gap") and i < len(segs) - 1:      # a pause of its own (Psalm 119, before each Hebrew letter)
            gap = s["gap"]
        parts.append(np.zeros(int(gap * RATE), dtype=np.float32))
        t += gap
    write_wav(out, np.concatenate(parts) if parts else np.zeros(RATE, dtype=np.float32))
    return timeline


def build(book: dict, segments: list, out_dir: Path, cover: Path | None, log=print) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    tmp = out_dir.parents[1] / "work" / book["slug"] / "_wav"     # big intermediates stay out of out/
    tmp.mkdir(parents=True, exist_ok=True)
    chapters = []
    by_ch: dict[int, list] = {}
    for s in segments:
        by_ch.setdefault(s["chapter"], []).append(s)
    width = max(2, len(str(len(book["chapters"]))))
    for ci, ch in enumerate(book["chapters"]):
        segs = by_ch.get(ci, [])
        if not segs:
            continue
        # The Bible is named by book and chapter (psa-023), so adding more books later keeps every URL.
        name = (f"{ch['book']}-{ch['chapter']:03d}" if ch.get("book")
                else f"{ci + 1:0{width}d}-{slugify(ch['title'])}")
        wav = tmp / f"{name}.wav"
        timeline = chapter_wav(segs, wav)
        mp3 = out_dir / f"{name}.mp3"
        run(["ffmpeg", "-y", "-v", "error", "-i", str(wav), "-af", LOUDNORM, "-ar", "44100", "-ac", "1",
             "-b:a", "64k", "-id3v2_version", "3", "-metadata", f"title={ch['title']}",
             "-metadata", f"album={book['title']}", "-metadata", f"artist={book['author'] or book['title']}",
             "-metadata", f"track={ci + 1}", str(mp3)])
        chapters.append({"n": ci + 1, "title": ch["title"], "file": mp3.name, "wav": str(wav),
                         "duration": round(probe(mp3), 2), "bytes": mp3.stat().st_size, "hash": md5(mp3),
                         "timeline": timeline})
        log(f"  {mp3.name}  {chapters[-1]['duration'] / 60:.1f} min")

    # Whole book: one M4B with chapter marks and the cover.
    listf = tmp / "list.txt"
    listf.write_text("".join(f"file '{Path(c['wav']).as_posix()}'\n" for c in chapters), encoding="utf-8")
    meta = [";FFMETADATA1", f"title={book['title']}", f"artist={book['author']}", "genre=Audiobook"]
    t = 0.0
    for c in chapters:
        d = probe(Path(c["wav"]))
        meta += ["[CHAPTER]", "TIMEBASE=1/1000", f"START={int(t * 1000)}", f"END={int((t + d) * 1000)}",
                 f"title={c['title']}"]
        t += d
    metaf = tmp / "chapters.txt"
    metaf.write_text("\n".join(meta) + "\n", encoding="utf-8")
    m4b = out_dir / f"{book['slug']}.m4b"
    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(listf), "-i", str(metaf)]
    if cover and cover.exists():
        cmd += ["-i", str(cover), "-map", "0:a", "-map", "2:v", "-c:v", "mjpeg", "-disposition:v", "attached_pic"]
    else:
        cmd += ["-map", "0:a"]
    cmd += ["-map_metadata", "1", "-af", LOUDNORM, "-c:a", "aac", "-b:a", "64k", "-ac", "1", "-ar", "44100",
            "-movflags", "+faststart", "-f", "mp4", str(m4b)]
    run(cmd)

    manifest = {
        "slug": book["slug"], "title": book["title"], "author": book["author"], "lang": book["lang"],
        "source": book["source"], "engine": segments[0]["engine"] if segments else "",
        "duration": round(sum(c["duration"] for c in chapters), 2),
        "chapters": [{k: c[k] for k in ("n", "title", "file", "duration", "bytes", "hash")} for c in chapters],
        "m4b": {"file": m4b.name, "bytes": m4b.stat().st_size, "hash": md5(m4b), "duration": round(probe(m4b), 2)},
    }
    (out_dir / "audio.json").write_text(json.dumps(manifest, indent=1, ensure_ascii=False), encoding="utf-8")
    (out_dir / "timeline.json").write_text(json.dumps(
        [{"n": c["n"], "timeline": c["timeline"]} for c in chapters]), encoding="utf-8")
    log(f"  {m4b.name}  {manifest['m4b']['duration'] / 3600:.2f} h, {m4b.stat().st_size / 1e6:.0f} MB")
    return manifest
