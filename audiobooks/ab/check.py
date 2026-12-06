"""Listen back with Whisper and flag segments the narrator skipped, garbled or padded, or that end cut off.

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
    text = re.sub(r"\[[^\]]*\]", " ", text)          # v3 delivery notes ("[angry]") are not spoken
    text = text.lower().replace("’", "'")
    ws = re.findall(r"[a-záéíóúñü']+", text)
    ws = [w.strip("'") for w in ws if w.strip("'") and w not in NUMBER_WORDS]
    return [w[1:] if w.startswith("ps") else w for w in ws]   # silent p: "a psalm" is heard as "Assam"


def duration(wav: Path) -> float:
    with wave.open(str(wav), "rb") as w:
        return w.getnframes() / w.getframerate()


def cast_duration(wav: Path) -> float:
    """A cast segment's length once the build trims its silence (assemble.tidy: -45 dB, 40 ms kept)."""
    import numpy as np
    from .tts import RATE, read_wav
    a = read_wav(wav)
    win = int(0.01 * RATE)
    if len(a) < win * 4:
        return len(a) / RATE
    frames = np.sqrt(np.mean(a[:len(a) // win * win].reshape(-1, win) ** 2, axis=1))
    loud = np.nonzero(frames > 10 ** (-45 / 20))[0]
    return (loud[-1] + 1 - loud[0]) * 0.01 + 0.08 if len(loud) else len(a) / RATE


def _close(x: str, y: str) -> bool:
    return difflib.SequenceMatcher(None, x, y, autojunk=False).ratio() >= 0.75


def _respelled() -> list:
    """lexicon.yaml respellings, reversed: Whisper may write the real spelling (Asaph) or not."""
    try:
        from .speech import LEXICON
    except ImportError:
        return []
    return [(re.compile(rf"\b{re.escape(v)}\b"), re.sub(r"\\(.)", r"\1", pat.pattern[2:-2])) for pat, v in LEXICON]


RESPELLED = _respelled()


def _align(a: list, b: list) -> list:
    """Spelling slack for long words only (5+ letters): Whisper splits compounds ("choir master",
    "a sense" for ascents) and spells proper names its own way (Jeduthen, Esrahite). A heard word,
    or two heard words joined, within 75% of an expected word is taken as that word; one heard word
    within 75% of two expected words run together ("Assam" for "a psalm") is taken as both."""
    want = set(a)
    long = [w for w in want if len(w) >= 5]
    pairs = {x + y: (x, y) for x, y in zip(a, a[1:]) if len(x + y) >= 5}
    out, i = [], 0
    while i < len(b):
        w = b[i]
        nxt = b[i + 1] if i + 1 < len(b) else ""
        if nxt and nxt not in want and not any(_close(nxt, x) or _close(w, x) for x in long):
            hit = next((x for x in long if _close(w + nxt, x)), None)
            if hit:
                out.append(hit)
                i += 2
                continue
        if w not in want:
            pair = next((pairs[x] for x in pairs if _close(w, x)), None)
            if pair:
                out.extend(pair)
                i += 1
                continue
            w = next((x for x in long if _close(w, x)), w)
        out.append(w)
        i += 1
    return out


def match(expected: str, heard: str) -> float:
    real = expected
    for p, k in RESPELLED:
        real = p.sub(lambda _m, k=k: k, real)
    best = 0.0
    for text in {expected, real}:
        a = words(text)
        if not a:
            return 1.0
        b = _align(a, words(heard))
        best = max(best, difflib.SequenceMatcher(None, a, b, autojunk=False).ratio())
    return best


def transcribe(wav: Path, lang: str, hint: str = "", beam: int = 1) -> str:
    segs, _ = model(lang).transcribe(str(wav), language=lang, beam_size=beam, vad_filter=False,
                                     condition_on_previous_text=False, initial_prompt=hint[:200] or None)
    return " ".join(s.text for s in segs)


def end_blip(wav: Path) -> bool:
    """A sound that starts after the last word has died away and is cut short (Psalm 8's title, 2026-12-06):
    in the last 0.3 s, a near-silent 20 ms frame followed by a louder one."""
    from .tts import read_wav
    import numpy as np
    a = read_wav(wav)
    w = 480
    tail = a[-15 * w:]
    fr = [float(np.sqrt(np.mean(tail[k * w:(k + 1) * w] ** 2))) * 32767 for k in range(len(tail) // w)]
    for i, v in enumerate(fr):
        if v < 200 and any(x > 300 for x in fr[i + 1:]):
            return True
    return False


def cut_off(wav: Path) -> bool:
    """The clip ends in a burst of sound after its silence: the narrator began the next line and was cut
    (ElevenLabs Turbo given next_text, 2026-12-05). A clean clip ends in near silence."""
    import wave
    import numpy as np
    with wave.open(str(wav), "rb") as w:
        sr = w.getframerate()
        a = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float32)
    if len(a) < sr // 2:
        return False
    return float(np.sqrt(np.mean(a[-int(0.1 * sr):] ** 2))) > 1000


def check_segments(segments: list, lang: str, log=print) -> list:
    """segments: [{"id", "text", "wav"}]. Returns the flagged ones with the reason."""
    # v3 delivery notes ("[faint, despairing]") are not spoken: leave them out of the length per
    # character, or every cast line with a note looks short (Jonah 4, 2026-12-03).
    spoken = [re.sub(r"\[[^\]]*\]\s*", "", s["text"]) for s in segments]
    # A cast line's silence at either end is trimmed in the build, so measure it trimmed: v3 can leave
    # 2 s of air after a line (Jonah 2:10, 2026-12-03). Narrator segments keep theirs, and so do the MP3s.
    rates = [(cast_duration if s.get("cast") else duration)(Path(s["wav"])) / max(1, len(t))
             for s, t in zip(segments, spoken)]
    med = statistics.median(rates) if rates else 0
    flagged = []
    for i, (s, rate, said) in enumerate(zip(segments, rates, spoken)):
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
        if not s.get("cast") and cut_off(Path(s["wav"])):   # cast runs are trimmed in the build
            reasons.append("ends cut off")
        if len(said) > 40 and med and not (0.6 * med <= rate <= 1.6 * med):
            reasons.append(f"length {rate / med:.1f}x the usual")
        s["match"] = round(m, 3)
        if reasons:
            flagged.append({**s, "heard": heard, "why": "; ".join(reasons)})
        if (i + 1) % 25 == 0:
            log(f"  checked {i + 1}/{len(segments)}")
    return flagged
