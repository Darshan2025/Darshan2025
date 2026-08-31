#!/usr/bin/env python3
"""Render pages in a real browser to catch what a static crawl cannot:
client-rendered copy, console errors, failed network requests, and layout
that breaks at mobile width.

Requires Playwright. If it is missing:
    pip install playwright && python3 -m playwright install chromium
(In sandboxes that ship Chromium already, set PLAYWRIGHT_BROWSERS_PATH and
skip the download.)

Usage:
    python3 render.py ./audit-work --urls URL [URL ...]
    python3 render.py ./audit-work --from-manifest --limit 12
    python3 render.py ./audit-work --urls URL --screenshot
"""

import argparse
import json
import os
import re
import sys

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sys.exit("Playwright is not installed. Run:\n"
             "  pip install playwright && python3 -m playwright install chromium\n"
             "Then re-run this script. Skip browser checks if it cannot be installed "
             "and say so in the report's 'could not verify' section.")

def find_chromium():
    """Playwright's pinned build often differs from a preinstalled Chromium.
    Fall back to whatever browser is actually on disk rather than failing."""
    explicit = os.environ.get("AUDIT_CHROMIUM_PATH")
    if explicit and os.path.exists(explicit):
        return explicit
    roots = [os.environ.get("PLAYWRIGHT_BROWSERS_PATH"), "/opt/pw-browsers",
             os.path.expanduser("~/.cache/ms-playwright")]
    for root in filter(None, roots):
        if not os.path.isdir(root):
            continue
        for entry in sorted(os.listdir(root), reverse=True):
            for rel in ("chrome-linux/chrome", "chrome-linux/headless_shell",
                        "chrome-mac/Chromium.app/Contents/MacOS/Chromium",
                        "chrome-win/chrome.exe"):
                cand = os.path.join(root, entry, rel)
                if os.path.exists(cand):
                    return cand
    for cand in ("/usr/bin/chromium", "/usr/bin/chromium-browser",
                 "/usr/bin/google-chrome", "/opt/pw-browsers/chromium"):
        if os.path.exists(cand) and os.path.isfile(cand):
            return cand
    return None


VIEWPORTS = {"desktop": {"width": 1440, "height": 900},
             "mobile": {"width": 390, "height": 844}}

# Console noise that is not a site defect.
IGNORABLE = re.compile(
    r"favicon|DevTools|Download the React DevTools|third-party cookie|"
    r"Slow network|preload|was preloaded using link preload|"
    r"deprecated.*StorageType|Tracking Prevention", re.I)


def audit_page(page, url, timeout, viewport_name):
    console, page_errors, failed = [], [], []
    page.on("console", lambda m: console.append(
        {"type": m.type, "text": m.text[:400],
         "location": (m.location or {}).get("url", "")})
        if m.type in ("error", "warning") else None)
    page.on("pageerror", lambda e: page_errors.append(str(e)[:400]))
    page.on("requestfailed", lambda r: failed.append(
        {"url": r.url[:300], "method": r.method,
         "failure": (r.failure or "")[:200],
         "resource_type": r.resource_type}))
    responses = []
    page.on("response", lambda r: responses.append(
        {"url": r.url[:300], "status": r.status, "type": r.request.resource_type})
        if r.status >= 400 else None)

    result = {"url": url, "viewport": viewport_name}
    try:
        resp = page.goto(url, wait_until="networkidle", timeout=timeout)
        result["status"] = resp.status if resp else None
        result["final_url"] = page.url
    except Exception as e:
        result["error"] = f"{type(e).__name__}: {e}"
        return result

    try:
        page.wait_for_timeout(1200)
        body_text = page.inner_text("body")
        result["rendered_word_count"] = len(re.findall(r"\b[\w'-]+\b", body_text))
        result["rendered_text"] = body_text
        result["title"] = page.title()
        result["h1"] = page.eval_on_selector_all("h1", "els => els.map(e => e.innerText.trim())")
        # Horizontal overflow is the classic mobile break.
        result["horizontal_overflow_px"] = page.evaluate(
            "() => Math.max(0, document.documentElement.scrollWidth - window.innerWidth)")
        result["forms"] = page.eval_on_selector_all(
            "form",
            "els => els.map(f => ({action: f.getAttribute('action'), "
            "method: f.getAttribute('method'), "
            "fields: Array.from(f.elements).map(e => e.name || e.type).filter(Boolean)}))")
        result["iframes"] = page.eval_on_selector_all(
            "iframe", "els => els.map(e => e.getAttribute('src'))")
        # Buttons and links that go nowhere.
        result["dead_ctas"] = page.eval_on_selector_all(
            "a",
            "els => els.filter(a => {const h=(a.getAttribute('href')||'').trim(); "
            "return h==='' || h==='#' || h.toLowerCase().startsWith('javascript:void');})"
            ".map(a => a.innerText.trim().slice(0,80)).filter(Boolean).slice(0,25)")
        result["images_broken"] = page.eval_on_selector_all(
            "img",
            "els => els.filter(i => i.complete && i.naturalWidth === 0)"
            ".map(i => i.currentSrc || i.src).slice(0,25)")
    except Exception as e:
        result["extract_error"] = f"{type(e).__name__}: {e}"

    result["console_errors"] = [c for c in console
                                if c["type"] == "error" and not IGNORABLE.search(c["text"])]
    result["console_warnings"] = [c for c in console
                                  if c["type"] == "warning"
                                  and not IGNORABLE.search(c["text"])][:15]
    result["page_errors"] = page_errors
    result["failed_requests"] = [f for f in failed if not IGNORABLE.search(f["url"])]
    result["error_responses"] = responses
    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("workdir")
    ap.add_argument("--urls", nargs="*", default=[])
    ap.add_argument("--from-manifest", action="store_true",
                    help="Take URLs from the crawl manifest, key pages first.")
    ap.add_argument("--limit", type=int, default=10)
    ap.add_argument("--timeout", type=int, default=45000)
    ap.add_argument("--mobile", action="store_true", help="Also render at 390x844.")
    ap.add_argument("--screenshot", action="store_true")
    ap.add_argument("--browser-path", default=None,
                    help="Chromium executable to use (default: auto-detect).")
    ap.add_argument("--proxy", default=None,
                    help="Proxy server (default: HTTPS_PROXY/HTTP_PROXY from the "
                         "env; pass 'none' to connect directly).")
    ap.add_argument("--ignore-https-errors", action="store_true",
                    help="Only for a sandbox whose TLS-inspecting proxy CA the browser "
                         "does not trust. Never use it to audit certificate validity.")
    args = ap.parse_args()

    workdir = os.path.abspath(args.workdir)
    os.makedirs(workdir, exist_ok=True)
    urls = list(args.urls)

    if args.from_manifest:
        with open(os.path.join(workdir, "manifest.json")) as f:
            manifest = json.load(f)
        order = ["homepage", "pricing", "features", "integrations", "faq",
                 "demo", "contact", "about", "auth", "privacy", "terms"]
        pages = [p for p in manifest["pages"] if p.get("status") == 200]
        pages.sort(key=lambda p: order.index(p.get("page_type"))
                   if p.get("page_type") in order else 99)
        for p in pages:
            if p["url"] not in urls:
                urls.append(p["url"])
        urls = urls[: args.limit]

    if not urls:
        sys.exit("No URLs. Pass --urls or --from-manifest.")

    views = ["desktop"] + (["mobile"] if args.mobile else [])
    results = []
    shots = os.path.join(workdir, "screenshots")
    if args.screenshot:
        os.makedirs(shots, exist_ok=True)

    with sync_playwright() as pw:
        exe = args.browser_path or find_chromium()
        launch = {"args": ["--no-sandbox", "--disable-dev-shm-usage"]}
        # Sandboxes route egress through an HTTP proxy the browser must be told
        # about explicitly; without it every navigation fails on connection reset.
        proxy_url = None if (args.proxy or "").lower() in ("none", "off") else (
            args.proxy or os.environ.get("HTTPS_PROXY")
            or os.environ.get("https_proxy") or os.environ.get("HTTP_PROXY")
            or os.environ.get("http_proxy"))
        if proxy_url:
            launch["proxy"] = {"server": proxy_url}
            no_proxy = os.environ.get("NO_PROXY") or os.environ.get("no_proxy")
            if no_proxy:
                launch["proxy"]["bypass"] = no_proxy
            print(f"Using proxy {proxy_url}", file=sys.stderr)
        try:
            browser = pw.chromium.launch(**launch)
        except Exception as first_error:
            if not exe:
                raise SystemExit(
                    f"Could not launch Chromium: {first_error}\n"
                    "Install it with 'python3 -m playwright install chromium' or "
                    "point --browser-path / AUDIT_CHROMIUM_PATH at an existing binary.")
            print(f"Default launch failed; using {exe}", file=sys.stderr)
            browser = pw.chromium.launch(executable_path=exe, **launch)
        for view in views:
            ctx = browser.new_context(
                ignore_https_errors=args.ignore_https_errors,
                viewport=VIEWPORTS[view],
                is_mobile=(view == "mobile"),
                has_touch=(view == "mobile"),
                user_agent=None if view == "desktop" else
                "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
                "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1",
            )
            for url in urls:
                page = ctx.new_page()
                print(f"[{view}] {url}", file=sys.stderr)
                r = audit_page(page, url, args.timeout, view)
                if args.screenshot and "error" not in r:
                    name = re.sub(r"[^A-Za-z0-9]+", "-", url)[:80] + f"-{view}.png"
                    try:
                        page.screenshot(path=os.path.join(shots, name), full_page=True)
                        r["screenshot"] = os.path.join(shots, name)
                    except Exception as e:
                        r["screenshot_error"] = str(e)
                text = r.pop("rendered_text", "")
                if text:
                    slug = re.sub(r"[^A-Za-z0-9]+", "-", url)[:80]
                    os.makedirs(os.path.join(workdir, "rendered"), exist_ok=True)
                    with open(os.path.join(workdir, "rendered",
                                           f"{slug}-{view}.txt"), "w") as f:
                        f.write(f"URL: {url}\nVIEWPORT: {view}\n{'='*70}\n{text}\n")
                results.append(r)
                page.close()
            ctx.close()
        browser.close()

    out = os.path.join(workdir, "render-report.json")
    with open(out, "w") as f:
        json.dump({"results": results}, f, indent=2)

    print("\nURL                                       VIEW     WORDS  ERRS  FAILED  OVERFLOW")
    for r in results:
        if r.get("error"):
            print(f"{r['url'][:40]:<40}  {r['viewport']:<7}  ERROR: {r['error'][:60]}")
            continue
        print(f"{r['url'][:40]:<40}  {r['viewport']:<7}  "
              f"{r.get('rendered_word_count', 0):>5}  "
              f"{len(r.get('console_errors', [])):>4}  "
              f"{len(r.get('failed_requests', [])):>6}  "
              f"{r.get('horizontal_overflow_px', 0):>8}")
    for r in results:
        notable = (r.get("console_errors") or r.get("page_errors")
                   or r.get("failed_requests") or r.get("error_responses")
                   or r.get("dead_ctas") or r.get("images_broken")
                   or (r.get("horizontal_overflow_px") or 0) > 0)
        if not notable:
            continue
        print(f"\n--- {r['url']} [{r['viewport']}] ---")
        for label, key in (("console error", "console_errors"),
                           ("uncaught page error", "page_errors"),
                           ("failed request", "failed_requests"),
                           ("4xx/5xx subresource", "error_responses"),
                           ("dead CTA (href empty/#/javascript:void)", "dead_ctas"),
                           ("broken image", "images_broken")):
            for item in (r.get(key) or [])[:8]:
                print(f"  {label}: {item if isinstance(item, str) else json.dumps(item)}")
        if (r.get("horizontal_overflow_px") or 0) > 0:
            print(f"  horizontal overflow: {r['horizontal_overflow_px']}px "
                  f"at {VIEWPORTS[r['viewport']]['width']}px wide")
    print(f"\nFull report: {out}")


if __name__ == "__main__":
    sys.exit(main())
