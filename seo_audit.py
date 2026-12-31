#!/usr/bin/env python3
"""Audit the technical SEO basics of one page and score them.

Checks the title, meta description, heading structure, image alt text,
canonical link, Open Graph tags, viewport, language, robots directives,
structured data, word count and the split between internal and external links.
Works on a live URL or on a saved HTML file.

Example
-------
    python3 seo_audit.py --url https://example.com
    python3 seo_audit.py --file data/sample_page.html --json
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.error
import urllib.request
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlparse

USER_AGENT = ("Mozilla/5.0 (compatible; seo-audit/1.0; "
              "+https://github.com/waleedivr/digital-marketing-tools)")


class PageParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title = ""
        self.meta: dict[str, str] = {}
        self.h1: list[str] = []
        self.h1_count = 0
        self.h2_count = 0
        self.images = 0
        self.images_without_alt = 0
        self.links: list[str] = []
        self.canonical = ""
        self.lang = ""
        self.has_structured_data = False
        self._in_title = False
        self._in_h1 = False
        self._h1_parts: list[str] = []
        self._skip = 0
        self._text: list[str] = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "title":
            self._in_title = True
        elif tag == "html":
            self.lang = (attrs.get("lang") or "").strip()
        elif tag == "meta":
            name = (attrs.get("name") or attrs.get("property") or "").lower()
            content = attrs.get("content") or ""
            if name:
                self.meta[name] = content
        elif tag == "h1":
            self.h1_count += 1
            self._in_h1 = True
            self._h1_parts = []
        elif tag == "h2":
            self.h2_count += 1
        elif tag == "img":
            self.images += 1
            if not (attrs.get("alt") or "").strip():
                self.images_without_alt += 1
        elif tag == "a":
            href = (attrs.get("href") or "").strip()
            if href:
                self.links.append(href)
        elif tag == "link":
            if (attrs.get("rel") or "").lower() == "canonical":
                self.canonical = attrs.get("href") or ""
        elif tag == "script":
            if (attrs.get("type") or "").lower() == "application/ld+json":
                self.has_structured_data = True
            self._skip += 1
        elif tag == "style":
            self._skip += 1

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        elif tag == "h1":
            self._in_h1 = False
            self.h1.append(" ".join("".join(self._h1_parts).split()))
            self._h1_parts = []
        elif tag in ("script", "style"):
            self._skip = max(0, self._skip - 1)

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        if self._in_h1:
            self._h1_parts.append(data)
        if not self._skip and not self._in_title:
            self._text.append(data)

    @property
    def word_count(self) -> int:
        return len(re.findall(r"\w+", " ".join(self._text)))


def fetch(url: str, timeout: int) -> tuple[str, str]:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        charset = response.headers.get_content_charset() or "utf-8"
        return response.read().decode(charset, errors="replace"), response.geturl()


def audit(html: str, base_url: str) -> dict:
    parser = PageParser()
    parser.feed(html)

    title = " ".join(parser.title.split())
    description = parser.meta.get("description", "").strip()
    robots = parser.meta.get("robots", "").lower()
    host = urlparse(base_url).netloc
    internal = external = 0
    for href in parser.links:
        if href.startswith(("#", "mailto:", "tel:", "javascript:")):
            continue
        target = urlparse(urljoin(base_url, href))
        if target.netloc and target.netloc != host:
            external += 1
        else:
            internal += 1

    checks = []

    def add(name: str, weight: int, passed: bool, detail: str) -> None:
        checks.append({"check": name, "weight": weight,
                       "passed": bool(passed), "detail": detail})

    add("HTTPS", 5, base_url.startswith("https://"), base_url.split(":")[0])
    add("Title tag", 10, bool(title), f"{len(title)} chars: {title[:70]}")
    add("Title length", 5, 15 <= len(title) <= 60, f"{len(title)} chars (aim 15-60)")
    add("Meta description", 10, bool(description),
        f"{len(description)} chars")
    add("Description length", 5, 50 <= len(description) <= 160,
        f"{len(description)} chars (aim 50-160)")
    add("Single H1", 10, parser.h1_count == 1, f"{parser.h1_count} h1 tag(s)")
    add("Image alt text", 10, parser.images_without_alt == 0,
        f"{parser.images_without_alt}/{parser.images} images without alt")
    add("Canonical link", 5, bool(parser.canonical), parser.canonical or "missing")
    add("Open Graph tags", 5, "og:title" in parser.meta and "og:image" in parser.meta,
        ", ".join(sorted(k for k in parser.meta if k.startswith("og:"))) or "none")
    add("Viewport meta", 5, "viewport" in parser.meta,
        parser.meta.get("viewport", "missing"))
    add("HTML lang", 5, bool(parser.lang), parser.lang or "missing")
    add("Indexable", 5, "noindex" not in robots, robots or "index, follow (default)")
    add("Structured data", 5, parser.has_structured_data,
        "JSON-LD found" if parser.has_structured_data else "none found")
    add("Content length", 10, parser.word_count >= 300,
        f"{parser.word_count} words (aim 300+)")
    add("Internal links", 5, internal > 0, f"{internal} internal, {external} external")

    score = sum(c["weight"] for c in checks if c["passed"])
    return {
        "score": score,
        "max_score": sum(c["weight"] for c in checks),
        "checks": checks,
        "issues": [f"{c['check']}: {c['detail']}" for c in checks if not c["passed"]],
        "stats": {"title": title, "description": description,
                  "h1": parser.h1, "h2_count": parser.h2_count,
                  "images": parser.images,
                  "images_without_alt": parser.images_without_alt,
                  "internal_links": internal, "external_links": external,
                  "word_count": parser.word_count, "lang": parser.lang},
    }


def as_text(result: dict) -> str:
    lines = [f"SEO audit - score {result['score']}/{result['max_score']}", "=" * 34, ""]
    for check in result["checks"]:
        mark = "PASS" if check["passed"] else "FAIL"
        lines.append(f"[{mark}] {check['check']:<20} {check['detail']}")
    lines += ["", f"Issues found: {len(result['issues'])}"]
    lines += [f"- {issue}" for issue in result["issues"]]
    return "\n".join(lines)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--url", help="page to fetch and audit")
    source.add_argument("--file", type=Path, help="saved HTML file to audit")
    parser.add_argument("--timeout", type=int, default=15, help="fetch timeout in seconds")
    parser.add_argument("--json", action="store_true", help="print JSON")
    args = parser.parse_args(argv)

    if args.file:
        try:
            html = args.file.read_text(encoding="utf-8", errors="replace")
        except FileNotFoundError:
            print(f"error: file not found: {args.file}", file=sys.stderr)
            return 2
        base_url = "https://example.com/" + args.file.name
    else:
        try:
            html, base_url = fetch(args.url, args.timeout)
        except urllib.error.HTTPError as exc:
            print(f"error: the server answered {exc.code} for {args.url}",
                  file=sys.stderr)
            return 2
        except (urllib.error.URLError, TimeoutError) as exc:
            print(f"error: could not fetch {args.url} ({exc})", file=sys.stderr)
            return 2

    result = audit(html, base_url)
    result["url"] = base_url
    print(json.dumps(result, indent=2) if args.json else as_text(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
