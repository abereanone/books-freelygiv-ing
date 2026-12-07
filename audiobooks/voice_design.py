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
# BSB cast voices (bible-voices.html). Each has its own lines, from Jonah where it speaks there.
# Narrator is british-elder-v3; these must sound clearly apart from it and from each other.
STUDIO = " Studio-quality audiobook recording, close microphone, no background noise."
CAST = {
    "god": ("A deep, calm, resonant male voice of great authority and gentleness. Unhurried and steady, never shouting, "
            "weighty and warm, majestic but tender, with a light British accent. Rich low tone without rasp." + STUDIO,
            "Get up! Go to the great city of Nineveh and proclaim to it the message that I give you. Have you any right "
            "to be angry? You cared about the plant, which you neither tended nor made grow. It sprang up in a night and "
            "perished in a night. So should I not care about the great city of Nineveh, which has more than one hundred "
            "and twenty thousand people who cannot tell their right hand from their left, and many cattle as well?"),
    "man-middle": ("A man in his late thirties with a clear, natural, mid-range baritone and a light British accent. "
                   "Expressive and human: he can sound afraid, stubborn, desperate in prayer, and bitterly angry. "
                   "Younger and lighter than an elderly narrator, not nasal." + STUDIO,
                   "I am a Hebrew. I worship Yahweh, the God of the heavens, who made the sea and the dry land. Pick me up, "
                   "and cast me into the sea, so it may quiet down for you. In my distress I called to Yahweh, and He "
                   "answered me. O Yahweh, is this not what I said while I was still in my own country? Please take my "
                   "life from me, for it is better for me to die than to live. I am angry enough to die!"),
    "man-old": ("A weathered man in his late sixties with a rough, slightly hoarse, lived-in voice and a plain working "
                "man's English accent. Kindly but urgent, the voice of an old ship's captain or a village elder." + STUDIO,
                "How can you sleep? Get up and call upon your God. Perhaps this God will consider us, so that we may not "
                "perish. The LORD be with you. Listen carefully, my daughter. Do not go and glean in another field, and do "
                "not go away from this place. Stay here close to my servant girls."),
    "ruler": ("A proud, commanding king in his fifties with a strong, cultured, resonant voice and a faintly foreign, "
              "Middle Eastern accent. Formal and regal, used to being obeyed, now sober and afraid." + STUDIO,
              "By the decree of the king and his nobles: Let no man or beast, herd or flock, taste anything at all. They "
              "must not eat or drink. Furthermore, let both man and beast be covered with sackcloth, and have everyone "
              "call out earnestly to God. Let each one turn from his evil ways and from the violence in his hands. Who "
              "knows? God may turn and relent; He may turn from His fierce anger, so that we will not perish."),
    "crowd": ("A group of several rough sailors speaking together in unison, many men's voices at once, frightened and "
              "urgent, shouting over a storm, as a chorus." + STUDIO,
              "Come! Let us cast lots to find out who is responsible for this calamity that is upon us. Tell us now, who "
              "is to blame for this calamity? What is your occupation, and where have you come from? What have you done? "
              "Please, O Yahweh, do not let us perish on account of this man's life! Do not charge us with innocent blood!"),
    # Ruth first (2026-12-03): Ruth, Esther, Mary, the Bride / Naomi, Hannah, Elizabeth.
    "woman-young": ("A young woman in her twenties with a warm, clear, gentle voice and a light British accent. "
                    "Sincere, humble and steadfast, soft but not breathy, tender and resolute in devotion." + STUDIO,
                    "Do not urge me to leave you or to turn from following you. For wherever you go, I will go, and "
                    "wherever you live, I will live; your people will be my people, and your God will be my God. Why "
                    "have I found such favor in your eyes that you should take notice of me, even though I am a "
                    "foreigner? I am your servant Ruth. Spread the corner of your garment over me, for you are a "
                    "kinsman-redeemer."),
    "woman-old": ("A woman in her sixties with a low, warm, slightly worn voice and a light British accent. Motherly "
                  "and wise, marked by grief and loss, able to sound bitter and then tender again." + STUDIO,
                  "Go back, each of you, to your mother's home. May Yahweh show you loving devotion, as you have shown "
                  "to your dead and to me. Do not call me Naomi. Call me Mara, because the Almighty has dealt quite "
                  "bitterly with me. I went away full, but Yahweh has brought me back empty. Wait, my daughter, until "
                  "you find out how things go, for he will not rest unless he has resolved the matter today."),
    # Main characters get their own voice (Michael 2026-12-04): clearly apart from the narrator (British
    # elder), God, Jonah (man-middle), the captain/Haggai (man-old) and Ruler (Middle Eastern accent).
    "amos": ("A rugged shepherd and fig farmer in his forties, plain-spoken and blunt, with an earthy, slightly rough "
             "tenor-baritone and a broad Yorkshire accent. Honest, urgent, unpolished, a countryman not a priest." + STUDIO,
             "Lord Yahweh, please forgive! How will Jacob survive, since he is so small? Lord Yahweh, please stop! How "
             "will Jacob survive, since he is so small? A plumb line. A basket of summer fruit. I was not a prophet, nor "
             "was I the son of a prophet; rather, I was a herdsman and a tender of sycamore-fig trees. But Yahweh took me "
             "from following the flock and said to me, Go, prophesy to My people Israel."),
    "hosea": ("A man in his early thirties, soft-spoken and wounded yet tender and faithful, with a warm light tenor "
              "and a gentle Irish lilt. Heartbroken love, quiet resolve." + STUDIO,
              "You must live with me for many days; you must not be promiscuous or belong to another, and I will do the "
              "same for you. Come, let us return to Yahweh. For He has torn us to pieces, but He will heal us; He has "
              "wounded us, but He will bind up our wounds. So let us know, let us press on to know Yahweh."),
    "boaz": ("A wealthy, gracious landowner in his fifties, warm and generous, with a rich, rounded, resonant baritone "
             "and a soft Scottish accent. Kindly, dignified, protective, a man of standing who speaks gently." + STUDIO,
             "Listen, my daughter. Do not go and glean in another field, and do not go away from this place, but stay "
             "here close to my servant girls. I have been made fully aware of all you have done for your mother-in-law. "
             "May Yahweh repay your work, and may you receive a rich reward from Yahweh, the God of Israel, under whose "
             "wings you have taken refuge. And now do not be afraid, my daughter. I will do for you whatever you request."),
    "esther": ("A young queen in her twenties, poised and graceful, with a clear, bright, refined voice and an elegant "
               "English accent. Brave though afraid, composed, regal yet humble." + STUDIO,
               "Go and assemble all the Jews who can be found in Susa, and fast for me. After that, I will go to the "
               "king, even though it is against the law. And if I perish, I perish! If I have found favor in your sight, "
               "O king, grant me my life as my petition, and the lives of my people as my request. The adversary and "
               "enemy is this wicked man: Haman!"),
    "mordecai": ("A grave, steadfast older man in his sixties, a faithful official at the king's gate, with a deep, "
                 "measured, slightly gravelly voice and a cultured Welsh accent. Wise, solemn, unbending." + STUDIO,
                 "Do not imagine that because you are in the king's palace you alone will escape the fate of all the "
                 "Jews. For if you remain silent at this time, relief and deliverance for the Jews will arise from "
                 "another place, but you and your father's house will perish. And who knows if perhaps you have come to "
                 "the kingdom for such a time as this?"),
    "haman": ("A proud, scheming royal official in his forties with a smooth, silky, self-satisfied voice and a crisp, "
              "upper-class English accent. Oily flattery to the king, contempt and wounded pride underneath." + STUDIO,
              "There is a certain people scattered and dispersed among the peoples of every province of your kingdom. "
              "Their laws are different from everyone else's, and they do not obey the king's laws. If it pleases the "
              "king, let a decree be issued to destroy them. Queen Esther invited no one but me to join the king at the "
              "banquet. Yet none of this satisfies me as long as I see Mordecai the Jew sitting at the king's gate."),
    # Psalms (Michael 2026-12-07): one sneering voice for a single mocker (the wicked man, the fool, the enemy, Doeg),
    # and David for the psalmist's own quoted words.
    "mocker": ("A scornful, arrogant man in his thirties with a sneering, mocking voice and a crisp English accent. "
               "Smug and contemptuous, a cold half-laugh under the words, sure that no one will ever call him to "
               "account. Not a cartoon villain: quiet, cutting scorn." + STUDIO,
               "I will not be moved; from age to age I am free of distress. God has forgotten; He hides His face and "
               "never sees. You will never call me to account. There is no God. I have overcome him. David has gone "
               "to the house of Ahimelech. Where is your God now? Let the LORD deliver him, since He delights in him."),
    "david": ("King David in his prime, a man in his forties with a warm, earnest, expressive baritone and a light "
              "British accent. A shepherd-poet and a king: tender in sorrow, bold in praise, plain-spoken and sincere, "
              "never theatrical." + STUDIO,
              "O LORD, deliver my soul! I am greatly afflicted. Why have You forgotten me? Why must I walk in sorrow "
              "because of the enemy's oppression? You are my refuge and my fortress, my God, in whom I trust. My foot "
              "is slipping. O my God, do not take me in the midst of my days! Your years go on through all generations."),
    "crowd-women": ("A group of several village women speaking together in unison, many women's voices at once, "
                    "warm and joyful, some young and some older, as a chorus." + STUDIO,
                    "Can this be Naomi? Blessed be Yahweh, who has not left you this day without a kinsman-redeemer. "
                    "May his name become famous in Israel. He will renew your life and sustain you in your old age. "
                    "For your daughter-in-law, who loves you and is better to you than seven sons, has given him birth. "
                    "A son has been born to Naomi!"),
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
    ap.add_argument("--cast", action="store_true", help="BSB cast voices (bible-voices.html), each with its own lines")
    ap.add_argument("--save", nargs=2, metavar=("GENERATED_ID", "NAME"))
    a = ap.parse_args()
    if a.save:
        save(*a.save)
    elif a.cast:
        for name, (desc, text) in CAST.items():
            if not a.only or name in a.only:
                design(None, {name: desc}, text, previews=3)
    elif a.contemporary:
        design(a.only, CONTEMPORARY, WESTERN_TEXT, previews=2)
    elif a.preacher:
        design(a.only, PREACHER, PREACHER_TEXT, previews=2)
    elif a.western:
        design(a.only, WESTERN, WESTERN_TEXT, previews=1)
    else:
        design(a.only)
