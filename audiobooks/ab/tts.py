"""Text to speech, one segment (a paragraph or part of one) at a time, cached.

Engines:
  kokoro       local, free (sherpa-onnx, audiobooks/models/kokoro-multi-lang-v1_0)
  elevenlabs   API; key ELEVENLABS_API_KEY in the repo's .env (never committed)

Every result is cached at work/<slug>/<engine>-<voice>/<sha1>.wav, keyed on engine, model,
voice, settings and the segment's text, so a re-run (or a changed neighbouring paragraph)
never pays twice. ElevenLabs results also keep their character timing (<sha1>.json) for
captions.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import time
import wave
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
REPO = ROOT.parent
RATE = 24000

KOKORO_DIR = ROOT / "models" / "kokoro-multi-lang-v1_0"
KOKORO_VOICES = {
    "en": "am_michael", "es": "em_alex",
}


def env(key: str) -> str | None:
    if os.environ.get(key):
        return os.environ[key]
    f = REPO / ".env"
    if f.exists():
        for line in f.read_text(encoding="utf-8").splitlines():
            if line.strip().startswith(key + "="):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    return None


def write_wav(path: Path, samples: np.ndarray, rate: int = RATE) -> None:
    pcm = (np.clip(samples, -1, 1) * 32767).astype("<i2")
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with wave.open(str(tmp), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm.tobytes())
    tmp.replace(path)


def read_wav(path: Path) -> np.ndarray:
    with wave.open(str(path), "rb") as w:
        assert w.getframerate() == RATE and w.getnchannels() == 1
        return np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float32) / 32767


def trim_end(a: np.ndarray, keep: float = 0.15) -> np.ndarray:
    """Cut trailing silence to `keep` seconds (the pause between lines is added when assembling)."""
    w = 240
    n = len(a) // w
    if not n:
        return a
    frames = np.sqrt(np.mean(a[:n * w].reshape(-1, w) ** 2, axis=1))
    loud = np.nonzero(frames > 10 ** (-45 / 20))[0]
    return a[:min(len(a), (loud[-1] + 1) * w + int(keep * RATE))] if len(loud) else a


class Kokoro:
    name = "kokoro"

    def __init__(self, voice: str | None = None, lang: str = "en", speed: float = 1.0):
        import sherpa_onnx
        self.voice = voice or KOKORO_VOICES.get(lang, "am_michael")
        self.speed = speed
        self.lang = lang
        names = self._speakers()
        if self.voice not in names:
            raise SystemExit(f"unknown Kokoro voice {self.voice}; try one of {', '.join(names)}")
        self.sid = names.index(self.voice)
        d = KOKORO_DIR
        lexicon = ",".join(str(d / f) for f in ("lexicon-us-en.txt", "lexicon-zh.txt"))
        cfg = sherpa_onnx.OfflineTtsConfig(
            model=sherpa_onnx.OfflineTtsModelConfig(
                kokoro=sherpa_onnx.OfflineTtsKokoroModelConfig(
                    model=str(d / "model.onnx"), voices=str(d / "voices.bin"), tokens=str(d / "tokens.txt"),
                    data_dir=str(d / "espeak-ng-data"), dict_dir=str(d / "dict"),
                    lexicon=lexicon if lang == "en" else "", lang="" if lang == "en" else lang),
                num_threads=max(1, (os.cpu_count() or 4) - 1)),
            max_num_sentences=1)
        self.tts = sherpa_onnx.OfflineTts(cfg)

    @staticmethod
    def _speakers() -> list:
        import onnxruntime
        s = onnxruntime.InferenceSession(str(KOKORO_DIR / "model.onnx"), providers=["CPUExecutionProvider"])
        return s.get_modelmeta().custom_metadata_map["speaker_names"].split(",")

    def key(self) -> str:
        return f"kokoro-v1.0|{self.voice}|{self.speed}"

    def synth(self, text: str, prev: str = "", nxt: str = "") -> tuple[np.ndarray, dict | None]:
        a = self.tts.generate(text, sid=self.sid, speed=self.speed)
        assert a.sample_rate == RATE, a.sample_rate
        return np.asarray(a.samples, dtype=np.float32), None


class ElevenLabs:
    name = "elevenlabs"
    URL = "https://api.elevenlabs.io/v1/text-to-speech/{voice}/with-timestamps"

    def __init__(self, voice: str, model: str = "eleven_turbo_v2_5", lang: str = "en",
                 stability: float = 0.5, similarity: float = 0.75, speed: float = 1.0, style: float | None = None):
        import requests
        self.http = requests.Session()
        self.key_ = env("ELEVENLABS_API_KEY")
        if not self.key_:
            raise SystemExit("ELEVENLABS_API_KEY is not set (add it to books-freelygiv-ing/.env)")
        self.voice, self.model, self.lang = voice, model, lang
        self.settings = {"stability": stability, "similarity_boost": similarity, "speed": speed}
        if style is not None:
            self.settings["style"] = style

    def key(self) -> str:
        return f"elevenlabs|{self.model}|{self.voice}|{json.dumps(self.settings, sort_keys=True)}"

    def remaining(self) -> dict:
        r = self.http.get("https://api.elevenlabs.io/v1/user/subscription", headers={"xi-api-key": self.key_}, timeout=30)
        r.raise_for_status()
        j = r.json()
        return {"used": j["character_count"], "limit": j["character_limit"], "reset_unix": j.get("next_character_count_reset_unix")}

    def synth(self, text: str, prev: str = "", nxt: str = "") -> tuple[np.ndarray, dict | None]:
        v3 = self.model == "eleven_v3"
        # v3 drops the end of the last word ("Of Solomon." stopped mid-"n", 3 of 3 takes, 2026-12-06), on both
        # endpoints. A trailing [pause] tag moves the cut into silence, which trim_end() then shortens.
        body = {"text": text + " [pause]" if v3 else text, "model_id": self.model, "voice_settings": self.settings}
        if self.model != "eleven_v3":   # v3 takes no previous/next text
            # No next_text: with it, Turbo starts saying the next line and the clip ends cut off in that sound
            # (tested 2026-12-05: 4 of 4 takes cut with next_text, 0 of 8 without). previous_text keeps the flow.
            body.update({"previous_text": prev[-1000:] or None})
        if self.lang != "en":
            body["language_code"] = self.lang
        for attempt in range(6):
            r = self.http.post(self.URL.format(voice=self.voice), params={"output_format": "pcm_24000"},
                               headers={"xi-api-key": self.key_}, json=body, timeout=300)
            if r.status_code in (429, 500, 502, 503, 504):
                time.sleep(min(60, 2 ** attempt * 3))
                continue
            r.raise_for_status()
            j = r.json()
            pcm = np.frombuffer(base64.b64decode(j["audio_base64"]), "<i2").astype(np.float32) / 32767
            return (trim_end(pcm) if v3 else pcm), j.get("alignment")
        r.raise_for_status()
        raise RuntimeError("ElevenLabs kept failing")


def presets() -> dict:
    """Michael's named voices: queue.yaml `voices:` (voice id, model, stability, style)."""
    import yaml
    q = yaml.safe_load((Path(__file__).resolve().parent.parent / "queue.yaml").read_text(encoding="utf-8")) or {}
    return q.get("voices") or {}


def engine(name: str, voice: str | None, lang: str):
    if name == "kokoro":
        return Kokoro(voice, lang)
    if name == "elevenlabs":
        if not voice:
            raise SystemExit("--voice is required for elevenlabs (a preset name from queue.yaml, or a voice id)")
        p = presets().get(voice)
        if p:
            return ElevenLabs(p["id"], model=p.get("model", "eleven_turbo_v2_5"), lang=lang,
                              stability=p.get("stability", 0.5), similarity=p.get("similarity", 0.75),
                              speed=p.get("speed", 1.0), style=p.get("style"))
        return ElevenLabs(voice, lang=lang)
    raise SystemExit(f"unknown engine {name}")


def cache_path(work: Path, eng, text: str) -> Path:
    h = hashlib.sha1(f"{eng.key()}\n{text}".encode("utf-8")).hexdigest()
    voice = getattr(eng, "voice", "default")
    return work / f"{eng.name}-{voice}" / f"{h}.wav"


def render(eng, work: Path, text: str, prev: str = "", nxt: str = "") -> tuple[Path, bool]:
    """Returns (wav path, True if it was generated now rather than found in the cache)."""
    p = cache_path(work, eng, text)
    if p.exists():
        return p, False
    samples, alignment = eng.synth(text, prev, nxt)
    write_wav(p, samples)
    if alignment:
        p.with_suffix(".json").write_text(json.dumps(alignment), encoding="utf-8")
    return p, True
