// R2 side of review_video.py:  node audiobooks/review-upload.mjs put <file> <key>   |   delete <key>
import { S3Client, PutObjectCommand, DeleteObjectCommand } from "@aws-sdk/client-s3";
import { createReadStream, readFileSync, statSync } from "fs";

for (const line of readFileSync(new URL("../.env", import.meta.url), "utf8").split("\n")) {
  const [k, ...v] = line.split("=");
  if (k && v.length) process.env[k.trim()] = v.join("=").trim();
}
const { R2_ACCOUNT_ID, R2_ACCESS_KEY_ID, R2_SECRET_KEY, R2_BUCKET: Bucket } = process.env;
const [action, ...args] = process.argv.slice(2);
const Key = args.at(-1);
if (!/^review\/[0-9a-f]{32}\/[a-z0-9-]+\.mp4$/.test(Key ?? "")) { console.error("only review/ videos"); process.exit(1); }
const s3 = new S3Client({
  region: "auto",
  endpoint: `https://${R2_ACCOUNT_ID}.r2.cloudflarestorage.com`,
  credentials: { accessKeyId: R2_ACCESS_KEY_ID, secretAccessKey: R2_SECRET_KEY },
});
if (action === "put") {
  await s3.send(new PutObjectCommand({ Bucket, Key, Body: createReadStream(args[0]), ContentLength: statSync(args[0]).size,
    ContentType: "video/mp4", CacheControl: "private, max-age=604800" }));
} else if (action === "delete") await s3.send(new DeleteObjectCommand({ Bucket, Key }));
else { console.error("put or delete"); process.exit(1); }
