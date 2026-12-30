# Audiobooks

Turns a book on books.freely.giving into chapter MP3s, a whole-book M4B and a manifest the site
reads. The plan, order and costs are in [PLAN.md](PLAN.md).

```
python audiobooks/make_audiobook.py SLUG --stage text     # spoken script + cost, no audio
python audiobooks/make_audiobook.py SLUG                  # text, audio (Kokoro), Whisper check, build
python audiobooks/make_audiobook.py SLUG --chapters 1-2   # a sample
python audiobooks/make_audiobook.py SLUG --engine elevenlabs --voice VOICE_ID
```

The nightly run (`nightly.py`) records queue.yaml's books in order, but only those with
`audio: ready` in book.yaml, not hidden, and with their own voice in the queue (see CLAUDE.md).
`python audiobooks/status.py` shows where every book stands.
Narration prep tries each Claude sign-in in turn (`~/.claude`, then `~/.claude-alt*`) and moves
on at a usage limit; a book is not recorded until its prep is complete.

Run from the repo root. Python 3.13 with `sherpa_onnx`, `faster_whisper`, `bs4`, `pymupdf`, `pyyaml`,
`numpy`, and ffmpeg on the PATH. The Kokoro model goes in `models/kokoro-multi-lang-v1_0/`
(from the sherpa-onnx `tts-models` release, ~350 MB; not in git). ElevenLabs needs
`ELEVENLABS_API_KEY` in the repo's `.env`.

## Steps

1. **Text in** (`ab/sources.py`). Read Online HTML first, then EPUB, then PDF; the BSB comes
   from `C:/code/confession/shared/data/bsb.json`. Footnotes, tables of contents, indexes,
   title and copyright pages are left out. Per-book settings go in `books/SLUG.yaml`
   (`source`, `skip_chapters`, `pdf: {skip_pages, chapter, part}`).
   It warns when a book's EPUB and HTML disagree: the markdown-book EPUBs drop text after
   footnote calls (Election -8%, Psalm 119 -19%, found 2026-12-01).
2. **Narration prep** (`ab/prep.py`). A cached Claude pass (`claude -p`, local login) over each
   paragraph that has italics, a parenthetical aside, a symbol or a very long sentence: asides
   become dashes, italics are handled by purpose, breath points added. Punctuation only; each
   answer is checked word for word and dropped if the wording changed. Before/after in
   `work/SLUG/prep.md`. Skipped for the BSB; `--no-prep` turns it off. Words italicised only for
   stress get no stress: Turbo v2.5 has no way to mark it.
3. **Speech prep** (`ab/speech.py`). Scripture references spelled for reading, `you+` → `you`,
   shouted capitals lowered (LORD → Lord), Roman numerals in headings, abbreviations, URLs read
   as the site name, `lexicon.yaml` respellings. **Read `work/SLUG/script.txt` before paying
   for audio**: it is exactly what the narrator will say.
4. **Audio** (`ab/tts.py`). One request per paragraph (long ones split at sentences), cached by
   text, so a re-run or an edit only pays for what changed.
5. **Check** (`ab/check.py`). Whisper listens back; skipped, garbled or padded segments go to
   `work/SLUG/check.json`. `--fix` regenerates them once (ElevenLabs).
6. **Build** (`ab/assemble.py`). Chapter MP3s (64 kbps mono, -16 LUFS), `SLUG.m4b` with chapter
   marks and cover, `audio.json` (the site's manifest) and `timeline.json` (for captions) in
   `out/SLUG/`.

`work/`, `out/` and `models/` are not in git. Nothing goes to R2 until a book has been
heard and passed.

## After a book is built

```
python audiobooks/youtube.py SLUG            # out/SLUG/youtube/: MP4, thumbnail, description, captions
python audiobooks/publish.py SLUG --local     # dev preview at /audio/SLUG/ (not live, not on R2)
python audiobooks/publish.py SLUG            # R2 upload, audio.json published, Audiobook button in book.yaml
python audiobooks/publish.py SLUG --youtube URL   # once the video is up: adds YouTube to the button
node audiobooks/upload-audio.mjs SLUG psa-038.mp3   # after a fix: replace just that file on R2 (and the .m4b)
```

The site side: `src/pages/audio/[slug]/index.astro` (player) and `feed.xml.ts` (podcast feed),
fed by `getAudiobooks()` (the Bible's files are named by book and chapter, `psa-023.mp3`, and its page picks a book, then a chapter) in `src/lib/data.js` from `data/src/books/SLUG/audio.json`. Square
podcast art comes from `ab/art.py`. Directory submissions are tracked in `directories.md`.

## Nightly

Windows task "BFG Audiobooks Nightly" (01:00 daily, from 2026-12-02) runs `nightly.py`. ElevenLabs
bills credits, not characters: each run measures credits per character (per model: v3 costs about twice Turbo) into
`credits_per_char.json` and sizes the next night's budget by it. `nightly.py --budget N` spends N
characters now instead of tonight's share. A lock (`work/_nightly.lock`) stops two runs
overlapping. Finished books go to `READY.md` to be heard; failures to `PROBLEMS.md`.

## Review by ear

Michael, Josh and Nathaniel review Bible chapters at review.freelygiv.ing (repo `C:/code/audio-review`).
`python audiobooks/review_sync.py` keeps it and `APPROVED.md` in step, and lists reported problems in
`work/review-fixes.md`. `bible_add.py --upload` runs it, and so does the morning check. After uploading a fix
any other way, run it by hand.

`bible_add.py --upload` then commits and pushes `audio.json` and `APPROVED.md`, and nothing else (Michael,
2026-12-30), because the review site takes the chapter text from the live site. It also pushes the confession site's
`audioHashes.json`, which decides chapter by chapter whether that site plays our recording. If it prints NOT PUSHED, another
session's work is in the way: settle that with Michael and run the same command again. Test: `test_bible_add.py`.

Automatic (Michael, 2026-12-27): the Windows task "BFG Video Builder" runs `video_queue.py --build` every 4 hours. A
Bible book whose chapters are all approved gets its video built and put on the review site. `video_queue.py --uploads`
lists approved videos not yet on YouTube and Let's Church; the scheduled task `video-upload-list` sends Michael that
list at 8 AM and 8 PM. Log: `work/video-queue.log`. Tests: `test_video_queue.py`. Books over 2 hours (Psalms) must be split by hand first.

By hand: once a book's audio is approved and its read-along video is built, `python audiobooks/review_video.py jas`
sends it to the review site, playing from R2. Only an approved video goes to YouTube; then
`--publish jas` keeps that version on R2, puts a download link on BFG and takes it off the review site (Michael, 2026-12-26). `--resolve psa-077` closes a report that needs no fix. Tests: `test_review_sync.py`.
