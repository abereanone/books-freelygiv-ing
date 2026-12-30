# BFG Audiobooks — Plan

Written 2026-12-01. Waiting on the ElevenLabs Impact Program (free Pro, via Goodstack).

Goal: every book on books.freely.giving as an audiobook you can play on the site, subscribe to as a podcast, download, and watch on YouTube. Generation runs every night without anyone starting it.

## 1. Order

**Phase 1 (first): Michael's books, Joe's books, the BSB.**

| # | Book | Size (chars) | Audio |
|---|---|---|---|
| 1 | On the Election of Infants (voice test book) | 21k | ~20 min |
| 2 | Meditations on Psalm 119 | ~510k | ~8 h |
| 3 | Our Sin, His Mercy (Joe Conkle) | ~190k | ~3 h |
| 4 | Our Sin, His Mercy: Children's Devotions | ~60k | ~1 h |
| 5 | Berean Standard Bible (modified BSB from `confession/shared/data/bsb.json`) | 3.81M | ~61 h |
| 6 | Spanish: Sobre la elección de los infantes, Meditaciones sobre el Salmo 119, Nuestro pecado, Su misericordia (+ devocionales) | ~0.8M | ~13 h |

Phase 1 total: ~5.4M chars, about 2.2 months of the Pro allowance (~2.475M chars a month), or ~$215 pay-as-you-go.

The BSB is read from the modified text, the same text the site prints. Bob Souer's free BSB narration exists, but it reads the unmodified text.

**Phase 2: short classics and reader favourites (modern wording where a pair exists).** Sinners in the Hands, Catechism of Suffering, All of Grace, Keeping the Heart, A Token for Mourners, Mortification of Sin, Of Temptation, Grace Abounding, The Crook in the Lot, Surest Way of Thriving, Glorious Feast, Christian Economy, Divine Cordial, Godly Man's Picture, Precious Remedies, Pilgrim's Progress, 1689 Confession.

**Phase 3: long books.** Indwelling Sin, Secret Key of Heaven, Religious Affections, Death of Death, Doctrine of Law and Grace, Anatomy of Simon Magus, Domestical Duties (modern, 4 vols), Broadus on Sermons, Spurgeon Autobiography (4 vols), Calvin's Institutes (6 vols), Morning and Evening (also as a daily feed, see §5).

**Skipped:** classic wording where a modern wording exists (one recording per pair), the 7 books that already have human-read audiobooks, the hymnbook. Books by other living authors (Jude, Poured Forth, These Five Anchors, Praying the Bible Together, Mark of a True Disciple, Cristina of Aspen Aisle) are CC0, but go after an email to each author.

Whole English queue after skips: 52 books, ~13,200 pages, ~24M chars, ~380 hours, roughly 10 months of Pro.

## 2. Making the audio (`audiobooks/` in this repo)

1. **Text in.** The best source per book: Michael's Markdown sources, the BSB JSON, otherwise the book's EPUB (69 of 87 books have one), otherwise its Read Online HTML. Split into chapters.
2. **Speech prep.** A script, with a cached model pass where rules can't do it, turns print into speech: footnotes and page furniture dropped, Scripture references spelled for reading ("Rom. 8:28" → "Romans 8, verse 28"; "1 John" → "First John"), Roman numerals, "&c.", Latin/Greek phrases. A pronunciation dictionary (ElevenLabs PLS lexicon) covers names (Sibbes, Boanerges, Melchizedek).
3. **Generate.** ElevenLabs TTS API, chunks of ~2,500 chars on paragraph boundaries, with the neighbouring text passed for even prosody, `with-timestamps` for exact caption timing. Every chunk is cached by hash, so a re-run never pays twice.
4. **Check.** Local Whisper transcribes each chunk and compares it to the text; skipped or garbled chunks are regenerated (budget ~5%).
5. **Assemble.** Chunks → one MP3 per chapter, loudness-normalised (-16 LUFS), 64 kbps mono for the web. A full-book M4B with chapter marks for offline listening. 128 kbps masters kept with the book archive on Proton Drive, not in git.
6. **Your ear.** Before anything is published: listen to the first chapter and three random spots, the same way as CHECK BY EAR for sermons.

Voice: chosen by ear on book 1, same Election passage in each candidate.
- Classics and the BSB: a voice made with Voice Design (described in words, owned by the account). Not a Voice Library voice: their owners can withdraw them mid-project.
- Michael's books: option of a Professional Voice Clone from his sermon audio (Pro includes it; he verifies it himself).
- Joe Conkle's books (and the Spanish editions): option of a Professional Voice Clone of Joe, with Joe's consent, ~30+ min of clean audio of Joe, and Joe reading ElevenLabs' verification phrase. Otherwise a designed voice.

**Bible delivery notes (Michael, 2026-12-29).** Every Bible book not yet recorded gets v3 delivery notes ("[grieving]", "[pleading]") on its character lines before recording: only where the emotion is plain from the text, sparingly, one note per sentence in a long speech. Never on the narrator. Draft them as a table in `<code>-notes.md` (like `ruth-notes.md`), show Michael, and record only after his OK; they go in `cast: notes:` in `books/berean-standard-bible.yaml`. Recorded books get notes only where he reports a flat line.

## 3. R2 storage

Same bucket and domain as the book files: `https://files.books.freelygiv.ing/<slug>/audio/`.

```
<slug>/audio/01-<chapter>.mp3 … NN-<chapter>.mp3
<slug>/audio/<slug>.m4b
<slug>/audio/feed.xml        (or generated at build, see §4)
berean-standard-bible/audio/<book>/<book>-<chapter>.mp3   (1,189 chapters)
```

Size: ~29 MB per hour at 64 kbps; the full catalogue is ~11 GB, about $0.02 a month on R2, no egress fees. Nothing goes to R2 until a book (every volume of a set) is finished and passed by ear.

A generated `data/src/books/<slug>/audio.json` (chapter titles, files, durations, bytes) is the manifest the site reads.

## 4. Playback by book

- Book page: the existing `audiobook` button becomes an "Audiobook" dropdown with two sources: "Listen (MP3)" → `/audio/<slug>/` and "YouTube" → the video (or the set's playlist). Two sources render as a dropdown already; until a book's video is up, it has the MP3 source alone and shows as a plain button.
- `/audio/<slug>/`: one plain `<audio>` element and the chapter list, nothing else loaded. It remembers where you stopped (localStorage) and has speed buttons. Links to the M4B download and the podcast feed.
- BSB: `/audio/berean-standard-bible/` picks book then chapter.
- Podcast feed per book, built from `audio.json` at site build, all chapters at once (it's a book, not a show). Submitted to Podcast Index and Apple, so AntennaPod and the others find it.
- Plays are counted in the site-stats archive (R2 audio path).

## 5. YouTube

- One video per book (per volume for sets; a playlist per set).
- Look (decided 2026-12-01): no stock footage. Front cover on one side, book title on the other, and under it the current chapter title, changing at each chapter. Rendered with the macaudio `make_video.py` approach (about a minute per hour of audio).
- Stock footage only for Shorts/promos: a strong quote from the book over footage, built from the quote cards.
- Description: book blurb, BFG link, chapter timestamps (YouTube chapters).
- Captions: an SRT straight from the ElevenLabs timestamps, no Whisper pass needed.
- Every video (Michael, 2026-12-27): BOOKS.FREELY.GIVING and CONFESS.CATECHIZE.ING small at the bottom right,
  taking turns each minute. Bible videos: the picture runs flush to the right edge, with no strip beside it.
- YouTube's limit is 12 hours a video, so anything longer is split (Morning and Evening, some Institutes volumes).
- BSB: one video per Bible book (66; the longest, Psalms, is about 5 hours), chapter timestamps inside each, and three playlists: Whole Bible, Old Testament, New Testament, in canonical order. Not one 61-hour file (over the limit), not one video per chapter (1,189 manual uploads).
- BSB long books (decided 2026-12-11): a Bible book over about 2 hours is split at its known divisions, whole
  chapters only, about 1 to 1.5 h a part; one playlist per split book. Each part keeps the book's section colour
  but gets its own picture (Abraham, Joseph...). Title: "Genesis 12–25: Abraham - Berean Standard Audio Bible".
  Only Bible books split this way; other books stay one video per book or volume.
  Each part is built as soon as its own chapters are all approved; the rest of the book doesn't hold it up
  (Michael, 2026-12-29). The parts are in `bible_parts.py`; a part's code is `psa-1-41`, and its upload title
  "Psalms 1–41 - BSB Audiobook & Readalong".
- Review (Michael, 2026-12-30): every recorded chapter goes on the review site at once, even from an unfinished
  book, and its audio.json is pushed at the same time (the review site takes its text from the live site). Only the video
  waits: until every chapter of the book, or of its part, is recorded and approved.
- Playlist order (Michael, 2026-12-29): every morning `playlist_audit.py`, run by the `video-upload-list` task,
  checks the three BSB playlists on YouTube and Let's Church against Bible order and says what to move or add.
  - Genesis 1–11 Beginnings · 12–25 Abraham · 26–36 Isaac and Jacob · 37–50 Joseph
  - Exodus 1–15 Out of Egypt · 16–24 To Sinai and the Law · 25–40 The Tabernacle
  - Leviticus 1–16 Offerings and priests · 17–27 Be holy
  - Numbers 1–10 At Sinai · 11–25 In the wilderness · 26–36 On the plains of Moab
  - Deuteronomy 1–11 Moses remembers · 12–26 The laws · 27–34 Covenant and Moses' death
  - 1 Samuel 1–15 Samuel and Saul · 16–31 David and Saul
  - 2 Samuel 1–10 David's kingdom · 11–24 David's sin and its cost
  - 1 Kings 1–11 Solomon · 12–22 The divided kingdom, Elijah
  - 2 Kings 1–17 To the fall of Israel · 18–25 Judah to exile
  - 1 Chronicles 1–9 Genealogies · 10–29 David
  - 2 Chronicles 1–9 Solomon · 10–20 · 21–36 The kings of Judah
  - Psalms: its five books, 1–41 · 42–72 · 73–89 · 90–106 · 107–150. Pictures (Michael 2026-12-11): a nature
    photo per psalm (150), matched to the psalm (23 pastures, 19 night sky, 104 creatures), changing with each
    psalm as Jonah's do. Public-domain US government photos only (NPS, USFWS, NASA, via Wikimedia Commons).
    Look (Michael 2026-12-11): full colour, the photo cropped to fill everything right of the text panel, full
    height, with where it was taken in small italic type at the bottom right ("Cades Cove, Great Smoky
    Mountains National Park"). Psalm 23: Cades Cove meadow, June 2018, Warren Bielenberg, NPS (Commons).
  - Isaiah 1–12 · 13–27 · 28–39 · 40–55 · 56–66
  - Jeremiah 1–12 · 13–25 · 26–45 Jeremiah's story · 46–52 The nations, Jerusalem falls
  - Ezekiel 1–24 Judgment on Jerusalem · 25–32 The nations · 33–39 Restoration · 40–48 The new temple
  - Matthew 1–7 Birth and the Sermon on the Mount · 8–18 In Galilee · 19–28 Jerusalem, the cross, the empty tomb
  - Luke 1–9 Galilee · 10–19 The road to Jerusalem · 20–24 Jerusalem
  - John 1–12 The signs · 13–21 The upper room to the resurrection
  - Acts 1–12 Jerusalem to Antioch · 13–20 Paul's journeys · 21–28 Paul's arrest, to Rome
  - Whole: Joshua, Judges, Job, Proverbs, Daniel, Mark, Romans, Revelation, the minor prophets and the letters.
- Morning and Evening: optionally one short daily video/episode per reading.
- Uploads stay manual (an unaudited YouTube API project locks uploads to private). Each finished book leaves an upload kit: MP4 named as the title, thumbnail, description.txt, captions.srt.

## 6. Running it continuously

A nightly Windows scheduled task (like the Substack import), `audiobooks/nightly`:

1. Ask ElevenLabs how many characters are left and when the allowance resets; spend at most (left − 5% reserve) ÷ days until reset, so the month's allowance is used evenly and never overrun.
2. Take the next chunks from `queue.yaml` in order; generate, check, cache.
3. When a book's last chunk is done: assemble the chapter MP3s, M4B, manifest and YouTube kit, and add the book to `READY.md` for listening.
4. Log to `nightly.log`; write `PROBLEMS.md` only when something fails.

After you pass a book by ear: upload to R2, add the `audiobook` entry to book.yaml, commit, and ask before pushing (later this can go automatic like the TAU import, if you want).

The run is resumable: chunk cache plus queue position, so a missed night or a reboot loses nothing. It runs on one PC; the other PC gets the finished files, not a re-run.

## 7. Cost

| | Phase 1 (5.4M chars) | Whole catalogue (~30M) |
|---|---|---|
| Pro via Impact Program | free, ~2.2 months | free year covers ~30M |
| Pay-as-you-go ($0.04/1k) | ~$215 | ~$1,200 |
| R2 storage | pennies | ~$0.02/month |

## 8. Other apps (Spotify, Amazon, Apple, ...)

**Free route (decided 2026-12-01):** one podcast show per book (the feeds from §4), submitted once each to:

| Directory | Reaches |
|---|---|
| Apple Podcasts Connect | Apple Podcasts, and most apps that copy Apple's directory |
| Spotify for Creators (add an RSS feed) | Spotify |
| Amazon Music for Podcasters | Amazon Music and Audible (Audible picks which shows it carries) |
| Podcast Index | AntennaPod, Pocket Casts, Fountain and the other open apps |

After the one submission, each app picks up new chapters by itself. About 50 books × 5 directories is a lot of one-time forms, so they go in batches as books finish, with a checklist (`directories.md`) of what's submitted where.

**Store route (not now):** Spotify's audiobook store takes ElevenLabs-narrated books through Findaway Voices, but every book needs a list price; Google Play's AI-audiobook beta also works on priced books; Audible's own store (ACX) doesn't take outside AI narration. Selling is against Freely Giving, and the free feeds reach the same apps.

## 9. To put in place before recording starts

- **ElevenLabs:** account created 2026-12-01; Impact Program approval; usage-based billing off; API key in `.env`.
- **Voices:** designed voice(s); Michael's clone (optional); Joe's clone (Joe's yes, recordings, verification).
- **Square artwork:** podcast directories need square art (1400–3000 px); the covers are portrait. One generated square card per book (cover on a background, like the OG cards).
- **Feed details:** owner email (Apple and Amazon verify ownership by emailing the address in the feed, and it is public): a new address just for the books, forwarded to Michael (decided 2026-12-01). Category Religion & Spirituality › Christianity. Every description says "Narrated by an AI voice (ElevenLabs)".
- **Permissions:** CC0/public domain covers the books; ask Joe (his books, his voice); tell Courtney before recording his modern editions (courtesy, he prepared them).
- **Site:** `/audio/<slug>/` player, the Audiobook dropdown, feeds at build, audio plays in site-stats (add the audio path).
- **YouTube:** a new Freely Given Books channel (decided 2026-12-01). Videos by hand, one per book (§5), not automatic per-chapter posting from the feeds.
- **The nightly PC:** which computer runs it (awake at night), where masters are backed up (Proton Drive `My files/Books/...`).
- **Corrections:** a fix in a book's text re-records only the changed paragraphs (cache); the feed and M4B rebuild; a fixed YouTube video needs a manual re-upload.

## 10. While we wait (no ElevenLabs needed)

- Done 2026-12-01: text in, speech prep, Whisper check, assembly, nightly runner; Election end to end on Kokoro.
- Done 2026-12-01: `/audio/<slug>/` player, per-book feeds, square art, `publish.py` (R2 + manifest + button), `youtube.py` kit, `directories.md`, M4B downloads in site-stats. Tested on Election (dev preview and a production build; not published).
- Done 2026-12-01: ElevenLabs account created; feed email books@freelygiv.ing (in `src/lib/data.js`, Cloudflare Email Routing forwards it).
- Still needs Michael: the API key in `.env`, the new YouTube channel, the directory accounts.
- When access comes: design voices, pick by ear on book 1, start the nightly task.
