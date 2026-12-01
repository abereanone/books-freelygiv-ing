"""Read the same passage in several voices, for choosing a narrator by ear.

    python audiobooks/voice_samples.py                       # Kokoro: the usual English candidates
    python audiobooks/voice_samples.py --voices bm_george am_onyx
    python audiobooks/voice_samples.py --engine elevenlabs --voices VOICE_ID1 VOICE_ID2

Writes out/_samples/<engine>-<voice>.mp3.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from ab import speech, tts  # noqa: E402

PASSAGE = (
    "Position 1: We know that ALL infants go to Hell when they die. "
    "This position takes the hard stance on the gospel call. If faith comes by hearing—and hearing by "
    "the Word of Christ (Rom 10:17)—then logically, anyone who cannot understand the preached Word or "
    "does not hear the preached Word is condemned by the original sin of Adam. "
    "Thus saith the LORD: “Behold, I have set before you the way of life, and the way of death.”"
)
KOKORO_EN = ["am_michael", "am_onyx", "am_fenrir", "bm_george", "bm_lewis", "bm_daniel", "af_heart", "bf_emma"]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--engine", default="kokoro", choices=["kokoro", "elevenlabs"])
    ap.add_argument("--voices", nargs="*")
    ap.add_argument("--text", default=PASSAGE)
    a = ap.parse_args()
    voices = a.voices or (KOKORO_EN if a.engine == "kokoro" else [])
    out = ROOT / "out" / "_samples"
    out.mkdir(parents=True, exist_ok=True)
    text = speech.spoken(a.text)
    for v in voices:
        eng = tts.engine(a.engine, v, "en")
        wav, _ = tts.render(eng, ROOT / "work" / "_samples", text)
        mp3 = out / f"{a.engine}-{v}.mp3"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(wav), "-af", "loudnorm=I=-16:TP=-1.5",
                        "-b:a", "96k", str(mp3)], check=True)
        print(mp3)


if __name__ == "__main__":
    main()
