"""Have a narrator read pronounce_words.txt, numbered, so mispronunciations can be found by ear.

    python audiobooks/pronounce_test.py --voice VOICE_ID

Writes out/_samples/pronounce-<voice>.mp3 (one word every few seconds, each after its number)
and pronounce-<voice>.md (the numbered list, with the words Whisper did not recognise marked).
Words go through speech prep first, so a lexicon.yaml respelling is what gets tested.
Cached per word: after adding a respelling only that word is paid for again.
"""
from __future__ import annotations

import argparse
import difflib
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from ab import check, speech, tts  # noqa: E402


def load() -> list[tuple[str, str]]:
    out, section = [], ""
    for line in (ROOT / "pronounce_words.txt").read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line.startswith("## "):
            section = line[3:]
        elif line and not line.startswith("#"):
            out.append((section, line))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--voice", required=True)
    ap.add_argument("--changed", action="store_true", help="only the words lexicon.yaml respells (fixes-<voice>.mp3)")
    a = ap.parse_args()
    eng = tts.engine("elevenlabs", a.voice, "en")
    work = ROOT / "work" / "_pronounce"
    out = ROOT / "out" / "_samples"
    out.mkdir(parents=True, exist_ok=True)
    whisper = check.model("en")
    rows, wavs = [], []
    items = load()
    if a.changed:
        items = [(sec, w) for sec, w in items if speech.spoken(w) != w]
    for n, (section, word) in enumerate(items, 1):
        spoken = speech.spoken(word)
        wav, _ = tts.render(eng, work, f"{n}. {spoken}.")
        wavs.append(wav)
        segs, _ = whisper.transcribe(str(wav), language="en", beam_size=5)
        heard = " ".join(s.text for s in segs).strip()
        want = " ".join(check.words(word)) or word.lower()
        got = " ".join(check.words(heard))
        ok = difflib.SequenceMatcher(None, want.replace(" ", ""), got.replace(" ", "")).ratio() >= 0.8
        rows.append((n, section, word, spoken, heard, ok))
        if n % 25 == 0:
            print(f"  {n}/{len(items)}")
    lst = work / "concat.txt"
    lst.write_text("".join(f"file '{w.as_posix()}'\nfile '{(ROOT / 'work' / '_pronounce' / 'gap.wav').as_posix()}'\n"
                           for w in wavs), encoding="utf-8")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono", "-t", "1.2",
                    str(work / "gap.wav")], check=True)
    tag = "fixes" if a.changed else "pronounce"
    mp3 = out / f"{tag}-{a.voice}.mp3"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
                    "-af", "loudnorm=I=-16:TP=-1.5", "-ac", "1", "-b:a", "64k", str(mp3)], check=True)
    md = [f"# Pronunciation test, voice {a.voice}", "",
          "Listen to the MP3 and note the numbers that sound wrong. ⚠ = Whisper did not hear the word as written "
          "(often a sign it was said wrong, sometimes just an unusual word).", ""]
    section = None
    for n, sec, word, spoken, heard, ok in rows:
        if sec != section:
            md += ["", f"## {sec}", ""]
            section = sec
        extra = f" (read as “{spoken}”)" if spoken != word else ""
        md.append(f"{n}. {'' if ok else '⚠ '}{word}{extra}{'' if ok else f' — heard “{heard}”'}")
    (out / f"{tag}-{a.voice}.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    flagged = [r for r in rows if not r[5]]
    print(mp3)
    print(f"{len(flagged)} of {len(rows)} flagged by Whisper")
    for n, _, word, _, heard, _ in flagged:
        print(f"  {n}. {word}  -> {heard}")


if __name__ == "__main__":
    main()
