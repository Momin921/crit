// Renders every _site/og/*.html share card into a small square 240x240 PNG next to it
// (images under 300px wide make WhatsApp and Facebook show the compact preview).
// Run after `eleventy`: node scripts/og.mjs
import { createServer } from "node:http";
import { readFile, readdir, unlink } from "node:fs/promises";
import { extname, join, normalize } from "node:path";
import { chromium } from "playwright";
import sharp from "sharp";

const ROOT = new URL("../_site/", import.meta.url).pathname;
const PREFIX = (process.env.PATH_PREFIX || "/").replace(/\/?$/, "/");
const TYPES = { ".html": "text/html; charset=utf-8", ".css": "text/css", ".js": "text/javascript", ".woff2": "font/woff2",
  ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp", ".svg": "image/svg+xml", ".gif": "image/gif" };

const server = createServer(async (req, res) => {
  let path = decodeURIComponent(new URL(req.url, "http://x").pathname);
  if (path.startsWith(PREFIX)) path = "/" + path.slice(PREFIX.length);
  const file = normalize(join(ROOT, path));
  try {
    const body = await readFile(file);
    res.writeHead(200, { "content-type": TYPES[extname(file).toLowerCase()] || "application/octet-stream" });
    res.end(body);
  } catch {
    res.writeHead(404); res.end();
  }
}).listen(0);
const base = `http://localhost:${server.address().port}${PREFIX}`;

const cards = (await readdir(join(ROOT, "og"))).filter((f) => f.endsWith(".html"));
const browser = await chromium.launch(process.env.CHROMIUM_PATH ? { executablePath: process.env.CHROMIUM_PATH } : {});
const page = await browser.newPage({ viewport: { width: 400, height: 400 }, deviceScaleFactor: 2 });
for (const f of cards) {
  await page.goto(base + "og/" + f, { waitUntil: "networkidle" });
  await page.evaluate(() => document.fonts.ready);
  // Render sharp at 800px, then scale down carefully to 240px (keeps detail crisp)
  const shot = await page.screenshot();
  await sharp(shot).resize(240, 240, { kernel: "lanczos3" }).sharpen({ sigma: 0.5 })
    .png({ compressionLevel: 9 }).toFile(join(ROOT, "og", f.replace(/\.html$/, ".png")));
  await unlink(join(ROOT, "og", f)); // the HTML is only a template for the image
}
await browser.close();
server.close();
console.log(`${cards.length} share images`);
