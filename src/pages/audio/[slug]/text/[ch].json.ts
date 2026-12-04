// /audio/<bible slug>/text/<code>-<nnn>.json: one Bible chapter's verses ([[verse, text], ...]),
// fetched by the player when that chapter is loaded, so the page shows what is being read.
// Same modified BSB the audio was read from (public/bible/bible-tooltips-verses.json, synced from confession).
import fs from 'node:fs';
import path from 'node:path';
import { getAudiobooks } from '../../../../lib/data.js';

const BIBLE_FILE = /^([a-z0-9]+)-(\d{3})\.mp3$/;
// "gen 1" -> [[1, text], ...], built once per build
let byChapter: Map<string, [number, string][]> | null = null;
function chapters() {
  if (byChapter) return byChapter;
  byChapter = new Map();
  const verses = JSON.parse(fs.readFileSync(path.join(process.cwd(), 'public', 'bible', 'bible-tooltips-verses.json'), 'utf-8')).verses;
  for (const [k, t] of Object.entries(verses) as [string, string][]) {
    const [ch, v] = k.split(':');
    if (!byChapter.has(ch)) byChapter.set(ch, []);
    byChapter.get(ch)!.push([+v, t]);
  }
  byChapter.forEach((vs) => vs.sort((a, b) => a[0] - b[0]));
  return byChapter;
}

export function getStaticPaths() {
  return getAudiobooks({ includeDrafts: import.meta.env.DEV }).flatMap(({ slug, audio }: any) =>
    audio.chapters.every((c: any) => BIBLE_FILE.test(c.file))
      ? audio.chapters.map((c: any) => ({ params: { slug, ch: c.file.replace(/\.mp3$/, '') } }))
      : []);
}

export function GET({ params }: { params: { ch: string } }) {
  const [, code, n] = params.ch.match(/^([a-z0-9]+)-(\d{3})$/)!;
  const out = chapters().get(`${code} ${+n}`) ?? [];
  return new Response(JSON.stringify(out), { headers: { 'Content-Type': 'application/json' } });
}
