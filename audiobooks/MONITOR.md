# Audiobook monitor

Morning checks of the nightly run (audiobook-morning-check task). Newest at the bottom. Times US Eastern.

## 2026-12-03

- **What ran:** the 01:00 nightly ran (result 0) but recorded nothing: every book left in the queue is
  `audio: not-ready`. The work was the evening run before it, 21:59 to 00:09: Psalms (BSB, voice
  british-elder-v3), 211,501 new chars for 103,456 credits, finished, now published.
- **Cost:** 0.489 credits/char. Over the 0.35 flag, but expected: v3 bills about twice Turbo (0.24). No
  run spent more than its share. The fault was in the pipeline: nightly.py kept one ratio for all
  models, so the v3 night halved the budget for the next Turbo book (tonight's share would have been
  17,188 chars instead of about 35,000). **Fixed:** `credits_per_char.json` now keeps a ratio per model
  (turbo 0.24, v3 0.489). Each book's budget uses its own model's ratio, and a night that mixes two
  models doesn't overwrite either ratio.
- **Checker false alarms (40 of the Psalms' 50 flags):** "choirmaster" heard as "Choir Master",
  "ascents" as "a sense", "A Psalm" as "Assam" (silent p), Jeduthun/Jeduthan, Ezrahite/Esrahite,
  Asaph written as Asaph against the respelling Ay-saff, and "Look for the…" (Whisper invented "Look";
  word timings show nothing before "for"). **Fixed in `ab/check.py`:** lexicon respellings are compared
  back to the real spelling, and Whisper's splits, joins and proper-name spellings of long words (5+
  letters, 75% alike) count as the word. A skipped word is still flagged. The same change clears 7 old
  Psalm 119 false alarms (Coglin, DAH-let, Afterword).
- **Real faults found:** the one take of "A Psalm of Ay-saff." and of "A Maskil of Ay-saff." is heard
  as "ISEF" (probably "Eye-saff"). Each take is reused in several psalms: **Psalms 50, 73, 79, 82**
  and **74, 78**. The respelling isn't at fault: two fresh v3 takes of it were heard as "Asaph". These
  two lines need a re-record. Not done this morning, because another session was rebuilding the Psalms
  MP3s at the time and the Psalms are already on R2.
- **Michael:** listen to the heading of Psalm 50 or 73. If it says "Eye-saff", run
  `python audiobooks/make_audiobook.py berean-standard-bible --engine elevenlabs --voice british-elder-v3 --fix`
  and replace psa-050, 073, 074, 078, 079 and 082 on R2. Also check by ear: Psalm 16's "Miktam"
  (heard "MCTAM") and Psalm 81's "Asaph" (heard "Aseth").
- No voice is chosen for our-sin-his-mercy yet (1140 of 1190 segments already in British Elder).
