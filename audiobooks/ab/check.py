"""Listen back with Whisper and flag segments the narrator skipped, garbled or padded.

Numbers are dropped from both sides before comparing (Whisper writes "17" or "seventeen"
at whim), and so is punctuation. A segment is flagged when the word match is below
MIN_MATCH, or when its length per character is far from the book's median (a hallucinated
repeat runs long; a skip runs short).
"""
from __future__ import annotations

import difflib
import re
import statistics
import wave
from pathlib import Path

MIN_MATCH = 0.85
NUMBER_WORDS = set("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
                   "fifteen sixteen seventeen eighteen nineteen twenty thirty forty fifty sixty seventy "
                   "eighty ninety hundred thousand first second third and".split())

_model = None
SECOND_HINT = {"en": "Chapter 1. Part 1. Psalm 119, verses 1 to 8.", "es": "Capítulo 1. Parte 1. Salmo 119, versículos 1 al 8."}


def model(lang: str):
    global _model
    if _model is None:
        from faster_whisper import WhisperModel
        _model = WhisperModel("small.en" if lang == "en" else "small", device="cpu", compute_type="int8")
    return _model


def words(text: str) -> list:
    text = text.lower().replace("’", "'")
    ws = re.findall(r"[a-záéíóúñü']+", text)
    return [w.strip("'") for w in ws if w.strip("'") and w not in NUMBER_WORDS]


def duration(wav: Path) -> float:
    with wave.open(str(wav), "rb") as w:
        return w.getnframes() / w.getframerate()


def match(expected: str, heard: str) -> float:
    a, b = words(expected), words(heard)
    if not a:
        return 1.0
    return difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()


def transcribe(wav: Path, lang: str, hint: str = "", beam: int = 1) -> str:
    segs, _ = model(lang).transcribe(str(wav), language=lang, beam_size=beam, vad_filter=False,
                                     condition_on_previous_text=False, initial_prompt=hint[:200] or None)
    return " ".join(s.text for s in segs)


def check_segments(segments: list, lang: str, log=print) -> list:
    """segments: [{"id", "text", "wav"}]. Returns the flagged ones with the reason."""
    rates = [duration(Path(s["wav"])) / max(1, len(s["text"])) for s in segments]
    med = statistics.median(rates) if rates else 0
    flagged = []
    for i, (s, rate) in enumerate(zip(segments, rates)):
        heard = transcribe(Path(s["wav"]), lang)
        m = match(s["text"], heard)
        if m < MIN_MATCH:
            # Second listen before flagging: small.en drops "Chapter" before a number and invents words
            # in short headings ("Psalm Wonder 19"). A neutral hint (never the expected text) and a
            # wider beam fixed every false alarm in Psalm 119 while still missing a skipped word.
            again = transcribe(Path(s["wav"]), lang, SECOND_HINT.get(lang, ""), beam=5)
            m2 = match(s["text"], again)
            if m2 > m:
                heard, m = again, m2
        reasons = []
        if m < MIN_MATCH:
            reasons.append(f"words match {m:.0%}")
        if len(s["text"]) > 40 and med and not (0.6 * med <= rate <= 1.6 * med):
            reasons.append(f"length {rate / med:.1f}x the usual")
        s["match"] = round(m, 3)
        if reasons:
            flagged.append({**s, "heard": heard, "why": "; ".join(reasons)})
        if (i + 1) % 25 == 0:
            log(f"  checked {i + 1}/{len(segments)}")
    return flagged
