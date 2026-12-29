# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

`books.freely.giving` — a static Astro 6 site publishing free Christian books (Puritan
reprints and modern works). Deployed to Cloudflare Pages; large book files (PDF/EPUB/ZIP/MOBI)
live in Cloudflare R2, not in git.

**This is a Cloudflare Pages project, not a Worker** (confirmed 2026-10-19). Pages project
`books-freelygiv-ing` in the `abereanone@pm.me` account, built from GitHub
`abereanone/books-freelygiv-ing`, serving `books.freely.giving` and
`books-freelygiv-ing.pages.dev`. There is no `wrangler` config and no `functions/` directory.
If server code is ever added, remember Pages Functions support only a subset of bindings —
notably **no `send_email` binding** — so anything needing one (e.g. a contact form) has to
live in a separate Worker or the site has to move to Workers.

## Commands

```bash
npm run dev        # sync-assets, then astro dev (port 4321)
npm run build      # sync-assets, og, astro build → dist/, canonical tags on Read Online pages, then go-links
npm run sync       # copy data/src assets into public/ (covers, photos, html)
npm run og         # regenerate Open Graph cards into public/static/og/
npm run preview    # serve dist/
node add-book.js   # interactive CLI that scaffolds data/src/books/<slug>/book.yaml

npm run upload                              # push new book files to R2 (skips existing keys)
npm run upload -- <slug>                    # one book only
npm run upload -- <slug> --force            # overwrite an existing R2 object (required for replacements)

npm run sync:fgb -- --dry-run               # Courtney Hicks's books from his newest GitHub release
npm run sync:fgb                            # (the courtney-books skill walks through it)
```

Outside links are counted: the last build step, `scripts/go-links.mjs` (copy of `C:/code/go-links/go-links.mjs`),
points every link to another site at `https://go.freelygiv.ing/<name>` and writes `dist/go/links.json`
(name → URL). The go-links Worker (repo `C:/code/go-links`) answers those with a 302, using that list.
They go through `freelygiv.ing` because Cloudflare does not log `freely.giving` (its DNS is elsewhere).
`C:/code/site-stats` archives the counts and the stats report lists them. Links on the hosted Read Online
books (`static/`) and to the file host are left alone. Add `data-no-go` to a link to leave it alone.
`astro dev` shows the original links.


There are no tests, linter, or typecheck script. `.prettierignore` exists but Prettier is not
a dependency — formatting is by hand/editor.

`npm run upload` needs a `.env` at the project root with `R2_ACCOUNT_ID`, `R2_ACCESS_KEY_ID`,
`R2_SECRET_KEY`, `R2_BUCKET` (never committed).

## Content pipeline

Books and people are plain YAML on disk, not an Astro content collection. Three stages:

1. **`data/src/`** is the source of truth.
   - `data/src/<person-slug>/person.yaml` + a photo file. `photo`/`photos` are bare
     filenames, resolved to `/static/images/people/<slug>/`.
   - `data/src/books/<book-slug>/book.yaml` + `content/` (cover image, optional HTML, and
     the PDF/EPUB/ZIP staging copies).
   - Each YAML file holds a **one-element array**, not a bare mapping — `src/lib/data.js`
     calls `readYamlArray` and ignores anything that isn't an array.
2. **`scripts/sync-assets.js`** copies covers, HTML, and person photos from `data/src/` into
   `public/static/{books,images/people}/`. It runs automatically as part of `dev` and `build`. It
   deliberately does *not* copy epub/pdf/zip — those are R2's job. Those `public/static/`
   destinations are gitignored.
3. **`src/lib/data.js`** reads `data/src/` at build time via `process.cwd()` (not
   `import.meta.url` — Vite rewrites that during `astro build` and breaks path resolution).
   `getBooks()`, `getPeople()`, `getPeopleWithRole()`, `getPeopleBySlug()` and
   `getBookAuthorPairs()` are the data entry points; pages import from here rather than
   touching the filesystem.

## People and roles

A person is one person with one page, `/people/<slug>/`, however they're credited. Roles
are **not** stored on the person: they come from the `credits` list in each `book.yaml`,
and `getPeople()` derives each person's `roles` from the visible books.

```yaml
credits:
  - person: andrew-case        # a person.yaml slug → linked
    role: author
  - person: michael-coughlin
    role: contributor
    note: "The Pricelessness of the Word"
  - name: Jonathan Melin       # name-only: shown as plain text, no page
    role: contributor
  - person: courtney-hicks
    prepared: true             # the edition credit
```

Two kinds of credit, and a credit carries **at most one of each** — the owner explicitly
didn't want a list of trades per person:
- **Book credit**, `role:` — `author`, `contributor` (wrote part of the book), `foreword`, or
  `translator` (on a translated edition's page: "translated by"; not counted as a writer, so not
  in /library's By Author tab).
  True of any printing of the book. Co-authors are several `author` credits; the first is
  primary and supplies the book URL's `[authorSlug]`.
- **Edition credit**, `prepared: true` — made this free edition. Digitizing, editing,
  typesetting and formatting are all "preparer"; there is deliberately no `editor` role.

`note` is for contributors (which chapters); leave it off authors. The book page shows a
"by" line, "with contributions by" / "foreword by" lines, a Contributors list with notes,
and "About this edition: Prepared by …". `ROLES` in `src/lib/data.js` holds the labels,
headings and byline phrases; an unknown `person` slug or `role` warns during the build.

A contributor's `note` shows as a hover tooltip on their name in the "with contributions by"
line (`src/components/CreditNames.astro`), not as a section — the owner didn't want the
format buttons pushed down.

`/people/` is the only people listing (`src/components/PeopleDirectory.astro`), with filter
buttons kept in step with `?filter=authors|contributors|forewords|preparers`. The Authors menu
item links to `/people/?filter=authors`; there are no /authors or /contributors pages.
`public/_redirects` 301s both (and the old `/authors/<slug>/`, `/contributors/<slug>/` person
URLs), and `redirects` in `astro.config.mjs` covers `/authors` for `astro dev`.

`getBookDirs()` supports two layouts: the current `data/src/books/<slug>/` and a legacy
`data/src/<person-slug>/<book-slug>/` (any directory containing a `book.yaml`).
`scripts/upload-to-r2.js` additionally scans a third, older `freely-given-books-data/data/src/`
tree if present locally.

## Open Graph cards

`scripts/build-og.js` composites a 1200×630 card per book and per person into
`public/static/og/`, plus three montages for /library, /recently-added and /people. It runs as part of `dev` and `build`, after `sync-assets` (it reads covers
and photos out of `public/`, so the order matters).

Social sites crop `og:image` to ~1.91:1, which decapitates a portrait book cover — hence
the card, which sets the cover beside the title rather than letting it be cropped. It also
rescues the eleven covers that are only 384px wide.

**The generated cards and `manifest.json` are committed.** Cloudflare's Linux builders have
no Georgia, so regenerating there would silently restyle every card; with the cards present
and their signatures matching, the build step is a no-op on CI. A card rebuilds when its
signature changes — the text on it, its source image's mtime, or the script's own mtime — so
after retitling a book or adding one, commit the regenerated cards. `npm run og -- --force`
rebuilds everything, which is what you want after editing the layout.

## Book YAML shape

Key fields: `title`, `sortTitle` (drives A–Z grouping on /library), `credits` (see "People and roles"), `year`, `pages`,
`addedDate` (drives /recently-added), `tags`, `license`, `path` (`/static/books/<slug>`),
`cover` (filename relative to `path`), and `mediaTypes`.

`hidden: true` removes a book from the entire site — its own page, every listing, the
sitemap, and the OG montages — while leaving the YAML intact. The filter lives only in
`getBooks()` (`src/lib/data.js`), so nothing can leak a hidden book. Remove the line to
bring it back.

`audio:` (every book.yaml, 2026-12-02) is the book's audiobook status: `not-ready` (default; text
may still change), `ready` (text final), `recorded` (built, waiting for the owner's listen in
`audiobooks/READY.md`; set by nightly.py), `published` (ours, live; set by publish.py), `external`
(links someone else's audiobook). The nightly run records a book only when it is `ready`, not hidden,
AND in `audiobooks/queue.yaml` with its own voice: the queue entry is the owner's yes and voice
choice. Courtney's `"audioReady"` in site.json moves his books between not-ready and ready only
(`npm run sync:fgb`). `python audiobooks/status.py` lists every book by status.

`mediaTypes` entries are `{ type, label, sources: [{ name, url }] }`. The `type` values in
actual use are `htmlBook`, `pdfBook`, `eBook` (epub), `mobi`, `printBook`, `printReady`,
`audiobook`, `video`, `wordDoc`, `htmlBookEs` (a Spanish read-online link on an English book; a full
translation gets its own page instead, see "Other languages").

`type` is what selects the button colour and icon, so a new type must be added in three places
or it silently falls back to a plain blue button with no icon:
`src/pages/books/[authorSlug]/[bookSlug].astro` (`btnClass`), `src/components/FormatIcon.astro`
(the icon), and `src/pages/library.astro` (`typeConfig`, which also orders the filter buttons).
Also add a row to the Formats legend on `src/pages/about.astro`, which is hand-written and
drifts otherwise. Colours Bootstrap lacks (`btn-word`, `btn-audiobook`) live in
`public/css/custom.css` with dark-theme overrides.

**Video button (Michael, 2026-12-29).** A book's YouTube, Let's Church and "Download video" links stay on
its `audiobook` entry in book.yaml, where the audiobook scripts write them; `withVideo()` in
`src/lib/data.js` splits them off into a separate Video button. "Watch here" plays our own MP4 (the
Download link) on the book page, loaded only when picked. The Bible has a `video` entry of its own with
its playlists, and "Watch here" lists the books under `videos:`.

**One entry per button group, and sources decide the shape.** A `mediaTypes` entry with a
single source renders as a plain button labelled with `label`; an entry with two or more
renders as a dropdown, with each `source.name` an item inside it. That is why the Spanish
edition of *The Divine Name* is its own `htmlBook` entry rather than a second source — as a
source it would have read "Read Online (Leer en línea)". The dropdown opens on hover on
pointer devices and on click everywhere, so touch and keyboard still work.

**Book files are hosted here, never linked from OneDrive** (owner's rule, 2026-11-13). A PDF,
EPUB, Word or zip that a publisher shares on OneDrive (or Google Drive, Dropbox) is downloaded and
mirrored to R2: those links die when the file moves and can demand a sign-in. Publisher web pages
and store links (Amazon, Lulu, Books2Read, a publisher's read-online page) are fine as links.
New-style OneDrive links refuse curl (403/503); open them in the browser pane and use the viewer's
download button (the owner clicks Save), or ask the owner to save them into `_downloads/`.

R2-hosted downloads are absolute URLs at `https://files.books.freelygiv.ing/<slug>/<file>`.
The upload script uses the filename verbatim as the R2 key, so the file in `content/` and the
URL in `book.yaml` must match exactly, capitalisation included. See `docs/BOOK-FILES.md` for
the full add/replace workflow and troubleshooting.

## Other languages (decided 2026-11-13)

**A translated edition is its own book page**, with its own slug, cover, Spanish title and
description, and its own files, e.g. `meditaciones-sobre-el-salmo-119` beside
`meditations-on-psalm-119`. Three fields make it one:

```yaml
- title: Meditaciones sobre el Salmo 119
  lang: es                                   # the whole book's language; default en
  translationOf: meditations-on-psalm-119    # slug of the original
  tags: [modern]                             # no language tag: `lang` drives the badge and filter
```

- `lang` must be a key of `LANGUAGES` in `src/lib/data.js` (add a language there first, with its
  `siteName`: the book page passes `lang` to `Base.astro`, which shows that name in the header,
  tab title, footer and og:site_name, e.g. "Libros Dados de Gracia" for `es`). The
  book page puts it on the title and description only; the page chrome stays English.
- `translationOf` puts the translation in the original's book set (see "Book sets" below), so
  both pages get a Language switcher (English | Español). Only the translation carries the
  field; the original needs no edit. A slug that is not a visible book warns during the build.
- /library has a language filter (2026-11-13): one button per language that has a book
  ("English", "En español"; the `filter` label in `LANGUAGES`), left of the format buttons and
  combinable with them and with tags. It is kept in the URL, so `/library/?lang=es` opens on
  the Spanish books: the link to give a Spanish speaker. Cards of a non-English book carry a
  `.lang-badge` with the language's `native` name ("Español"). Both come from `lang`, so a new
  language needs only its `LANGUAGES` entry (name, native, filter, siteName). Do not tag books
  with their language; `español` was a tag until the filter replaced it.
- Button `label`s and source `name`s are in the book's language (Leer en línea / Descargar /
  Para imprimir); the `type`s are the ordinary ones, so no new type is registered.
- `printBook` (Lulu) is added only once the translation has its own Lulu product.

The files may live elsewhere: `el-nombre-divino` (Spanish *Divine Name*) links to the publisher's
own read-online page and OneDrive files, as the English page does. A page is about the edition,
not where its files are hosted.

`htmlBookEs` (a Spanish read-online button on an English page) is no longer used by any book:
the-divine-name's was replaced by the `el-nombre-divino` page on 2026-11-13. It is still
registered in the three places; don't use it for new books.

Built HTML books (fonts and images beside `book.html`) become the single file the site serves
with `python scripts/inline-html.py path/to/book.html content/<slug>.html`.

## Book sets (2026-11-18)

One concept covers every way books belong together: the volumes of a multi-volume work, its
modern and classic versions, and its translations. Books sharing a `set` key are one set; each
sits on three axes, and the book page shows a row of buttons for each axis that varies within
the set (Volume / Version / Language), current one highlighted.

```yaml
  set: domestical-duties   # shared key
  volume: 1                # ordering number for a multi-volume work
  volumeLabel: Vol. I      # optional button text; default "Vol. 1"
  version: modern          # modern | classic (VERSIONS in src/lib/data.js)
  lang: es                 # LANGUAGES, default en
```

`translationOf: <slug>` and `versionOf: <slug>` are shorthand for "same set as that book", so
the original needs no edit; with `versionOf`, an original with no `version` is taken as the
opposite one. A button goes to the book with that value that keeps the most of the current
book's other axes, so Vol. III's Version button stays on Vol. III. The logic is `withSets()` in
`src/lib/data.js`; the switcher is `.book-set` on the book page. Sets now: `domestical-duties`
(Gouge, 4 volumes), `institutes-of-the-christian-religion` (Calvin, 6 volumes; the old Parts 1–2 were retired 2026-11-26), plus every `translationOf` pair. Every
volume still has its own card on /library. Courtney's 2026.11.22.2 release brought the first
modern/classic pairs (19, hidden until the owner releases them, 2026-11-24).

The homepage shelf and /recently-added (and its share card) show only the modern version of a
book that has both (owner, 2026-12-29): `hasModern`, set on the classic in `withSets()`. The
library's Recently Added tab still lists every book.

Courtney's releases: `npm run sync:fgb` fills in `set`, `volume`/`volumeLabel` (from an edition's
`volume`) and `version` (from a book's `"wording"` or `"edition"`: `"modern"|"classic"`, with the
set from `"set"` or else the last part of its `"book"` key), only where book.yaml has none. A new
wording of a book already on the site takes that book's year, description and tags.
Tags (2026-11-24): `classic` (an old book in its own words), `modern` (a modern book),
`modernized` (a classic in modern wording, `version: modern`; the sync sets it). On /people a
`modernized` book counts as Classic, since its author is a classic author. The "Volumes, and modern and classic wordings"
section of `public/CourtneyHicks.md` (`SETS_HELP` in the script) tells his tools how to mark them.

External links open in a new tab site-wide: a click handler at the end of `Base.astro` adds
`target="_blank"` to any `http(s)` link to another host that has no `target` yet.

## Bible verse tooltips (2026-11-18)

Scripture references in book and person descriptions get a verse tooltip (hover, focus, tap).
It is the same script as thingsabove.us, michaelcoughlin.net and macaudio, not fetch.bible
(removed 2026-11-18): `public/bible/bible-tooltips.js` + `.css` + `-meta.json` (book names) +
`-verses.json` (the whole BSB, 4 MB, fetched on the first hover only). The script scans
`article` (the book page) and `.entry-content` (person descriptions); headings and links are
skipped.

The verses come from the modified BSB master, `C:/code/confession/shared/data/bsb.json`. Never
edit `bible-tooltips-verses.json` here: change the master and run
`node scripts/sync-bible-to-sites.mjs` in `C:/code/confession` (`--check` reports drift); this
site is in its list. BFG's copy of the script has two additions the other sites lack: a bare
chapter ("Psalm 119") is left as plain text, and ranges across chapters ("Ephesians 5:21–6:4")
work.

## Site conventions

- **Domains.** The repo folder is `books-freelygiv-ing`, but the canonical site is
  **`books.freely.giving`** (`astro.config.mjs` default; `books.freelygiv.ing` 301s to it).
  `SITE_URL` overrides `site` so preview deploys build a preview-scoped sitemap — leave it
  unset in production.
  **The `freelygiv.ing` registration must be kept alive** even though the site moved off it:
  `files.books.freelygiv.ing` is a subdomain of it and serves the R2 downloads for 23 of 24
  books, plus `add-book.js`'s hardcoded `R2_BASE`. It can't move to `files.books.freely.giving`
  because R2 custom domains need the zone on Cloudflare DNS and `freely.giving` is on NS1.
  Decided 2026-08-31: keep the old domain rather than migrate.
- **Canonical URLs.** `src/layouts/Base.astro` builds `<link rel="canonical">` and `og:url`
  with a **trailing slash**, because `@astrojs/sitemap` emits `/about/` and the two must agree.
  Internal links to dynamic routes should keep the trailing slash for the same reason.
  The hosted Read Online books (`/static/books/**.html`) are files from other pipelines with no
  canonical tag. Cloudflare 308s `/x.html` to `/x`, so the sitemap lists them without `.html`
  (`astro.config.mjs`), and `scripts/canonical-read-online.js` (last step of `npm run build`)
  adds `<link rel="canonical">` with that address in `dist/` only. Added 2026-11-15 after
  Search Console flagged "Page with redirect" and "Duplicate without user-selected canonical".
- **Base layout props** cover the whole SEO surface: `title`, `ogTitle`, `ogDescription`,
  `ogImage`, `ogImageAlt`, `ogType`. New pages should pass at least a title and description.
- **Styling** is Bootstrap 5 vendored into `public/css` + `public/js` (no build step, no npm
  Bootstrap dep). Dark mode via `data-bs-theme` on `<html>`, persisted in `localStorage` by
  `public/js/themeToggle.js` with an inline no-flash script in `Base.astro`.
- **Descriptions** in YAML are rendered by `linkify` + `newlineToBr` in `src/lib/data.js`.
  That helper treats `|` literal blocks (paragraphs split on blank lines) and `>` folded
  scalars (split on single newlines) differently — check which one a YAML file uses before
  editing prose.

## Working in this repo

- **Commit straight to `main`.** Don't create a branch for routine work — adding a book,
  a person, a fix. The owner found the branch-then-merge dance more friction than it was
  worth. Pushing follows the shared rule in `C:\code\AGENTS.md` ("Pushing", 2026-12-29): a change
  the owner asked for is pushed without asking; new books still wait for the owner's OK.
- Tell the user when a change requires restarting the Astro dev server — new covers and
  photos only appear after `sync-assets` reruns, which happens at dev/build startup.
- `_downloads/` is an intentionally untracked working folder; don't let `git add -A` sweep it in.
- `book-tools/` holds the kits for making new books (markdown-book, scanned-book, author photos; see
  its README). Book projects themselves live in their own folders under `C:\code` while being made and
  are archived to Proton Drive (`My files/Books`) when done, without `node_modules`. puppeteer-core is a
  devDependency here so the quote-card scripts and other repos' card tools have one stable copy.
