#!/usr/bin/env python3
"""Check every link found by crawl.py: status codes, redirect chains, and
patterns that suggest an unfinished or wrong destination.

Stdlib only. Usage:
    python3 linkcheck.py ./audit-work/manifest.json [--workers 8]

Writes link-report.json next to the manifest and prints broken links,
redirects and suspicious links grouped by the page they appear on.
"""

import argparse
import json
import os
import re
import ssl
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

DEFAULT_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36 ClaudeCode-WebsiteAudit/1.0"
)

SOCIAL_HOSTS = {
    "facebook.com", "www.facebook.com", "twitter.com", "www.twitter.com", "x.com",
    "www.x.com", "linkedin.com", "www.linkedin.com", "instagram.com",
    "www.instagram.com", "youtube.com", "www.youtube.com", "tiktok.com",
    "www.tiktok.com", "github.com", "www.github.com", "medium.com",
    "pinterest.com", "www.pinterest.com", "reddit.com", "www.reddit.com",
    "threads.net", "www.threads.net", "bsky.app", "discord.gg", "discord.com",
}
# A social link that points at the network's own front door, not a profile.
GENERIC_SOCIAL = re.compile(
    r"^/?$|^/(home|feed|explore|login|signup|share|intent|sharer|company|"
    r"in|profile|user|channel|watch|dashboard)/?$",
    re.I,
)
BOOKING_HOSTS = re.compile(
    r"calendly\.com|hubspot\.com|meetings\.hubspot|savvycal|cal\.com|chilipiper|"
    r"youcanbook\.me|calendar\.google|zcal\.co|tidycal|\bbookings?\.", re.I)
MARKETPLACE_HOSTS = re.compile(
    r"apps\.shopify\.com|marketplace\.atlassian|chrome\.google\.com/webstore|"
    r"chromewebstore\.google\.com|workspace\.google\.com/marketplace|"
    r"appsource\.microsoft|apps\.apple\.com|play\.google\.com|"
    r"appexchange\.salesforce|marketplace\.zoom|slack\.com/apps|"
    r"wordpress\.org/plugins|hubspot\.com/ecosystem|marketplace\.", re.I)
STALE_PARAMS = re.compile(r"[?&](utm_[a-z]+|gclid|fbclid|msclkid|mc_cid|_hs[a-z]*)=", re.I)
PLACEHOLDER = re.compile(
    r"^#$|example\.(com|org|net)|yourdomain|your-?site\b|yoursite|lorem|ipsum|"
    r"placeholder|insert-?link|localhost|127\.0\.0\.1|javascript:\s*void|"
    r"TODO|FIXME|dummy-|test123", re.I)
# A checker that reports a live page as broken destroys the report's
# credibility, so bot challenges and network-policy denials get their own
# bucket instead of being called broken.
BOT_WALL_HEADERS = ("cf-mitigated", "x-datadome", "x-akamai-", "x-px-", "x-iinfo")
BOT_WALL_SERVERS = re.compile(r"cloudflare|akamai|datadome|perimeterx|imperva|incapsula", re.I)
NETWORK_DENIED = re.compile(
    r"Tunnel connection failed|CONNECT|ProxyError|proxy|"
    r"Name or service not known|nodename nor servname", re.I)
TRANSIENT = re.compile(r"timed out|timeout|Connection reset|RemoteDisconnected|"
                       r"IncompleteRead|BadStatusLine|ConnectionResetError", re.I)

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")
ROLE_EMAIL = re.compile(r"^(info|no-?reply|donotreply|admin|test|example|your)@", re.I)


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

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a, **k):
            return None

    opener = urllib.request.build_opener(
        urllib.request.HTTPSHandler(context=ctx),
        NoRedirect(),
        urllib.request.ProxyHandler(urllib.request.getproxies()),
    )
    opener.addheaders = [("User-Agent", ua), ("Accept", "*/*"),
                         ("Accept-Language", "en-US,en;q=0.9")]
    return opener


def one_request(opener, url, method, timeout):
    req = urllib.request.Request(url, method=method)
    try:
        with opener.open(req, timeout=timeout) as r:
            return r.status, dict(r.headers), None
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers or {}), None
    except Exception as e:
        return None, {}, f"{type(e).__name__}: {e}"


def wall_type(status, headers, error):
    """Why a URL could not be verified, or None if the result is trustworthy."""
    if error and NETWORK_DENIED.search(error):
        return "network-policy"
    if status in (403, 429, 503):
        hl = {k.lower(): (v or "") for k, v in (headers or {}).items()}
        if any(h in hl for h in BOT_WALL_HEADERS):
            return "bot-protection"
        if BOT_WALL_SERVERS.search(hl.get("server", "")):
            return "bot-protection"
        if status == 429:
            return "rate-limited"
    return None


def check_url(opener, url, timeout, max_hops=8):
    """Follow redirects manually so every hop is recorded."""
    chain, current, method = [], url, "HEAD"
    for _ in range(max_hops):
        status, headers, err = one_request(opener, current, method, timeout)
        # Many servers reject HEAD; retry once with GET before believing it.
        if method == "HEAD" and (err or status in (403, 405, 400, 501)):
            status, headers, err = one_request(opener, current, "GET", timeout)
            method = "GET"
        # One retry for a transient network hiccup before calling it broken.
        if err and TRANSIENT.search(err):
            time.sleep(1.0)
            status, headers, err = one_request(opener, current, "GET", timeout)
        if err:
            return {"final_url": current, "status": None, "error": err,
                    "chain": chain, "content_type": None,
                    "wall": wall_type(None, headers, err)}
        if status in (301, 302, 303, 307, 308):
            loc = headers.get("Location") or headers.get("location")
            if not loc:
                return {"final_url": current, "status": status,
                        "error": "redirect without Location header",
                        "chain": chain, "content_type": None, "wall": None}
            nxt = urllib.parse.urljoin(current, loc)
            chain.append({"from": current, "status": status, "to": nxt})
            if nxt == current:
                return {"final_url": current, "status": status,
                        "error": "redirect loop", "chain": chain,
                        "content_type": None, "wall": None}
            current, method = nxt, "HEAD"
            continue
        return {"final_url": current, "status": status, "error": None,
                "chain": chain,
                "content_type": (headers.get("Content-Type")
                                 or headers.get("content-type")),
                "wall": wall_type(status, headers, None),
                "server": (headers.get("Server") or headers.get("server"))}
    return {"final_url": current, "status": None, "error": "too many redirects",
            "chain": chain, "content_type": None, "wall": None}


def classify_link(href, abs_url, site_host):
    """Non-network observations about a link."""
    flags = []
    low = (href or "").strip().lower()
    if PLACEHOLDER.search(href or ""):
        flags.append("placeholder-or-unfinished URL")
    if low.startswith("mailto:"):
        addr = href[7:].split("?")[0].strip()
        if not EMAIL_RE.match(addr):
            flags.append(f"malformed email address: {addr!r}")
        elif ROLE_EMAIL.match(addr):
            flags.append("generic role address — confirm it is monitored")
        dom = addr.split("@")[-1].lower() if "@" in addr else ""
        apex = site_host[4:] if site_host.startswith("www.") else site_host
        if dom and apex and not dom.endswith(apex) and dom not in ("gmail.com",):
            flags.append(f"email domain {dom} differs from site domain {apex}")
        elif dom in ("gmail.com", "yahoo.com", "hotmail.com", "outlook.com"):
            flags.append("free consumer email on a B2B site")
        return "mailto", flags
    if low.startswith("tel:"):
        digits = re.sub(r"[^\d+]", "", href[4:])
        if len(re.sub(r"\D", "", digits)) < 7:
            flags.append(f"phone number too short to dial: {href!r}")
        if not digits.startswith("+"):
            flags.append("no country code (+…) — breaks international dialling")
        if re.search(r"(\d)\1{6,}|1234567|0000000", digits):
            flags.append("looks like a placeholder number")
        return "tel", flags
    if low.startswith("#"):
        return "anchor", flags
    if low.startswith("javascript:"):
        flags.append("javascript: href — not crawlable, may not work without JS")
        return "javascript", flags
    if not abs_url:
        return "other", flags

    parsed = urllib.parse.urlparse(abs_url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme == "http":
        flags.append("insecure http:// link")
    kind = "internal" if host.endswith(
        site_host[4:] if site_host.startswith("www.") else site_host) else "external"
    # Campaign params on outbound links are usually deliberate; on the site's
    # own internal navigation they are almost always copy-pasted by mistake.
    if kind == "internal" and STALE_PARAMS.search(abs_url):
        flags.append("internal link carries campaign params (utm_, gclid…) — "
                     "usually copy-paste residue that pollutes analytics")
    if host in SOCIAL_HOSTS:
        kind = "social"
        if GENERIC_SOCIAL.match(parsed.path or "/"):
            flags.append("generic social URL — does not point at a company profile")
    if BOOKING_HOSTS.search(abs_url):
        kind = "booking"
    if MARKETPLACE_HOSTS.search(abs_url):
        kind = "marketplace"
    return kind, flags


def main():
    ap = argparse.ArgumentParser(description="Check all links from a crawl manifest.")
    ap.add_argument("manifest")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--timeout", type=float, default=20)
    ap.add_argument("--user-agent", default=DEFAULT_UA)
    ap.add_argument("--max-links", type=int, default=1500)
    ap.add_argument("--insecure", action="store_true")
    ap.add_argument("--skip-external", action="store_true")
    args = ap.parse_args()

    with open(args.manifest) as f:
        manifest = json.load(f)
    site_host = manifest["root_host"].lower()

    # --- gather unique links with their source pages ------------------
    links = {}
    for page in manifest["pages"]:
        src = page["url"]
        groups = page.get("links") or {}
        for group in ("internal", "external", "mailto", "tel", "other"):
            for link in groups.get(group, []):
                href = link.get("href")
                if href is None:
                    continue
                abs_url = link.get("abs")
                key = abs_url or href
                rec = links.setdefault(key, {
                    "href": href, "abs": abs_url, "sources": [], "anchors": set(),
                })
                if src not in rec["sources"]:
                    rec["sources"].append(src)
                if link.get("text"):
                    rec["anchors"].add(link["text"][:120])
        # canonical / og:url / form actions are destinations too
        for extra, label in ((page.get("canonical_abs"), "canonical"),
                             ((page.get("og") or {}).get("og:url"), "og:url")):
            if extra:
                rec = links.setdefault(extra, {"href": extra, "abs": extra,
                                               "sources": [], "anchors": set()})
                if f"{src} [{label}]" not in rec["sources"]:
                    rec["sources"].append(f"{src} [{label}]")

    for rec in links.values():
        rec["anchors"] = sorted(rec["anchors"])[:5]

    # --- static classification ---------------------------------------
    for key, rec in links.items():
        rec["kind"], rec["flags"] = classify_link(rec["href"], rec["abs"], site_host)

    checkable = [
        k for k, r in links.items()
        if r["abs"] and r["kind"] in ("internal", "external", "social",
                                      "booking", "marketplace")
        and not (args.skip_external and r["kind"] != "internal")
    ][: args.max_links]

    opener = build_opener(args.user_agent, args.insecure)
    lock, done = threading.Lock(), [0]

    def work(key):
        result = check_url(opener, links[key]["abs"], args.timeout)
        with lock:
            links[key].update(result)
            done[0] += 1
            if done[0] % 25 == 0:
                print(f"  checked {done[0]}/{len(checkable)}…", file=sys.stderr)

    print(f"Checking {len(checkable)} unique URLs "
          f"({len(links)} links total) with {args.workers} workers…")
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        list(pool.map(work, checkable))

    # --- post-check flags --------------------------------------------
    broken, redirected, suspicious, unchecked, blocked = [], [], [], [], []
    for key, rec in links.items():
        entry = {
            "url": rec["abs"] or rec["href"], "href": rec["href"],
            "kind": rec["kind"], "anchor_text": rec["anchors"],
            "found_on": rec["sources"][:8], "found_on_count": len(rec["sources"]),
            "status": rec.get("status"), "error": rec.get("error"),
            "final_url": rec.get("final_url"), "redirects": rec.get("chain") or [],
            "wall": rec.get("wall"), "flags": list(rec["flags"]),
        }
        if key not in checkable:
            if rec["kind"] in ("mailto", "tel", "javascript", "anchor", "other"):
                if rec["flags"]:
                    suspicious.append(entry)
            else:
                entry["flags"].append("not checked (limit or --skip-external)")
                unchecked.append(entry)
            continue
        status = rec.get("status")
        if rec.get("wall"):
            entry["flags"].append(
                {"network-policy": "NOT a site defect: this sandbox's network policy "
                                   "refused the connection — verify from a normal network",
                 "bot-protection": "NOT necessarily a site defect: destination served a "
                                   "bot challenge (403/503 behind a WAF) — verify in a browser",
                 "rate-limited": "rate-limited (429) during the check — re-check later"}
                [rec["wall"]])
            blocked.append(entry)
        elif rec.get("error") or (status and status >= 400):
            broken.append(entry)
        elif entry["redirects"]:
            hops = len(entry["redirects"])
            if hops > 1:
                entry["flags"].append(f"redirect chain of {hops} hops")
            if rec["kind"] == "internal":
                entry["flags"].append("internal link redirects — link the final URL")
            redirected.append(entry)
        elif entry["flags"]:
            suspicious.append(entry)

    report = {
        "manifest": os.path.abspath(args.manifest),
        "checked_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "totals": {
            "unique_links": len(links), "checked": len(checkable),
            "broken": len(broken), "redirected": len(redirected),
            "suspicious": len(suspicious), "unchecked": len(unchecked),
            "blocked_unverifiable": len(blocked),
        },
        "broken": sorted(broken, key=lambda e: -e["found_on_count"]),
        "blocked_unverifiable": blocked,
        "redirected": redirected,
        "suspicious": suspicious,
        "unchecked": unchecked,
        "all_links": [
            {"url": r["abs"] or r["href"], "kind": r["kind"],
             "status": r.get("status"), "error": r.get("error"),
             "wall": r.get("wall"),
             "checked": (r["abs"] or r["href"]) in set(checkable),
             "flags": r["flags"], "found_on_count": len(r["sources"])}
            for r in links.values()
        ],
    }
    out = os.path.join(os.path.dirname(os.path.abspath(args.manifest)),
                       "link-report.json")
    with open(out, "w") as f:
        json.dump(report, f, indent=2)

    # --- console summary ---------------------------------------------
    t = report["totals"]
    print(f"\n{t['unique_links']} unique links | {t['checked']} checked | "
          f"{t['broken']} broken | {t['redirected']} redirecting | "
          f"{t['suspicious']} suspicious | "
          f"{t['blocked_unverifiable']} blocked/unverifiable | "
          f"{t['unchecked']} unchecked")

    def show(title, items, limit=40):
        if not items:
            return
        print(f"\n=== {title} ({len(items)}) ===")
        for e in items[:limit]:
            if e["status"] is None and not e["error"]:
                state = "not network-checked"
            else:
                state = e["error"] or f"HTTP {e['status']}"
            print(f"- [{e['kind']}] {e['url']}\n    {state}"
                  + (f" -> {e['final_url']}" if e.get("final_url")
                     and e["final_url"] != e["url"] else ""))
            if e["anchor_text"]:
                print(f"    anchor: {' | '.join(e['anchor_text'])}")
            if e["flags"]:
                print(f"    flags: {'; '.join(e['flags'])}")
            print(f"    on: {', '.join(e['found_on'][:4])}"
                  + (f" (+{e['found_on_count']-4} more)"
                     if e["found_on_count"] > 4 else ""))
        if len(items) > limit:
            print(f"  …{len(items)-limit} more in link-report.json")

    show("BROKEN — report these", report["broken"])
    show("BLOCKED / UNVERIFIABLE — do NOT report as broken without a browser check",
         report["blocked_unverifiable"], limit=25)
    show("SUSPICIOUS", report["suspicious"])
    show("REDIRECTS", report["redirected"], limit=25)
    for kind, label in (("booking", "BOOKING / DEMO LINKS"),
                        ("marketplace", "APP MARKETPLACE LINKS"),
                        ("social", "SOCIAL LINKS")):
        rows = [e for e in report["all_links"] if e["kind"] == kind]
        if rows:
            print(f"\n=== {label} (verify destination by hand) ===")
            for e in rows[:20]:
                state = ("not checked" if not e["checked"]
                         else e["wall"] or e["error"] or f"HTTP {e['status']}")
                print(f"- {e['url']}  [{state}]"
                      + (f"  flags: {'; '.join(e['flags'])}" if e["flags"] else ""))
    print(f"\nFull report: {out}")


if __name__ == "__main__":
    sys.exit(main())
