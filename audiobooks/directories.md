# Podcast directories

One show per book (decided 2026-12-01). Each feed is submitted once to each directory; after
that the apps pick up changes by themselves. Feed address: `https://books.freely.giving/audio/<slug>/feed.xml`.

Before the first submission:
- [x] Owner email: books@freelygiv.ing (`AUDIO_FEED_EMAIL` in `src/lib/data.js`), forwarded to Michael by Cloudflare Email Routing (2026-12-01). Apple and Amazon email it to confirm ownership, and it is public in every feed.
- [x] YouTube (done 2026-12-02; Election: https://www.youtube.com/watch?v=ZIEabHrAD_0): Google account on books@freelygiv.ing, Freely Given Books channel (Brand Account), phone-verified for uploads over 15 minutes.
- [ ] Accounts: Apple Podcasts Connect (Apple ID), Spotify for Creators, Amazon Music for Podcasters, Podcast Index (free sign-in), Let's Church.

Where to submit:

https://podcastsconnect.apple.com — Apple: + → New Show → Add a show with an RSS feed
https://creators.spotify.com — Spotify: Add your podcast → Find an existing show → paste feed
https://podcasters.amazon.com — Amazon Music / Audible: Submit RSS
https://podcastindex.org/add — Podcast Index
https://lets.church — Let's Church: upload the YouTube kit's MP4
https://studio.youtube.com — YouTube: upload the kit in `out/<slug>/youtube/`

## Submitted

| Book | Apple | Spotify | Amazon | Podcast Index | Let's Church | YouTube |
| on-the-election-of-infants | [2026-12-02](https://podcasts.apple.com/us/podcast/on-the-election-of-infants/id6842039388) (channel Freely Given Books) | [2026-12-02](https://open.spotify.com/show/7AJu1QTZ7Esw6YGs6tRkzp) | [2026-12-02](https://music.amazon.com/podcasts/c0ddd350-f520-470a-82b6-774c3c79d23c/on-the-election-of-infants) | 2026-12-02 | | [2026-12-02](https://www.youtube.com/watch?v=ZIEabHrAD_0) |
| our-sin-his-mercy-childrens-devotions | [2026-12-02](https://podcasts.apple.com/us/podcast/our-sin-his-mercy-childrens-devotions/id6842080561) | [2026-12-02](https://open.spotify.com/show/2FnjOthlrUokt07i7NHHXb) | [2026-12-02](https://music.amazon.com/podcasts/28cfc372-0528-40b1-b08c-712c72b535a6/our-sin-his-mercy-childrens-devotions) | 2026-12-02 | | [2026-12-02](https://www.youtube.com/watch?v=JFWEbCWuDMk) |
| sinners-in-the-hands-of-an-angry-god-modern | | | | | | |
| berean-standard-bible | | | | | | |
| meditations-on-psalm-119 | | | | | | |
| all-of-grace-modern | | | | | | |
| catechism-of-suffering | | | | | | |

Apple channel "Freely Given Books": logo `channel/channel-logo-3000x750.png` (transparent), icon `channel/channel-icon-3000x3000.png`, background #1B2A33; sources `channel/*.html`.

## Feeds

Each published audiobook's podcast feed, to paste into Apple, Spotify, Amazon and Podcast Index.

on-the-election-of-infants
https://books.freely.giving/audio/on-the-election-of-infants/feed.xml

our-sin-his-mercy-childrens-devotions
https://books.freely.giving/audio/our-sin-his-mercy-childrens-devotions/feed.xml

sinners-in-the-hands-of-an-angry-god-modern
https://books.freely.giving/audio/sinners-in-the-hands-of-an-angry-god-modern/feed.xml

berean-standard-bible
https://books.freely.giving/audio/berean-standard-bible/feed.xml

meditations-on-psalm-119
https://books.freely.giving/audio/meditations-on-psalm-119/feed.xml

all-of-grace-modern
https://books.freely.giving/audio/all-of-grace-modern/feed.xml

catechism-of-suffering
https://books.freely.giving/audio/catechism-of-suffering/feed.xml
