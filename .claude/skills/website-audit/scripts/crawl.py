#!/usr/bin/env python3
"""Discover and crawl a website, saving raw HTML, extracted text, and a
structured manifest for auditing.

Stdlib only. Usage:
    python3 crawl.py https://example.com --out ./audit-work [--max-pages 60]

Outputs into --out:
    manifest.json   one record per fetched URL (status, redirects, SEO tags,
                    headings, links, images, forms, scripts, text stats)
    pages/*.html    raw HTML, named by slug
    text/*.txt      visible text, for copy/grammar review
    robots.txt      fetched robots.txt (if any)
    sitemap-urls.txt  every URL found in sitemaps
"""

import argparse
import heapq
import itertools
import json
import os
import re
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import deque
from html.parser import HTMLParser

DEFAULT_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36 ClaudeCode-WebsiteAudit/1.0"
)

SKIP_EXT = re.compile(
    r"\.(png|jpe?g|gif|svg|webp|avif|ico|css|js|mjs|woff2?|ttf|eot|zip|gz|tgz|"
    r"mp4|mp3|wav|mov|webm|dmg|exe|pkg)(\?|#|$)",
    re.I,
)
DOC_EXT = re.compile(r"\.(pdf|docx?|xlsx?|pptx?|csv)(\?|#|$)", re.I)

# Page-type classification. First match wins, checked against path + title.
PAGE_TYPES = [
    ("pricing", r"pricing|plans|price|cost|packages"),
    ("features", r"features?|capabilit|what-we-do|platform|how-it-works|product-tour"),
    ("integrations", r"integrat|connectors?|marketplace|apps?/|/apps$|plugins?"),
    ("faq", r"faqs?|frequently-asked|help-center|helpcenter"),
    ("knowledge-base", r"knowledge-?base|/kb/|docs?/|documentation|support/|guides?/"),
    ("blog-post", r"/blog/.+|/posts?/.+|/articles?/.+|/news/.+"),
    ("blog-index", r"/blogs?/?$|/news/?$|/articles?/?$|/insights/?$"),
    ("resources", r"resources?|ebooks?|whitepapers?|webinars?|case-stud|customers?|templates?"),
    ("pricing-legal", r"refund|cancellation|sla"),
    ("privacy", r"privacy|gdpr|dpa|data-protection|cookie"),
    ("terms", r"terms|tos|legal|acceptable-use|eula"),
    ("security", r"security|trust-center|compliance|soc2|iso27001"),
    ("about", r"about|team|company|careers?|mission|story"),
    ("contact", r"contact|support$|get-in-touch|talk-to"),
    ("demo", r"demo|book-a|schedule|get-started|request-a|free-trial|trial"),
    ("auth", r"login|log-in|signin|sign-in|signup|sign-up|register|app\.|portal"),
    ("product", r"solutions?|use-?cases?|industr|for-|services?"),
]

# Hrefs that look like unfinished work. In-page anchors (#pricing) are
# legitimate, so only a bare "#" counts.
PLACEHOLDER = re.compile(
    r"^#$|^\s*$|example\.(com|org|net)|yourdomain|your-?site\b|yoursite|"
    r"lorem|ipsum|placeholder|insert-?link|localhost|127\.0\.0\.1|"
    r"javascript:\s*void|TODO|FIXME|dummy-|test123|/xxx",
    re.I,
)


# Crawl priority: lower is fetched first. Key commercial pages must be
# reached before a 2,000-URL sitemap of blog posts exhausts the budget.
PRIORITY = {
    "homepage": 0.0, "pricing": 1.0, "features": 1.0, "integrations": 1.0,
    "faq": 1.0, "contact": 1.0, "demo": 1.0, "about": 1.0, "auth": 1.0,
    "privacy": 1.2, "terms": 1.2, "security": 1.2, "blog-index": 1.2,
    "product": 1.5, "resources": 1.5, "pricing-legal": 1.8,
    "other": 2.5, "blog-post": 3.0, "knowledge-base": 3.0,
}
# Sections that would otherwise swallow the whole page budget.
CAPPED_TYPES = {"blog-post", "knowledge-base", "product", "resources", "other"}


def priority(url):
    path = (urllib.parse.urlparse(url).path or "/").lower()
    if path in ("/", "", "/index.html"):
        return 0.0
    segs = [s for s in path.split("/") if s]
    return PRIORITY.get(classify(url, ""), 2.5) + min(len(segs), 6) * 0.1


def build_opener(ua, insecure=False):
    ctx = ssl.create_default_context()
    ca = os.environ.get("SSL_CERT_FILE") or os.environ.get("REQUESTS_CA_BUNDLE")
    if ca and os.path.exists(ca):
        try:
            ctx.load_verify_locations(ca)
        except Exception:
            pass
    if insecure:
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE

    class Redirects(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            new = super().redirect_request(req, fp, code, msg, headers, newurl)
            if new is not None:
                chain = getattr(req, "redirect_chain", [])
                new.redirect_chain = chain + [(req.full_url, code, newurl)]
            return new

    opener = urllib.request.build_opener(
        urllib.request.HTTPSHandler(context=ctx),
        Redirects(),
        urllib.request.ProxyHandler(urllib.request.getproxies()),
    )
    opener.addheaders = [
        ("User-Agent", ua),
        ("Accept", "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"),
        ("Accept-Language", "en-US,en;q=0.9"),
    ]
    return opener


class PageParser(HTMLParser):
    """Extracts SEO tags, headings, links, images, forms, scripts and text."""

    SKIP_TEXT = {"script", "style", "noscript", "template", "svg"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title_parts = []
        self.metas = {}
        self.og = {}
        self.twitter = {}
        self.canonical = None
        self.robots_meta = None
        self.lang = None
        self.hreflang = []
        self.headings = []          # (level, text)
        self.links = []             # dicts
        self.images = []
        self.forms = []
        self.scripts = []
        self.iframes = []
        self.jsonld = []
        self._stack = []
        self._text = []
        self._buf = None            # active capture buffer (anchor/heading)
        self._buf_target = None
        self._in_jsonld = False

    # -- helpers -----------------------------------------------------
    def _attr(self, attrs, key):
        for k, v in attrs:
            if k.lower() == key:
                return v
        return None

    def _flush_buf(self):
        if self._buf_target is None:
            return
        text = re.sub(r"\s+", " ", "".join(self._buf)).strip()
        kind, payload = self._buf_target
        if kind == "a":
            payload["text"] = text[:300]
            self.links.append(payload)
        elif kind == "h":
            self.headings.append((payload, text[:300]))
        self._buf, self._buf_target = None, None

    # -- parser hooks ------------------------------------------------
    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        self._stack.append(tag)
        if tag == "html":
            self.lang = self._attr(attrs, "lang")
        elif tag == "title":
            self._buf_target = None
        elif tag == "meta":
            name = (self._attr(attrs, "name") or "").lower()
            prop = (self._attr(attrs, "property") or "").lower()
            content = self._attr(attrs, "content") or ""
            if name:
                self.metas[name] = content
                if name == "robots":
                    self.robots_meta = content
                if name.startswith("twitter:"):
                    self.twitter[name] = content
            if prop.startswith("og:"):
                self.og[prop] = content
        elif tag == "link":
            rel = (self._attr(attrs, "rel") or "").lower()
            href = self._attr(attrs, "href")
            if "canonical" in rel:
                self.canonical = href
            if "alternate" in rel and self._attr(attrs, "hreflang"):
                self.hreflang.append({"hreflang": self._attr(attrs, "hreflang"), "href": href})
        elif tag == "a":
            href = self._attr(attrs, "href")
            if href is not None:
                self._flush_buf()
                self._buf = []
                self._buf_target = (
                    "a",
                    {
                        "href": href.strip(),
                        "rel": self._attr(attrs, "rel"),
                        "target": self._attr(attrs, "target"),
                        "aria_label": self._attr(attrs, "aria-label"),
                        "class": self._attr(attrs, "class"),
                    },
                )
        elif tag in ("h1", "h2", "h3", "h4"):
            self._flush_buf()
            self._buf = []
            self._buf_target = ("h", int(tag[1]))
        elif tag == "img":
            self.images.append(
                {
                    "src": self._attr(attrs, "src") or self._attr(attrs, "data-src"),
                    "alt": self._attr(attrs, "alt"),
                    "loading": self._attr(attrs, "loading"),
                    "width": self._attr(attrs, "width"),
                    "height": self._attr(attrs, "height"),
                }
            )
        elif tag == "form":
            self.forms.append(
                {
                    "action": self._attr(attrs, "action"),
                    "method": self._attr(attrs, "method"),
                    "id": self._attr(attrs, "id"),
                    "class": self._attr(attrs, "class"),
                    "fields": [],
                }
            )
        elif tag in ("input", "select", "textarea") and self.forms:
            self.forms[-1]["fields"].append(
                {
                    "tag": tag,
                    "type": self._attr(attrs, "type"),
                    "name": self._attr(attrs, "name"),
                    "placeholder": self._attr(attrs, "placeholder"),
                    "required": self._attr(attrs, "required") is not None,
                    "label_aria": self._attr(attrs, "aria-label"),
                }
            )
        elif tag == "script":
            src = self._attr(attrs, "src")
            typ = (self._attr(attrs, "type") or "").lower()
            if src:
                self.scripts.append(src)
            if typ == "application/ld+json":
                self._in_jsonld = True
                self._jsonld_buf = []
        elif tag == "iframe":
            self.iframes.append(
                {"src": self._attr(attrs, "src"), "title": self._attr(attrs, "title")}
            )
        elif tag == "button":
            lbl = self._attr(attrs, "aria-label")
            if lbl:
                self.links.append({"href": None, "text": lbl, "button": True})

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag in ("a", "h1", "h2", "h3", "h4"):
            self._flush_buf()
        if tag == "script" and self._in_jsonld:
            self.jsonld.append("".join(self._jsonld_buf)[:20000])
            self._in_jsonld = False
        while self._stack:
            if self._stack.pop() == tag:
                break

    def handle_data(self, data):
        if self._in_jsonld:
            self._jsonld_buf.append(data)
            return
        if self._stack and self._stack[-1] == "title":
            self.title_parts.append(data)
            return
        if any(t in self.SKIP_TEXT for t in self._stack):
            return
        if self._buf is not None:
            self._buf.append(data)
        stripped = data.strip()
        if stripped:
            self._text.append(stripped)

    # -- output ------------------------------------------------------
    @property
    def title(self):
        return re.sub(r"\s+", " ", "".join(self.title_parts)).strip()

    @property
    def text(self):
        out, prev = [], None
        for chunk in self._text:
            c = re.sub(r"[ \t]+", " ", chunk)
            if c != prev:
                out.append(c)
            prev = c
        return "\n".join(out)


def classify(url, title):
    path = urllib.parse.urlparse(url).path.lower() or "/"
    hay = path + " " + (title or "").lower()
    if path in ("/", "", "/index.html", "/home"):
        return "homepage"
    for name, pattern in PAGE_TYPES:
        if re.search(pattern, hay):
            return name
    return "other"


def same_site(url, root_host, include_subdomains):
    host = (urllib.parse.urlparse(url).hostname or "").lower()
    root = root_host.lower()
    if host == root:
        return True
    apex = root[4:] if root.startswith("www.") else root
    if host == apex or host == "www." + apex:
        return True
    return include_subdomains and host.endswith("." + apex)


def fetch(opener, url, timeout, method="GET"):
    req = urllib.request.Request(url, method=method)
    req.redirect_chain = []
    started = time.time()
    try:
        with opener.open(req, timeout=timeout) as resp:
            body = resp.read(4_000_000)
            return {
                "url": url,
                "final_url": resp.geturl(),
                "status": resp.status,
                "headers": {k.lower(): v for k, v in resp.headers.items()},
                "redirect_chain": getattr(req, "redirect_chain", []),
                "elapsed_ms": int((time.time() - started) * 1000),
                "body": body,
                "error": None,
            }
    except urllib.error.HTTPError as e:
        body = b""
        try:
            body = e.read(400_000)
        except Exception:
            pass
        return {
            "url": url,
            "final_url": e.geturl() if hasattr(e, "geturl") else url,
            "status": e.code,
            "headers": {k.lower(): v for k, v in (e.headers or {}).items()},
            "redirect_chain": getattr(req, "redirect_chain", []),
            "elapsed_ms": int((time.time() - started) * 1000),
            "body": body,
            "error": f"HTTP {e.code} {e.reason}",
        }
    except Exception as e:
        return {
            "url": url,
            "final_url": url,
            "status": None,
            "headers": {},
            "redirect_chain": [],
            "elapsed_ms": int((time.time() - started) * 1000),
            "body": b"",
            "error": f"{type(e).__name__}: {e}",
        }


def decode(body, headers):
    charset = "utf-8"
    ctype = headers.get("content-type", "")
    m = re.search(r"charset=([\w\-]+)", ctype, re.I)
    if m:
        charset = m.group(1)
    try:
        return body.decode(charset, errors="replace")
    except LookupError:
        return body.decode("utf-8", errors="replace")


def parse_robots(text):
    sitemaps, disallow = [], []
    agent_all = False
    for line in text.splitlines():
        line = line.split("#")[0].strip()
        if not line:
            continue
        key, _, val = line.partition(":")
        key, val = key.strip().lower(), val.strip()
        if key == "sitemap":
            sitemaps.append(val)
        elif key == "user-agent":
            agent_all = val == "*"
        elif key == "disallow" and agent_all and val:
            disallow.append(val)
    return sitemaps, disallow


def blocked(path, disallow):
    return any(path.startswith(rule.rstrip("*")) for rule in disallow if rule != "/")


def slugify(url, seen):
    p = urllib.parse.urlparse(url)
    base = (p.netloc + p.path).strip("/").replace("/", "_") or "root"
    base = re.sub(r"[^A-Za-z0-9._-]", "-", base)[:100] or "page"
    if p.query:
        base += "-q" + str(abs(hash(p.query)) % 10000)
    slug, n = base, 1
    while slug in seen:
        n += 1
        slug = f"{base}-{n}"
    seen.add(slug)
    return slug


def normalize(url, base):
    try:
        joined = urllib.parse.urljoin(base, url)
    except Exception:
        return None
    parsed = urllib.parse.urlparse(joined)
    if parsed.scheme not in ("http", "https"):
        return None
    parsed = parsed._replace(fragment="")
    path = parsed.path or "/"
    return urllib.parse.urlunparse(parsed._replace(path=path))


def main():
    ap = argparse.ArgumentParser(description="Crawl a site for auditing.")
    ap.add_argument("url")
    ap.add_argument("--out", default="./audit-work")
    ap.add_argument("--max-pages", type=int, default=60)
    ap.add_argument("--max-depth", type=int, default=3)
    ap.add_argument("--delay", type=float, default=0.3)
    ap.add_argument("--timeout", type=float, default=25)
    ap.add_argument("--user-agent", default=DEFAULT_UA)
    ap.add_argument("--include-subdomains", action="store_true", default=True)
    ap.add_argument("--no-subdomains", dest="include_subdomains", action="store_false")
    ap.add_argument("--max-per-type", type=int, default=6,
                    help="Cap on blog posts, docs, product and misc pages, so key "
                         "commercial pages are not crowded out. 0 disables.")
    ap.add_argument("--exclude", default=None,
                    help="Regex of URLs to skip (e.g. locale paths: '/(de|fr|es)/').")
    ap.add_argument("--include-only", default=None,
                    help="Regex a URL must match to be crawled.")
    ap.add_argument("--ignore-robots", action="store_true",
                    help="Crawl paths robots.txt disallows (still records them).")
    ap.add_argument("--insecure", action="store_true", help="Skip TLS verification.")
    args = ap.parse_args()

    start = args.url if "://" in args.url else "https://" + args.url
    root_host = urllib.parse.urlparse(start).hostname or ""
    out = os.path.abspath(args.out)
    for sub in ("pages", "text"):
        os.makedirs(os.path.join(out, sub), exist_ok=True)

    opener = build_opener(args.user_agent, args.insecure)

    # --- robots.txt + sitemaps -------------------------------------
    origin = "{0.scheme}://{0.netloc}".format(urllib.parse.urlparse(start))
    robots_res = fetch(opener, origin + "/robots.txt", args.timeout)
    robots_text = decode(robots_res["body"], robots_res["headers"]) if robots_res["status"] == 200 else ""
    if robots_text:
        with open(os.path.join(out, "robots.txt"), "w") as f:
            f.write(robots_text)
    sitemaps, disallow = parse_robots(robots_text)
    if not sitemaps:
        sitemaps = [origin + "/sitemap.xml"]

    sitemap_urls, sitemap_status, seen_maps = [], {}, set()
    queue_maps = deque(sitemaps[:10])
    while queue_maps and len(sitemap_urls) < 3000:
        sm = queue_maps.popleft()
        if sm in seen_maps:
            continue
        seen_maps.add(sm)
        res = fetch(opener, sm, args.timeout)
        sitemap_status[sm] = res["status"] or res["error"]
        if res["status"] != 200:
            continue
        body = decode(res["body"], res["headers"])
        locs = re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", body, re.I)
        if re.search(r"<sitemapindex", body, re.I):
            for loc in locs[:20]:
                queue_maps.append(loc)
        else:
            sitemap_urls.extend(locs)
    if sitemap_urls:
        with open(os.path.join(out, "sitemap-urls.txt"), "w") as f:
            f.write("\n".join(sitemap_urls))

    # --- crawl ------------------------------------------------------
    exclude_re = re.compile(args.exclude) if args.exclude else None
    include_re = re.compile(args.include_only) if args.include_only else None

    counter = itertools.count()
    heap, queued = [], set()

    def push(u, depth, force=False):
        if u in queued or depth > args.max_depth:
            return
        if not force:
            if exclude_re and exclude_re.search(u):
                return
            if include_re and not include_re.search(u):
                return
        queued.add(u)
        heapq.heappush(heap, (-1.0 if force else priority(u), depth, next(counter), u))

    # The URL under audit is always fetched first, whatever it classifies as.
    push(start, 0, force=True)
    origin_home = origin + "/"
    if origin_home != start:
        push(origin_home, 0, force=True)
    for u in sitemap_urls:
        n = normalize(u, start)
        if n and same_site(n, root_host, args.include_subdomains):
            push(n, 1)

    visited, records, slugs = set(), [], set()
    skipped_robots, deferred, type_counts = [], [], {}

    while heap and len(records) < args.max_pages:
        _, depth, _, url = heapq.heappop(heap)
        if url in visited:
            continue
        guess = classify(url, "")
        if (url not in (start, origin_home) and args.max_per_type and guess in CAPPED_TYPES
                and type_counts.get(guess, 0) >= args.max_per_type):
            deferred.append({"url": url, "reason": f"{guess} cap reached"})
            continue
        visited.add(url)
        path = urllib.parse.urlparse(url).path
        if disallow and not args.ignore_robots and blocked(path, disallow):
            skipped_robots.append(url)
            continue
        if SKIP_EXT.search(url):
            continue

        res = fetch(opener, url, args.timeout)
        time.sleep(args.delay)
        ctype = res["headers"].get("content-type", "")
        rec = {
            "url": url,
            "final_url": res["final_url"],
            "status": res["status"],
            "error": res["error"],
            "content_type": ctype,
            "elapsed_ms": res["elapsed_ms"],
            "depth": depth,
            "redirect_chain": [
                {"from": a, "status": c, "to": b} for a, c, b in res["redirect_chain"]
            ],
            "headers_of_interest": {
                k: res["headers"].get(k)
                for k in ("server", "x-robots-tag", "strict-transport-security",
                          "content-security-policy", "cache-control", "set-cookie")
                if res["headers"].get(k)
            },
        }

        if res["status"] != 200 or "html" not in ctype.lower():
            rec["page_type"] = "non-html" if res["status"] == 200 else "error"
            records.append(rec)
            type_counts[rec["page_type"]] = type_counts.get(rec["page_type"], 0) + 1
            continue

        html = decode(res["body"], res["headers"])
        parser = PageParser()
        try:
            parser.feed(html)
            parser._flush_buf()
        except Exception as e:
            rec["parse_error"] = str(e)

        slug = slugify(url, slugs)
        with open(os.path.join(out, "pages", slug + ".html"), "w") as f:
            f.write(html)
        text = parser.text
        with open(os.path.join(out, "text", slug + ".txt"), "w") as f:
            f.write(f"URL: {url}\nTITLE: {parser.title}\n{'='*70}\n{text}\n")

        internal, external, mailto, tel, other = [], [], [], [], []
        for link in parser.links:
            href = (link.get("href") or "").strip()
            if not href:
                continue
            low = href.lower()
            entry = {"href": href, "text": link.get("text", ""),
                     "rel": link.get("rel"), "target": link.get("target")}
            if low.startswith("mailto:"):
                mailto.append(entry)
            elif low.startswith("tel:"):
                tel.append(entry)
            elif low.startswith(("javascript:", "#")) or low.startswith("data:"):
                other.append(entry)
            else:
                absolute = normalize(href, res["final_url"])
                if not absolute:
                    other.append(entry)
                    continue
                entry["abs"] = absolute
                (internal if same_site(absolute, root_host, args.include_subdomains)
                 else external).append(entry)
                if (same_site(absolute, root_host, args.include_subdomains)
                        and absolute not in visited and not SKIP_EXT.search(absolute)
                        and not DOC_EXT.search(absolute)):
                    push(absolute, depth + 1)

        words = len(re.findall(r"\b[\w'-]+\b", text))
        rec.update({
            "slug": slug,
            "page_type": classify(res["final_url"], parser.title),
            "title": parser.title,
            "title_length": len(parser.title),
            "meta_description": parser.metas.get("description"),
            "meta_description_length": len(parser.metas.get("description") or ""),
            "meta_robots": parser.robots_meta,
            "canonical": parser.canonical,
            "canonical_abs": normalize(parser.canonical, res["final_url"]) if parser.canonical else None,
            "lang": parser.lang,
            "hreflang": parser.hreflang,
            "og": parser.og,
            "twitter": parser.twitter,
            "h1": [t for lvl, t in parser.headings if lvl == 1],
            "headings": [{"level": lvl, "text": t} for lvl, t in parser.headings],
            "word_count": words,
            "links": {"internal": internal, "external": external,
                      "mailto": mailto, "tel": tel, "other": other},
            "link_counts": {"internal": len(internal), "external": len(external),
                            "mailto": len(mailto), "tel": len(tel), "other": len(other)},
            "images_total": len(parser.images),
            "images_missing_alt": [
                i["src"] for i in parser.images
                if i.get("src") and (i.get("alt") is None or not i["alt"].strip())
            ][:40],
            "forms": parser.forms,
            "iframes": parser.iframes,
            "third_party_scripts": sorted({
                urllib.parse.urlparse(normalize(s, res["final_url"]) or "").hostname
                for s in parser.scripts
                if normalize(s, res["final_url"])
                and not same_site(normalize(s, res["final_url"]), root_host, True)
            } - {None}),
            "jsonld_types": sorted(set(re.findall(r'"@type"\s*:\s*"([^"]+)"',
                                                  " ".join(parser.jsonld)))),
            "has_jsonld": bool(parser.jsonld),
            "placeholder_links": [
                l["href"] for l in parser.links
                if l.get("href") and PLACEHOLDER.search(l["href"])
            ][:20],
        })
        records.append(rec)
        type_counts[rec["page_type"]] = type_counts.get(rec["page_type"], 0) + 1

    manifest = {
        "start_url": start,
        "root_host": root_host,
        "crawled_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "robots": {
            "url": origin + "/robots.txt",
            "status": robots_res["status"] or robots_res["error"],
            "sitemaps_declared": sitemaps,
            "disallow_rules": disallow,
        },
        "sitemaps": {"checked": sitemap_status, "url_count": len(sitemap_urls)},
        "skipped_by_robots": skipped_robots,
        "deferred_by_cap": deferred[:200],
        "not_crawled_sample": [u for _, _, _, u in sorted(heap)[:100]],
        "queue_remaining": len(heap),
        "page_count": len(records),
        "pages": records,
    }
    with open(os.path.join(out, "manifest.json"), "w") as f:
        json.dump(manifest, f, indent=2)

    # --- console summary -------------------------------------------
    print(f"Crawled {len(records)} pages from {start}")
    print(f"robots.txt: {manifest['robots']['status']}  "
          f"sitemap URLs: {len(sitemap_urls)}  queue left: {len(heap)}")
    if skipped_robots:
        print(f"Skipped by robots.txt: {len(skipped_robots)}")
    if deferred:
        print(f"Deferred by --max-per-type: {len(deferred)} "
              "(see manifest.deferred_by_cap; raise the cap to reach them)")
    by_type = {}
    for r in records:
        by_type.setdefault(r.get("page_type", "?"), []).append(r)
    print("\nPAGE TYPE          COUNT")
    for t in sorted(by_type):
        print(f"  {t:<18} {len(by_type[t])}")
    print("\nSTATUS  TYPE              WORDS  TITLE / URL")
    for r in records:
        print(f"  {str(r['status'] or 'ERR'):<5} {r.get('page_type','?'):<17} "
              f"{str(r.get('word_count','-')):>5}  {(r.get('title') or r['url'])[:78]}")
        print(f"        {r['url']}")
    print(f"\nManifest: {os.path.join(out, 'manifest.json')}")
    print(f"Text for copy review: {os.path.join(out, 'text')}/")


if __name__ == "__main__":
    sys.exit(main())
