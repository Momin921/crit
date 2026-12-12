#!/usr/bin/env python3
"""
One-time conversion of the WordPress archive into the new static site.

Input  : posts/*.md (front matter) + posts/*.html (published HTML)
         pages/about.*, meta/media.json
Output : site/src/posts/<date>-<slug>.html   one file per post, ready for Eleventy
         site/src/about.html                  the About page
         site/media-manifest.json             every WordPress file the site uses,
                                              mapped to its new local path

Run from the repo root:  python3 scripts/make_site.py
It is safe to re-run; it overwrites only the files it generates. Posts you
write later as Markdown in site/src/posts/ are never touched.
"""

import json
import os
import re
from urllib.parse import unquote, urlsplit

import yaml
from bs4 import BeautifulSoup, Comment

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = os.path.join(ROOT, "site")
OUT_POSTS = os.path.join(SITE, "src", "posts")

UPLOAD_RE = re.compile(
    r"https?://(?:i\d\.wp\.com/)?(?:crit\.blog|menashe1948gmailcom\.wordpress\.com|menashe1948gmailcom\.files\.wordpress\.com)"
    r"(?:/wp-content)?/uploads/([^\s\"'?#)]+)(?:\?[^\s\"')]*)?"
)
INTERNAL_RE = re.compile(r"https?://(?:www\.)?crit\.blog(?=/)")

manifest = {}


def local_media(url):
    """Map a WordPress upload URL to /media/<yyyy>/<mm>/<file> and remember it."""
    m = UPLOAD_RE.match(url)
    if not m:
        return url
    rel = unquote(m.group(1))
    local = "/media/" + rel
    src = "https://menashe1948gmailcom.wordpress.com/wp-content/uploads/" + m.group(1)
    manifest[local] = src
    return local


def split_front_matter(text):
    if not text.startswith("---"):
        return {}, text
    _, fm, body = text.split("---", 2)
    return yaml.safe_load(fm) or {}, body


def clean_html(html):
    soup = BeautifulSoup(html, "html.parser")

    for c in soup.find_all(string=lambda s: isinstance(s, Comment)):
        c.extract()

    # PDF / file blocks -> a simple download card
    for block in soup.select(".wp-block-file"):
        link = block.find("a", href=True)
        href = local_media(link["href"]) if link else ""
        label = ""
        for a in block.find_all("a"):
            if a.get_text(strip=True) and "wp-block-file__button" not in (a.get("class") or []):
                label = a.get_text(" ", strip=True)
                break
        card = soup.new_tag("a", attrs={"class": "file-card", "href": href, "download": ""})
        icon = soup.new_tag("span", attrs={"class": "file-card__icon", "aria-hidden": "true"})
        icon.string = "PDF"
        text = soup.new_tag("span", attrs={"class": "file-card__text"})
        b = soup.new_tag("b")
        b.string = label or "הורדת הקובץ"
        small = soup.new_tag("small")
        small.string = "להורדה ←"
        text.append(b)
        text.append(small)
        card.append(icon)
        card.append(text)
        block.replace_with(card)

    # Embeds: keep the iframe, drop WordPress wrappers and sandboxing
    for fig in soup.select("figure.wp-block-embed"):
        iframe = fig.find("iframe")
        if not iframe:
            continue
        src = iframe.get("src", "").replace("&#038;", "&")
        wrap = soup.new_tag("figure", attrs={"class": "embed"})
        new = soup.new_tag("iframe", attrs={
            "src": src, "title": iframe.get("title", "וידאו"), "loading": "lazy",
            "allow": "accelerometer; encrypted-media; gyroscope; picture-in-picture; fullscreen",
            "allowfullscreen": "",
        })
        wrap.append(new)
        cap = fig.find("figcaption")
        if cap:
            wrap.append(cap)
        fig.replace_with(wrap)

    for tag in soup.find_all(True):
        # drop WordPress-only attributes
        for attr in list(tag.attrs):
            if attr.startswith("data-") or attr in ("srcset", "sizes", "style") and tag.name != "td":
                del tag[attr]
        for attr in ("src", "href"):
            if tag.get(attr):
                val = tag[attr]
                if UPLOAD_RE.match(val):
                    tag[attr] = local_media(val)
                else:
                    tag[attr] = INTERNAL_RE.sub("", val)
        if tag.name == "img":
            tag["loading"] = "lazy"
            tag["decoding"] = "async"
        if tag.name == "a" and tag.get("href", "").startswith("http"):
            tag["rel"] = "noopener"
        # Gutenberg's own class names stay (wp-block-heading, aligncenter...) because
        # the stylesheet uses a few of them; layout-only helpers go.
        if tag.get("class"):
            keep = [c for c in tag["class"] if not re.match(r"(is-layout|wp-container|wp-block-group-is|has-.*-color|has-text-color|has-background)", c)]
            if keep:
                tag["class"] = keep
            else:
                del tag["class"]

    # unwrap empty paragraphs and spacers
    for p in soup.find_all("p"):
        if not p.get_text(strip=True) and not p.find(["img", "iframe"]):
            p.decompose()
    for s in soup.select(".wp-block-spacer"):
        s.decompose()

    out = str(soup)
    out = re.sub(r"\n{3,}", "\n\n", out).strip() + "\n"
    return out


HEB = "\u05d0-\u05ea"


def hebrew_typography(text):
    """WordPress turned Hebrew acronym marks into English curly quotes (נז”א, רג’ב).
    Put back gershayim and geresh, and use plain quotes around Hebrew quotations."""
    text = re.sub(rf"(?<=[{HEB}])[”“\"](?=[{HEB}])", "״", text)
    text = re.sub(rf"(?<=[{HEB}])[’‘'](?=[{HEB}\s,.:;)]|$)", "׳", text)
    text = re.sub(r"[“”]", '"', text)
    return text


def front_matter(data):
    return "---\n" + yaml.safe_dump(data, allow_unicode=True, sort_keys=False, width=1000) + "---\n"


def build_posts():
    os.makedirs(OUT_POSTS, exist_ok=True)
    count = 0
    for name in sorted(os.listdir(os.path.join(ROOT, "posts"))):
        if not name.endswith(".md"):
            continue
        base = name[:-3]
        fm, _ = split_front_matter(open(os.path.join(ROOT, "posts", name), encoding="utf-8").read())
        if fm.get("status") != "publish":
            continue
        html_path = os.path.join(ROOT, "posts", base + ".html")
        body = open(html_path, encoding="utf-8").read() if os.path.exists(html_path) else ""
        if not body.strip():
            raw = os.path.join(ROOT, "raw", "gutenberg", f"{fm['wp_id']}.html")
            body = open(raw, encoding="utf-8").read()

        path = urlsplit(fm["url"]).path
        permalink = unquote(path)
        if not permalink.endswith("/"):
            permalink += "/"

        excerpt = BeautifulSoup(fm.get("excerpt") or "", "html.parser").get_text(" ", strip=True)
        excerpt = re.sub(r"\s*\[…\]\s*$", "…", excerpt)
        data = {
            "title": BeautifulSoup(fm["title"], "html.parser").get_text(),
            "date": fm["date"],
            "categories": fm.get("categories") or [],
            "excerpt": excerpt,
            "featured_image": local_media(fm["featured_image"]) if fm.get("featured_image") else None,
            "permalink": permalink,
            "wp_id": fm.get("wp_id"),
        }
        if fm.get("tags"):
            data["tags"] = fm["tags"]
        body = clean_html(body)
        if re.search(f"[{HEB}]", data["title"]):
            data["title"] = hebrew_typography(data["title"])
            data["excerpt"] = hebrew_typography(data["excerpt"])
            body = re.sub(r">([^<]+)<", lambda m: ">" + hebrew_typography(m.group(1)) + "<", body)
        out = front_matter(data) + body
        with open(os.path.join(OUT_POSTS, base + ".html"), "w", encoding="utf-8") as fh:
            fh.write(out)
        count += 1
    return count


def build_about():
    fm, _ = split_front_matter(open(os.path.join(ROOT, "pages", "about.md"), encoding="utf-8").read())
    body = open(os.path.join(ROOT, "pages", "about.html"), encoding="utf-8").read()
    soup = BeautifulSoup(clean_html(body), "html.parser")
    # the page repeats its title and a "back home" button; the layout has both
    for h in soup.find_all(["h1", "h2"]):
        if "ברוכים הבאים" in h.get_text():
            h.decompose()
    for a in soup.find_all("a"):
        if "לעמוד הראשי" in a.get_text():
            (a.find_parent(class_="wp-block-buttons") or a).decompose()
    data = {"layout": "page.njk", "title": "אודות", "permalink": "/about/"}
    with open(os.path.join(SITE, "src", "about.html"), "w", encoding="utf-8") as fh:
        fh.write(front_matter(data) + str(soup).strip() + "\n")


def main():
    n = build_posts()
    build_about()
    # the podcast page is built from site/src/_data/podcast.json; keep its cover local too
    local_media("https://crit.blog/wp-content/uploads/2026/10/1030-podcast-cover.jpg")
    with open(os.path.join(SITE, "media-manifest.json"), "w", encoding="utf-8") as fh:
        json.dump(dict(sorted(manifest.items())), fh, ensure_ascii=False, indent=1)
    print(f"{n} posts, {len(manifest)} media files in the manifest")


if __name__ == "__main__":
    main()
