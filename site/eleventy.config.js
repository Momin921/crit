import { readFileSync } from "node:fs";
import { EleventyHtmlBasePlugin } from "@11ty/eleventy";
import { eleventyImageTransformPlugin } from "@11ty/eleventy-img";
// Eleventy config for crit.blog
const HE_MONTHS = ["בינואר","בפברואר","במרץ","באפריל","במאי","ביוני","ביולי","באוגוסט","בספטמבר","באוקטובר","בנובמבר","בדצמבר"];

function stripTags(html = "") {
  return String(html).replace(/<[^>]*>/g, " ").replace(/&[a-z#0-9]+;/gi, " ").replace(/\s+/g, " ").trim();
}

export default function (eleventyConfig) {
  eleventyConfig.addPassthroughCopy({ "src/assets": "assets" });
  eleventyConfig.addPlugin(EleventyHtmlBasePlugin);
  // Every <img> becomes a sharp, light <picture>: AVIF + WebP in several sizes, never upscaled.
  eleventyConfig.addPlugin(eleventyImageTransformPlugin, {
    formats: ["webp", "auto"],
    widths: [480, 960, 1600],
    urlPath: "/img/",
    outputDir: "./_site/img/",
    failOnError: false,
    htmlOptions: { imgAttributes: { loading: "lazy", decoding: "async", sizes: "(max-width: 700px) 100vw, 800px" } },
    sharpWebpOptions: { quality: 80 },
    cacheOptions: { duration: "30d" },
  });
  eleventyConfig.addPassthroughCopy({ "src/media": "media" });

  // --- Collections -------------------------------------------------------
  eleventyConfig.addCollection("posts", (api) =>
    api.getFilteredByGlob("src/posts/*.{md,html}")
      .filter((p) => !p.data.draft)
      .sort((a, b) => b.date - a.date)
  );

  eleventyConfig.addCollection("categories", (api) => {
    const map = new Map();
    api.getFilteredByGlob("src/posts/*.{md,html}").forEach((p) => {
      (p.data.categories || []).forEach((c) => {
        if (!map.has(c)) map.set(c, []);
        map.get(c).push(p);
      });
    });
    return [...map.entries()]
      .map(([name, posts]) => ({ name, posts: posts.sort((a, b) => b.date - a.date) }))
      .sort((a, b) => b.posts.length - a.posts.length);
  });

  // --- Filters -----------------------------------------------------------
  // Dates are shown in English ("Sep 14, 2026")
  eleventyConfig.addFilter("heDate", (d) =>
    new Date(d).toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric", timeZone: "Asia/Jerusalem" }));
  eleventyConfig.addFilter("encodeUri", (u) => encodeURI(decodeURI(u)));
  eleventyConfig.addFilter("isoDate", (d) => new Date(d).toISOString());
  eleventyConfig.addFilter("year", (d) => new Date(d).getFullYear());
  eleventyConfig.addFilter("readingTime", (html) => {
    const words = stripTags(html).split(" ").filter(Boolean).length;
    return Math.max(1, Math.round(words / 133)); // ~50% slower than the usual 200 wpm
  });
  eleventyConfig.addFilter("plain", (html) => stripTags(html));
  eleventyConfig.addFilter("excerptOf", (post) => {
    if (post.data.excerpt) return stripTags(post.data.excerpt).replace(/\s*\[…\]\s*$/, "…");
    const t = stripTags(post.content || "");
    return t.length > 220 ? t.slice(0, 220).replace(/\s\S*$/, "") + "…" : t;
  });
  eleventyConfig.addFilter("catUrl", (name) => `/category/${encodeURIComponent(String(name).trim().replace(/\s+/g, "-"))}/`);
  eleventyConfig.addFilter("catSlug", (name) => String(name).trim().replace(/\s+/g, "-"));
  eleventyConfig.addFilter("isLatin", (s) => /^[\x00-\x7F“”’‘–—…]*$/.test(String(s).slice(0, 60)));
  eleventyConfig.addFilter("absUrl", (path, base) => new URL(path, base).href);
  eleventyConfig.addFilter("limit", (arr, n) => (arr || []).slice(0, n));
  eleventyConfig.addFilter("exclude", (arr, item) => (arr || []).filter((x) => x.url !== item.url));
  eleventyConfig.addFilter("related", (all, page, cats, n = 3) => {
    const set = new Set(cats || []);
    const same = all.filter((p) => p.url !== page.url && (p.data.categories || []).some((c) => set.has(c)));
    const rest = all.filter((p) => p.url !== page.url && !same.includes(p));
    return [...same, ...rest].slice(0, n);
  });
  eleventyConfig.addFilter("neighbors", (all, url) => {
    const i = all.findIndex((p) => p.url === url);
    return { newer: i > 0 ? all[i - 1] : null, older: i >= 0 && i < all.length - 1 ? all[i + 1] : null };
  });
  eleventyConfig.addFilter("byYear", (posts) => {
    const out = [];
    for (const p of posts) {
      const y = new Date(p.date).getFullYear();
      if (!out.length || out.at(-1).year !== y) out.push({ year: y, posts: [] });
      out.at(-1).posts.push(p);
    }
    return out;
  });
  // Show the excerpt under the title only when the post doesn't open with it.
  eleventyConfig.addFilter("needsDek", (excerpt, html) => {
    if (!excerpt) return false;
    const norm = (t) => stripTags(t).replace(/[^\p{L}\p{N}]+/gu, "");
    return !norm(html).slice(0, 400).includes(norm(excerpt).replace(/…$/, "").slice(0, 60));
  });
  const siteData = JSON.parse(readFileSync(new URL("./src/_data/site.json", import.meta.url), "utf8"));
  eleventyConfig.addFilter("catColor", (name) => (siteData.colors || {})[name] || "var(--accent)");
  // Stable, CSS-safe name so a post's image can morph between list and post page
  eleventyConfig.addFilter("vt", (url) => {
    let h = 0;
    for (const ch of String(url)) h = (h * 31 + ch.codePointAt(0)) >>> 0;
    return "p" + h.toString(36);
  });
  eleventyConfig.addFilter("json", (v) => JSON.stringify(v));

  return {
    pathPrefix: process.env.PATH_PREFIX || "/",
    dir: { input: "src", includes: "_includes", data: "_data", output: "_site" },
    templateFormats: ["njk", "md", "html"],
    markdownTemplateEngine: "njk",
    htmlTemplateEngine: "njk",
  };
}
