#!/usr/bin/env python3
"""
Pull the current state of the blog from the public WordPress.com API and
write it into this repository.

Runs unattended inside GitHub Actions (.github/workflows/backup.yml) and needs
no credentials: it reads only what the blog publishes to the world.

What it writes
--------------
posts/<date>-<slug>.html   the published HTML of the post
posts/<date>-<slug>.md     the same content as Markdown, with front matter
pages/<slug>.{html,md}     same, for static pages
meta/archive.json          machine-readable index of everything
meta/site.json             site details as the API reports them
INDEX.md                   human-readable table, newest first

What it does not touch
----------------------
raw/  — the one-time export of the original Gutenberg block markup. The public
        API does not expose block markup, so that snapshot is left alone.

Stale files are removed: if a post is deleted or its slug changes, the old
file disappears in the same commit, so `git log` shows it.
"""

import json
import os
import re
import shutil
import sys
import urllib.error
import urllib.parse
import urllib.request
from html import unescape

from markdownify import markdownify

SITE = os.environ.get("WP_SITE", "crit.blog")
API = "https://public-api.wordpress.com/rest/v1.1/sites"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PER_PAGE = 100
TIMEOUT = 45

MULTI_BLANK = re.compile(r"\n{3,}")
UNSAFE_FS = re.compile(r'[\\/:*?"<>|\x00-\x1f]')
TAG = re.compile(r"<[^>]+>")


# --------------------------------------------------------------------------- io

def fetch(path, **params):
    url = f"{API}/{urllib.parse.quote(SITE)}/{path}"
    if params:
        url += "?" + urllib.parse.urlencode(params)
    request = urllib.request.Request(url, headers={"User-Agent": "crit-blog-backup"})
    with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
        return json.loads(response.read().decode("utf-8"))


def fetch_all(post_type):
    """Every post of a type, oldest first, following pagination."""
    items, page = [], 1
    while True:
        payload = fetch("posts/", number=PER_PAGE, page=page, type=post_type,
                        status="publish", order_by="date", order="ASC")
        batch = payload.get("posts") or []
        items.extend(batch)
        if len(batch) < PER_PAGE or len(items) >= payload.get("found", 0):
            break
        page += 1
        if page > 50:  # refuse to loop forever on an unexpected response
            break
    return items


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


# ---------------------------------------------------------------- transformation

def readable_slug(raw_slug, limit=70):
    """WordPress percent-encodes Hebrew slugs; decode them for filenames."""
    slug = urllib.parse.unquote(raw_slug or "")
    slug = UNSAFE_FS.sub("-", slug).strip("-. ")
    slug = re.sub(r"-{2,}", "-", slug)
    if len(slug) > limit:
        slug = slug[:limit].rstrip("-")
    return slug or "untitled"


def plain(html_text):
    return unescape(TAG.sub("", html_text or "")).replace(" ", " ").strip()


def to_markdown(html_text):
    md = markdownify(html_text or "", heading_style="ATX", bullets="-",
                     strip=["script", "style"])
    md = md.replace(" ", " ")
    return MULTI_BLANK.sub("\n\n", md).strip() + "\n"


def yaml_scalar(value):
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    text = str(value).replace("\\", "\\\\").replace('"', '\\"')
    return '"' + text.replace("\n", " ").strip() + '"'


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
    return "\n".join(lines + ["---"])


def render(item, kind):
    title = plain(item.get("title"))
    date = (item.get("date") or "")[:10]
    slug = readable_slug(item.get("slug"))
    stem = f"{date}-{slug}" if kind == "posts" else slug
    categories = sorted((item.get("categories") or {}).keys())
    tags = sorted((item.get("tags") or {}).keys())
    content = item.get("content") or ""

    fm = front_matter([
        ("title", title),
        ("date", item.get("date")),
        ("modified", item.get("modified")),
        ("status", item.get("status")),
        ("type", item.get("type")),
        ("wp_id", item.get("ID")),
        ("wp_slug", item.get("slug")),
        ("url", item.get("URL")),
        ("categories", categories),
        ("tags", tags),
        ("featured_image", item.get("featured_image") or None),
        ("excerpt", plain(item.get("excerpt"))),
    ])

    return {
        "stem": stem,
        "html": content,
        "md": f"{fm}\n\n# {title}\n\n{to_markdown(content)}",
        "entry": {
            "kind": kind,
            "id": item.get("ID"),
            "title": title,
            "date": item.get("date"),
            "modified": item.get("modified"),
            "status": item.get("status"),
            "categories": categories,
            "url": item.get("URL"),
            "file": f"{kind}/{stem}.md",
        },
    }


def sync_kind(post_type, kind, entries):
    out_dir = os.path.join(ROOT, kind)
    wanted = set()
    fetched = fetch_all(post_type)
    for item in fetched:
        built = render(item, kind)
        write(os.path.join(out_dir, built["stem"] + ".html"), built["html"])
        write(os.path.join(out_dir, built["stem"] + ".md"), built["md"])
        wanted.update({built["stem"] + ".html", built["stem"] + ".md"})
        entries.append(built["entry"])

    # Only prune when the API actually returned something. An empty response is
    # far more likely to be a hiccup than a blog that lost all its posts, and
    # pruning on it would wipe the archive.
    if fetched and os.path.isdir(out_dir):
        for name in os.listdir(out_dir):
            if name not in wanted and name.endswith((".md", ".html")):
                os.remove(os.path.join(out_dir, name))
                print(f"removed stale file: {kind}/{name}")


# --------------------------------------------------------------------------- index

def build_index(entries, site):
    posts = sorted([e for e in entries if e["kind"] == "posts"],
                   key=lambda e: e["date"] or "", reverse=True)
    pages = [e for e in entries if e["kind"] == "pages"]

    lines = [
        f"# {site.get('name', SITE)} — ארכיון",
        "",
        f"{plain(site.get('description'))}  ",
        f"אתר: <{site.get('URL', 'https://' + SITE)}>",
        "",
        f"**{len(posts)} פוסטים · {len(pages)} עמודים**  ",
        "נוצר אוטומטית על ידי `scripts/wp_sync.py` — אין צורך לערוך ידנית.",
        "",
        "## פוסטים",
        "",
        "| תאריך | כותרת | קטגוריות |",
        "| --- | --- | --- |",
    ]
    for e in posts:
        title = (e["title"] or "").replace("|", "\\|")
        link = urllib.parse.quote(e["file"])
        lines.append(f"| {(e['date'] or '')[:10]} | [{title}]({link}) | "
                     f"{', '.join(e['categories']) or '—'} |")

    if pages:
        lines += ["", "## עמודים", "", "| כותרת |", "| --- |"]
        for e in pages:
            title = (e["title"] or "").replace("|", "\\|")
            lines.append(f"| [{title}]({urllib.parse.quote(e['file'])}) |")

    return "\n".join(lines + [""])


def main():
    try:
        site = fetch("")
    except urllib.error.URLError as err:
        print(f"could not reach the WordPress.com API: {err}", file=sys.stderr)
        return 1

    entries = []
    sync_kind("post", "posts", entries)
    sync_kind("page", "pages", entries)

    if not entries:
        print("the API returned no content — refusing to write an empty archive",
              file=sys.stderr)
        return 1

    write(os.path.join(ROOT, "INDEX.md"), build_index(entries, site))
    write(os.path.join(ROOT, "meta", "site.json"),
          json.dumps({k: site.get(k) for k in
                      ("ID", "name", "description", "URL", "lang", "post_count")},
                     ensure_ascii=False, indent=2) + "\n")
    write(os.path.join(ROOT, "meta", "archive.json"),
          json.dumps({"synced_from": SITE,
                      "items": sorted(entries, key=lambda e: (e["kind"], e["date"] or ""))},
                     ensure_ascii=False, indent=2) + "\n")

    posts = sum(1 for e in entries if e["kind"] == "posts")
    print(f"synced {posts} posts and {len(entries) - posts} pages from {SITE}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
