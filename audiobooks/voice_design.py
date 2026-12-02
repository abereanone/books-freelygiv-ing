"""Design narrator voices with ElevenLabs Voice Design, for choosing by ear.

    python audiobooks/voice_design.py                 # every description in DESCRIPTIONS, 3 previews each
    python audiobooks/voice_design.py --only warm-baritone
    python audiobooks/voice_design.py --save GENERATED_ID "Name"   # keep a preview as an account voice

Previews go to out/_samples/design-<name>-<n>.mp3, with their generated ids in
out/_samples/design.json. Saving gives the voice id make_audiobook.py --voice takes.
"""
from __future__ import annotations

import argparse
import base64
import json
import sys
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from ab import speech  # noqa: E402
from ab.tts import env  # noqa: E402
from voice_samples import PASSAGE  # noqa: E402

API = "https://api.elevenlabs.io/v1"
WESTERN_TEXT = (
    "On the Election of Infants, by Michael Coughlin. Thus saith the LORD: Behold, I have set before you the way "
    "of life, and the way of death. Melchizedek, king of Salem, brought out bread and wine; he was priest of God "
    "Most High. And Jesus went out to the Mount of Olives, to a place called Gethsemane. The Puritans, men like "
    "Richard Sibbes, John Owen and John Flavel, wrote of propitiation, justification and the sanctification of the saints."
)
WESTERN = {
    "frontier-preacher": "A deep-voiced American man in his sixties with a slow, warm, gravelly bass voice and a gentle "
                         "Western drawl, like an old frontier preacher reading the Bible by lamplight in 1910. Unhurried, "
                         "sincere, weathered. Studio-quality audiobook narration, no background noise.",
    "old-cowboy": "An older American cowboy from the early 1900s with a deep, resonant, slightly rough voice and a relaxed "
                  "Texas drawl. Calm, plain-spoken and kind, a natural storyteller. Studio-quality audiobook narration, "
                  "no background noise.",
    "prairie-baritone": "A middle-aged American man with a rich, deep baritone and a light rural Western accent, warm and "
                        "earnest, with the measured old-fashioned cadence of an early twentieth century radio storyteller. "
                        "Studio-quality audiobook narration, no background noise.",
    "range-elder": "A deep, low, resonant American male voice, around seventy, with a soft Southwestern drawl and a "
                   "dignified, reverent, old-time manner of speaking, like a rancher-elder reading Scripture aloud. "
                   "Studio-quality audiobook narration, no background noise.",
}
CONTEMPORARY = {
    "modern-raspy": "A contemporary American man in his forties with a warm baritone voice and a slight natural rasp. "
                    "He reads slowly and calmly with a relaxed, conversational, modern audiobook delivery, unhurried "
                    "and sincere. Studio-quality recording, close microphone, no background noise.",
    "modern-gravel": "A present-day American male narrator, about fifty, with a deep, smooth baritone that has a light "
                     "gravelly texture. Slow, steady, intimate pacing, natural and understated, like a modern bestselling "
                     "audiobook. Studio-quality recording, no background noise.",
}
PREACHER_TEXT = (
    "The God who holds you over the pit of hell, much as one holds a spider or some loathsome insect over the fire, "
    "abhors you and is dreadfully provoked. His wrath toward you burns like fire. He looks on you as worthy of nothing "
    "but to be cast into the fire. And yet nothing but his hand keeps you from falling into the fire every moment. "
    "Come to Christ! The door of mercy stands wide open, and he calls and cries with a loud voice to poor sinners."
)
PREACHER = {  # Michael 2026-12-02: "a booming preacher voice, deep baritone with more gravel and a slight british accent"
    "booming-preacher": "A powerful, booming male preacher in his fifties with a deep baritone voice full of gravel and "
                        "grit, and a slight British accent. Commanding and earnest, with the weight and conviction of a "
                        "great revival preacher in a stone church. Studio-quality audiobook narration, no background noise.",
    "gravel-pulpit": "A deep, resonant baritone with a heavy gravelly rasp and a light English accent, a mature preacher "
                     "around sixty. Bold, solemn and urgent, his voice fills the room, yet every word is clear and "
                     "deliberate. Studio-quality audiobook narration, no background noise.",
    "revival-baritone": "An older male evangelist with a big, rumbling, gravel-textured baritone and a subtle British "
                        "accent. He speaks slowly with gravity and fire, rising with conviction, warm underneath the "
                        "thunder. Studio-quality audiobook narration, no background noise.",
}
DESCRIPTIONS = {
    "warm-baritone": "A mature American man in his fifties with a warm, rich baritone voice. He reads slowly and "
                     "clearly, with calm authority and gentle warmth, like a pastor reading Scripture aloud. "
                     "Studio-quality audiobook narration, no background noise.",
    "british-elder": "An older British man in his sixties with a deep, dignified, resonant voice and received "
                     "pronunciation. Measured, unhurried, thoughtful classic audiobook narration. "
                     "Studio-quality recording, no background noise.",
    "plain-steady": "A middle-aged American man with a clear, plain-spoken, steady mid-range voice. Sincere and "
                    "earnest without drama, even pacing, easy to listen to for hours. Studio-quality audiobook "
                    "narration, no background noise.",
}


def headers() -> dict:
    k = env("ELEVENLABS_API_KEY")
    if not k:
        raise SystemExit("ELEVENLABS_API_KEY is not set")
    return {"xi-api-key": k}


def design(only: list[str] | None, descriptions: dict = None, passage: str = PASSAGE, previews: int = 3) -> None:
    out = ROOT / "out" / "_samples"
    out.mkdir(parents=True, exist_ok=True)
    log_path = out / "design.json"
    log = json.loads(log_path.read_text(encoding="utf-8")) if log_path.exists() else {}
    text = speech.spoken(passage)
    for name, desc in (descriptions or DESCRIPTIONS).items():
        if only and name not in only:
            continue
        r = requests.post(f"{API}/text-to-voice/design", headers=headers(), timeout=300,
                          json={"voice_description": desc, "text": text, "model_id": "eleven_multilingual_ttv_v2"})
        if not r.ok:
            raise SystemExit(f"{name}: {r.status_code} {r.text[:500]}")
        for i, p in enumerate(r.json()["previews"][:previews], 1):
            mp3 = out / f"design-{name}-{i}.mp3"
            mp3.write_bytes(base64.b64decode(p["audio_base_64"]))
            log[f"{name}-{i}"] = {"generated_voice_id": p["generated_voice_id"], "description": desc}
            print(mp3)
    log_path.write_text(json.dumps(log, indent=2), encoding="utf-8")


def save(gen_id: str, name: str) -> None:
    log_path = ROOT / "out" / "_samples" / "design.json"
    log = json.loads(log_path.read_text(encoding="utf-8")) if log_path.exists() else {}
    desc = next((v["description"] for v in log.values() if v["generated_voice_id"] == gen_id), "Audiobook narrator")
    r = requests.post(f"{API}/text-to-voice", headers=headers(), timeout=120,
                      json={"voice_name": name, "voice_description": desc[:1000], "generated_voice_id": gen_id})
    if not r.ok:
        raise SystemExit(f"{r.status_code} {r.text[:500]}")
    print(r.json()["voice_id"])


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--contemporary", action="store_true", help="modern raspy baritones, two previews each")
    ap.add_argument("--western", action="store_true", help="the early-1900s western set, one preview each")
    ap.add_argument("--preacher", action="store_true", help="booming British preacher set (Sinners, All of Grace)")
    ap.add_argument("--save", nargs=2, metavar=("GENERATED_ID", "NAME"))
    a = ap.parse_args()
    if a.save:
        save(*a.save)
    elif a.contemporary:
        design(a.only, CONTEMPORARY, WESTERN_TEXT, previews=2)
    elif a.preacher:
        design(a.only, PREACHER, PREACHER_TEXT, previews=2)
    elif a.western:
        design(a.only, WESTERN, WESTERN_TEXT, previews=1)
    else:
        design(a.only)
