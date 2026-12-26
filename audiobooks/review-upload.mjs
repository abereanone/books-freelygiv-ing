// R2 side of review_video.py:  node audiobooks/review-upload.mjs put <file> <key>   |   delete <key>
// review/<md5>/x.mp4 is a video being reviewed; <book slug>/video/x.mp4 is the public download.
import { S3Client, PutObjectCommand, DeleteObjectCommand } from "@aws-sdk/client-s3";
import { createReadStream, readFileSync, statSync } from "fs";
import { basename } from "path";

for (const line of readFileSync(new URL("../.env", import.meta.url), "utf8").split("\n")) {
  const [k, ...v] = line.split("=");
  if (k && v.length) process.env[k.trim()] = v.join("=").trim();
}
const { R2_ACCOUNT_ID, R2_ACCESS_KEY_ID, R2_SECRET_KEY, R2_BUCKET: Bucket } = process.env;
const [action, ...args] = process.argv.slice(2);
const Key = args.at(-1);
const review = /^review\/[0-9a-f]{32}\/[a-z0-9-]+\.mp4$/.test(Key ?? "");
const download = /^[a-z0-9-]+\/video\/[a-z0-9-]+\.mp4$/.test(Key ?? "");
if (!review && !(download && action === "put")) { console.error("only review videos and public downloads"); process.exit(1); }
const s3 = new S3Client({
  region: "auto",
  endpoint: `https://${R2_ACCOUNT_ID}.r2.cloudflarestorage.com`,
  credentials: { accessKeyId: R2_ACCESS_KEY_ID, secretAccessKey: R2_SECRET_KEY },
});
if (action === "put") {
  await s3.send(new PutObjectCommand({ Bucket, Key, Body: createReadStream(args[0]), ContentLength: statSync(args[0]).size,
    ContentType: "video/mp4", CacheControl: `${review ? "private" : "public"}, max-age=604800`,
    ...(download && { ContentDisposition: `attachment; filename="${basename(args[0]).replace(/[^\x20-\x7e]|"/g, "")}"` }) }));
} else if (action === "delete") await s3.send(new DeleteObjectCommand({ Bucket, Key }));
else { console.error("put or delete"); process.exit(1); }
