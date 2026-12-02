// Writes the quote look pages, dist/quotes/<id>/<dark|light|solid>/index.html, from each built
// /quotes/<id>/ page. They exist only so a shared link previews the card that was showing, and
// differ from the main page in five places: og:image, twitter:image, og:url, the starting look
// (data-start) and the image shown (qpImg, qpDownload). Astro used to render them as ~1,900
// extra pages, most of the build's time (2026-12-02); copying is a second.
//
// Every swap must happen exactly once, or the build stops: a page edit that moves one of these
// would otherwise publish wrong previews silently. In `astro dev` the look pages are still
// rendered by src/pages/quotes/[id]/[look].astro.
import fs from 'node:fs';
import path from 'node:path';

const DIST = path.resolve('dist', 'quotes');
const LOOKS = ['dark', 'light', 'solid'];

const attr = (html, name, file) => {
  const m = html.match(new RegExp(`<article class="qp"[^>]*\\s${name}="([^"]*)"`));
  if (!m) throw new Error(`quote-looks: no ${name} on the article in ${file}`);
  return m[1];
};
const swap = (html, from, to, file, what) => {
  const n = html.split(from).length - 1;
  if (n !== 1) throw new Error(`quote-looks: ${what} found ${n} times (want 1) in ${file}`);
  return html.replace(from, () => to);
};

let pages = 0;
for (const id of fs.readdirSync(DIST)) {
  const file = path.join(DIST, id, 'index.html');
  if (id === 'topics' || !fs.existsSync(file)) continue;
  const html = fs.readFileSync(file, 'utf8');
  if (!html.includes('<article class="qp"')) continue;
  const start = attr(html, 'data-start', file);
  const page = attr(html, 'data-page', file);
  const img = Object.fromEntries(LOOKS.map((l) => [l, attr(html, `data-${l}`, file)]));
  if (!img[start]) throw new Error(`quote-looks: unknown start look "${start}" in ${file}`);
  for (const look of LOOKS) {
    let out = html;
    out = swap(out, `<meta property="og:url" content="${page}">`, `<meta property="og:url" content="${page}${look}/">`, file, 'og:url');
    out = swap(out, `data-start="${start}"`, `data-start="${look}"`, file, 'data-start');
    if (look !== start) {
      for (const [what, before] of [
        ['og:image', '<meta property="og:image" content="'],
        ['twitter:image', '<meta name="twitter:image" content="'],
        ['qpImg', '<img id="qpImg" src="'],
        ['qpDownload', 'id="qpDownload" href="'],
      ]) out = swap(out, `${before}${img[start]}"`, `${before}${img[look]}"`, file, what);
    }
    fs.mkdirSync(path.join(DIST, id, look), { recursive: true });
    fs.writeFileSync(path.join(DIST, id, look, 'index.html'), out);
    pages++;
  }
}
console.log(`[quote-looks] ${pages} look pages → dist/quotes/<id>/<look>/`);
