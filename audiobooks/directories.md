# Podcast directories

One show per book (decided 2026-12-01). Each feed is submitted once to each directory; after
that the apps pick up changes by themselves. Feed address: `https://books.freely.giving/audio/<slug>/feed.xml`.

Before the first submission:
- [x] Owner email: books@freelygiv.ing (`AUDIO_FEED_EMAIL` in `src/lib/data.js`), forwarded to Michael by Cloudflare Email Routing (2026-12-01). Apple and Amazon email it to confirm ownership, and it is public in every feed.
- [x] YouTube (done 2026-12-02; Election: https://www.youtube.com/watch?v=ZIEabHrAD_0): Google account on books@freelygiv.ing, Freely Given Books channel (Brand Account), phone-verified for uploads over 15 minutes.
- [ ] Accounts: Apple Podcasts Connect (Apple ID), Spotify for Creators, Amazon Music for Podcasters, Podcast Index (free sign-in).

Where to submit:
| Directory | Address | Notes |
|---|---|---|
| Apple | podcastsconnect.apple.com → + → New Show → Add a show with an RSS feed | review takes 1–5 days |
| Spotify | creators.spotify.com → Add your podcast → Find an existing show → paste feed | verifies by emailing a code to the feed's owner email |
| Amazon Music / Audible | podcasters.amazon.com → Submit RSS | verifies by email; Audible chooses whether to carry it |
| Podcast Index | podcastindex.org/add | no review; AntennaPod, Pocket Casts, Fountain read it |

## Submitted

| Book | Apple | Spotify | Amazon | Podcast Index |
|---|---|---|---|---|
| on-the-election-of-infants | [2026-12-02](https://podcasts.apple.com/us/podcast/on-the-election-of-infants/id6842039388) (channel Freely Given Books) | [2026-12-02](https://open.spotify.com/show/7AJu1QTZ7Esw6YGs6tRkzp) | [2026-12-02](https://music.amazon.com/podcasts/c0ddd350-f520-470a-82b6-774c3c79d23c/on-the-election-of-infants) | 2026-12-02 |
| our-sin-his-mercy-childrens-devotions | [2026-12-02](https://podcasts.apple.com/us/podcast/our-sin-his-mercy-childrens-devotions/id6842080561) | [2026-12-02](https://open.spotify.com/show/2FnjOthlrUokt07i7NHHXb) | [2026-12-02](https://music.amazon.com/podcasts/28cfc372-0528-40b1-b08c-712c72b535a6/our-sin-his-mercy-childrens-devotions) | 2026-12-02 |

Apple channel "Freely Given Books": logo `channel/channel-logo-3000x750.png` (transparent), icon `channel/channel-icon-3000x3000.png`, background #1B2A33; sources `channel/*.html`.
