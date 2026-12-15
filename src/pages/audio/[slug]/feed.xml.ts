// One podcast feed per audiobook (decided 2026-12-01): each chapter is an episode, all
// published at once, in order (itunes:type serial). Submitted once to Apple, Spotify,
// Amazon Music and Podcast Index; they pick up changes by themselves.
import type { APIRoute } from 'astro';
import { getAudiobooks, audioUrl, authorNames, bookAuthorSlug, bookCredits, plainText, AUDIO_FEED_EMAIL } from '../../../lib/data.js';

export function getStaticPaths() {
  return getAudiobooks({ includeDrafts: import.meta.env.DEV }).map(({ slug, book, audio }) => ({
    params: { slug },
    props: { slug, book, audio },
  }));
}

const esc = (s: unknown) =>
  String(s ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');

const PREPARED: Record<string, string> = { en: 'Audiobook prepared by', es: 'Audiolibro preparado por' };
const DISCLOSURE: Record<string, string> = {
  en: 'Narrated by an AI voice. Free from books.freely.giving.',
  es: 'Narrado por una voz de IA. Gratis en books.freely.giving.',
};

export const GET: APIRoute = ({ props, site }) => {
  const { slug, book, audio } = props as any;
  const siteUrl = (site?.toString() ?? 'https://books.freely.giving/').replace(/\/$/, '');
  const by = book.authors?.length ? authorNames(book.authors) : 'Freely Given Books';
  const page = `${siteUrl}/audio/${slug}/`;
  const bookPage = `${siteUrl}/books/${bookAuthorSlug(book)}/${slug}/`;
  const preparedBy = bookCredits(book, 'audioPreparer').map((c: any) => c.name).join(', ');
  const credit = preparedBy ? ` ${PREPARED[book.lang] ?? PREPARED.en} ${preparedBy}.` : '';
  const desc = `${plainText(book.description ?? '').trim()}\n\n${DISCLOSURE[book.lang] ?? DISCLOSURE.en}${credit}`;
  const art = audio.base + (audio.art ?? 'podcast.jpg');
  // Serial order: each chapter one minute after the last, from the publish date.
  const start = Date.parse(audio.publishedAt ?? '2026-01-01T12:00:00Z');

  const items = audio.chapters.map((c: any, i: number) => `
    <item>
      <title>${esc(c.title)}</title>
      <description>${esc(`${book.title}, chapter ${c.n} of ${audio.chapters.length}. ${DISCLOSURE[book.lang] ?? DISCLOSURE.en}`)}</description>
      <enclosure url="${esc(audioUrl(audio, c))}" length="${c.bytes}" type="audio/mpeg"/>
      <guid isPermaLink="false">${esc(`${slug}-${c.n}`)}</guid>
      <pubDate>${new Date(start + i * 60_000).toUTCString()}</pubDate>
      <itunes:episode>${c.n}</itunes:episode>
      <itunes:episodeType>full</itunes:episodeType>
      <itunes:duration>${Math.round(c.duration)}</itunes:duration>
      <itunes:explicit>false</itunes:explicit>
    </item>`).join('');

  const owner = AUDIO_FEED_EMAIL
    ? `<itunes:owner><itunes:name>Freely Given Books</itunes:name><itunes:email>${esc(AUDIO_FEED_EMAIL)}</itunes:email></itunes:owner>`
    : '';

  const xml = `<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd" xmlns:atom="http://www.w3.org/2005/Atom" xmlns:podcast="https://podcastindex.org/namespace/1.0">
  <channel>
    <title>${esc(book.title)}</title>
    <link>${esc(page)}</link>
    <atom:link href="${esc(page)}feed.xml" rel="self" type="application/rss+xml"/>
    <language>${esc(book.lang ?? 'en')}</language>
    <description>${esc(desc)}</description>
    <itunes:summary>${esc(desc)}</itunes:summary>
    <itunes:author>${esc(by)}</itunes:author>
    ${owner}
    <itunes:image href="${esc(art)}"/>
    <image><url>${esc(art)}</url><title>${esc(book.title)}</title><link>${esc(bookPage)}</link></image>
    <itunes:category text="Religion &amp; Spirituality"><itunes:category text="Christianity"/></itunes:category>
    <itunes:type>serial</itunes:type>
    <itunes:explicit>false</itunes:explicit>
    <copyright>${esc(book.license ?? 'Public domain')}</copyright>
    <podcast:locked>no</podcast:locked>${items}
  </channel>
</rss>
`;
  return new Response(xml, { headers: { 'Content-Type': 'application/rss+xml; charset=utf-8' } });
};
