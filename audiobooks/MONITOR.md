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

## 2026-12-04

- **What ran:** the 01:00 nightly ran (result 0) and recorded nothing again: every queued book is
  `audio: not-ready` except our-sin-his-mercy, which still has no voice. All recording was done by hand
  in other sessions: Bible books in british-elder-v3 with cast voices (Jonah, James, Jude, Lamentations,
  Joel, Obadiah, Micah, Nahum, Zephaniah, Malachi, Hebrews yesterday; Hosea, Amos, Haggai, Habakkuk
  this morning).
- **Cost:** 186,108 new chars for 97,410 credits (07:40 yesterday to 07:44 today), 0.52 credits/char.
  Over 0.35, but that is v3 (0.489 measured) plus the cast voice designs. **184,752 credits left for 29
  nights.** A day of hand runs spent about 18 nights' share (tonight's share is 22,162 Turbo chars, about
  5,300 credits). At yesterday's pace the allowance runs out in two days, and the nightly books get nothing.
- **Real fault:** the take of "Jonah 1." says "Jonah, Chapter 1" (heard the same three ways; 1.84 s, a
  pause after "Jonah"). Flagged in the evening run and left in; Jonah is already on R2. Not re-recorded:
  replacing jon-001 on R2 needs Michael.
- **False alarms, checker fixed (`ab/check.py`):** the length test counted v3 delivery notes
  ("[faint, despairing]"), which are not spoken, so every noted cast line looked short (Jonah 4:3, 4:9).
  And it timed cast lines with v3's trailing air (2.35 s after Jonah 2:10), which the build trims. Notes
  are now left out of the character count and cast lines are timed trimmed, as the build does. Jonah
  re-checked: 3 flags down to 1 (the real one).
- **Michael:** listen to the start of Jonah 1; if it says "Chapter", re-record that line and replace
  jon-001 on R2. Decide whether hand-run Bible books keep their pace with the allowance this low. Still
  open from yesterday: the Asaph headings (Psalms 50, 73, 74, 78, 79, 82) and a voice for our-sin-his-mercy.

## 2026-12-05

- **What ran:** the 01:00 nightly ran (result 0) and recorded nothing: every queued book is still
  `audio: not-ready` except our-sin-his-mercy, which still has no voice. By hand yesterday afternoon:
  Ruth with the full cast (103 segments, 12,943 chars, v3); Whisper flagged 0 of 103 (99.4% word match).
- **Cost:** 8,482 credits used between 07:44 yesterday and 01:00 today, all hand work (Ruth plus the
  women's chorus voice take). **176,270 credits left for 28 nights**, about 6,300 a night. Nothing to fix.
- **Michael:** still open: a voice for our-sin-his-mercy, the start of Jonah 1 ("Chapter"), the Asaph headings.
