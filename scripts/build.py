#!/usr/bin/env python3
"""
Rebuild the readable Markdown layer from the one-time Gutenberg snapshot.

Input  : raw/gutenberg/<id>.html   verbatim Gutenberg block markup
         raw/metadata.json         metadata for every post and page
         meta/categories.json, meta/media.json, meta/site.json

Output : posts/<YYYY-MM-DD>-<slug>.md, pages/<slug>.md, INDEX.md,
         meta/archive.json

This covers the archive as it stood on the day it was exported. Ongoing
updates come from scripts/wp_sync.py, which talks to the live blog.
"""

import json
import os
import re
import sys
from urllib.parse import unquote

from markdownify import markdownify

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

BLOCK_COMMENT = re.compile(r"<!--\s*/?wp:.*?-->", re.DOTALL)
MULTI_BLANK = re.compile(r"\n{3,}")
UNSAFE_FS = re.compile(r'[\\/:*?"<>|\x00-\x1f]')


def load(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


def readable_slug(raw_slug, limit=70):
    """WordPress percent-encodes Hebrew slugs; decode them back for filenames."""
    slug = unquote(raw_slug)
    slug = UNSAFE_FS.sub("-", slug).strip("-. ")
    slug = re.sub(r"-{2,}", "-", slug)
    if len(slug) > limit:
        slug = slug[:limit].rstrip("-")
    return slug or "untitled"


def to_markdown(block_html):
    """Gutenberg block markup -> Markdown. Block delimiters are dropped."""
    html = BLOCK_COMMENT.sub("", block_html)
    md = markdownify(html, heading_style="ATX", bullets="-", strip=["script", "style"])
    md = md.replace(" ", " ")
    md = MULTI_BLANK.sub("\n\n", md)
    return md.strip() + "\n"


def yaml_scalar(value):
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    text = str(value).replace("\\", "\\\\").replace('"', '\\"')
    text = text.replace("\n", " ").strip()
    return f'"{text}"'


def front_matter(pairs):
    lines = ["---"]
    for key, value in pairs:
        if isinstance(value, list):
            if not value:
                lines.append(f"{key}: []")
            else:
                lines.append(f"{key}:")
                lines.extend(f"  - {yaml_scalar(v)}" for v in value)
        else:
            lines.append(f"{key}: {yaml_scalar(value)}")
    lines.append("---")
    return "\n".join(lines)


def build_kind(kind, out_dir, categories, media, entries, snapshot):
    raw_dir = os.path.join(ROOT, "raw", "gutenberg")
    for item_id in sorted(snapshot.get(kind, {}), key=int):
        meta = snapshot[kind][item_id]
        body = read(os.path.join(raw_dir, f"{item_id}.html"))

        date = (meta.get("date") or "")[:10]
        slug = readable_slug(meta.get("slug") or str(item_id))
        stem = f"{date}-{slug}" if kind == "posts" else slug

        cat_names = [
            categories.get(str(c), {}).get("name", str(c))
            for c in (meta.get("categories") or [])
        ]
        featured = meta.get("featured_media") or 0
        featured_url = media.get(str(featured), {}).get("source_url") if featured else None

        fm = front_matter([
            ("title", meta.get("title")),
            ("date", meta.get("date")),
            ("modified", meta.get("modified")),
            ("status", meta.get("status")),
            ("type", meta.get("type")),
            ("wp_id", meta.get("id")),
            ("wp_slug", meta.get("slug")),
            ("url", meta.get("link")),
            ("categories", cat_names),
            ("tags", meta.get("tags") or []),
            ("featured_media_id", featured or None),
            ("featured_media_url", featured_url),
            ("comment_status", meta.get("comment_status")),
            ("excerpt", meta.get("excerpt")),
        ])

        write(os.path.join(ROOT, out_dir, f"{stem}.md"),
              f"{fm}\n\n# {meta.get('title', '')}\n\n{to_markdown(body)}")

        entries.append({
            "kind": kind,
            "id": meta.get("id"),
            "title": meta.get("title"),
            "date": meta.get("date"),
            "modified": meta.get("modified"),
            "status": meta.get("status"),
            "categories": cat_names,
            "url": meta.get("link"),
            "file": f"{out_dir}/{stem}.md",
            "bytes": len(body.encode("utf-8")),
        })


def build_index(entries, site):
    posts = sorted(
        [e for e in entries if e["kind"] == "posts"],
        key=lambda e: e["date"] or "",
        reverse=True,
    )
    pages = [e for e in entries if e["kind"] == "pages"]

    lines = [
        f"# {site.get('name')} — ארכיון",
        "",
        f"{site.get('description', '')}  ",
        f"אתר: <{('https://' + site['primary_domain']) if site.get('primary_domain') else ''}>",
        "",
        f"**{len(posts)} פוסטים · {len(pages)} עמודים**",
        "",
        "## פוסטים",
        "",
        "| תאריך | כותרת | קטגוריות | סטטוס |",
        "| --- | --- | --- | --- |",
    ]
    for e in posts:
        title = (e["title"] or "").replace("|", "\\|")
        link = e["file"].replace(" ", "%20")
        cats = ", ".join(e["categories"]) or "—"
        lines.append(f"| {(e['date'] or '')[:10]} | [{title}]({link}) | {cats} | {e['status']} |")

    if pages:
        lines += ["", "## עמודים", "", "| כותרת | סטטוס |", "| --- | --- |"]
        for e in pages:
            title = (e["title"] or "").replace("|", "\\|")
            link = e["file"].replace(" ", "%20")
            lines.append(f"| [{title}]({link}) | {e['status']} |")

    lines.append("")
    return "\n".join(lines)


def main():
    categories = load(os.path.join(ROOT, "meta", "categories.json"))
    media = load(os.path.join(ROOT, "meta", "media.json"))
    site = load(os.path.join(ROOT, "meta", "site.json"))

    snapshot = load(os.path.join(ROOT, "raw", "metadata.json"))

    entries = []
    build_kind("posts", "posts", categories, media, entries, snapshot)
    build_kind("pages", "pages", categories, media, entries, snapshot)

    write(os.path.join(ROOT, "INDEX.md"), build_index(entries, site))
    write(
        os.path.join(ROOT, "meta", "archive.json"),
        json.dumps(
            {"site": site, "items": sorted(entries, key=lambda e: (e["kind"], e["date"] or ""))},
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
    )

    print(f"built {len([e for e in entries if e['kind'] == 'posts'])} posts, "
          f"{len([e for e in entries if e['kind'] == 'pages'])} pages")
    return 0


if __name__ == "__main__":
    sys.exit(main())
