// Upload one book's finished audiobook (audiobooks/out/<slug>/) to R2 at <slug>/audio/<file>.
//   node audiobooks/upload-audio.mjs <slug> [--force]
//   node audiobooks/upload-audio.mjs <slug> psa-038.mp3 [...]   # replace just these files (after a fix)
// Uses the same .env as scripts/upload-to-r2.js. Skips files already there unless --force.
import { S3Client, PutObjectCommand, HeadObjectCommand } from "@aws-sdk/client-s3";
import { readFileSync, readdirSync, statSync } from "fs";
import { join, extname, dirname } from "path";
import { fileURLToPath } from "url";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..");
try {
  for (const line of readFileSync(join(ROOT, ".env"), "utf8").split("\n")) {
    const [k, ...v] = line.split("=");
    if (k && v.length) process.env[k.trim()] = v.join("=").trim();
  }
} catch {}
const { R2_ACCOUNT_ID, R2_ACCESS_KEY_ID, R2_SECRET_KEY, R2_BUCKET } = process.env;
if (!R2_ACCOUNT_ID || !R2_ACCESS_KEY_ID || !R2_SECRET_KEY || !R2_BUCKET) {
  console.error("Missing R2_* settings in .env (see scripts/upload-to-r2.js)");
  process.exit(1);
}
const [slug, ...flags] = process.argv.slice(2);
if (!slug) { console.error("usage: node audiobooks/upload-audio.mjs <slug> [--force]"); process.exit(1); }
const only = flags.filter((f) => !f.startsWith("--"));
const force = flags.includes("--force") || only.length > 0;
const dir = join(ROOT, "audiobooks", "out", slug);
const TYPES = { ".mp3": "audio/mpeg", ".m4b": "audio/mp4", ".jpg": "image/jpeg", ".srt": "text/plain; charset=utf-8" };

const s3 = new S3Client({
  region: "auto",
  endpoint: `https://${R2_ACCOUNT_ID}.r2.cloudflarestorage.com`,
  credentials: { accessKeyId: R2_ACCESS_KEY_ID, secretAccessKey: R2_SECRET_KEY },
});

let sent = 0, skipped = 0;
for (const name of readdirSync(dir).sort()) {
  const type = TYPES[extname(name)];
  if (!type || name.startsWith("_") || (only.length && !only.includes(name))) continue;
  const Key = `${slug}/audio/${name}`;
  if (!force) {
    try { await s3.send(new HeadObjectCommand({ Bucket: R2_BUCKET, Key })); skipped++; continue; } catch {}
  }
  const Body = readFileSync(join(dir, name));
  await s3.send(new PutObjectCommand({
    Bucket: R2_BUCKET, Key, Body, ContentType: type,
    CacheControl: "public, max-age=86400",
  }));
  sent++;
  console.log(`  ${Key}  ${(statSync(join(dir, name)).size / 1e6).toFixed(1)} MB`);
}
console.log(`uploaded ${sent}, already there ${skipped}`);
