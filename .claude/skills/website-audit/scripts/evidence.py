#!/usr/bin/env python3
"""Pull quotable evidence out of a crawl so claims can be cross-checked
between pages, and run the mechanical SEO/metadata checks.

Stdlib only. Usage:
    python3 evidence.py ./audit-work [--max-per-group 12]

Writes evidence.json and evidence.md into the crawl directory. Everything
it prints is a verbatim quote with the URL it came from — it makes no
judgement. Deciding which of two conflicting statements is wrong is your
job, not the script's.
"""

import argparse
import json
import os
import re
import sys
from collections import Counter, defaultdict

# Claim families worth quoting. Each entry: (label, regex, why it matters)
CLAIM_PATTERNS = [
    ("roadmap-language",
     r"\b(coming soon|soon\b|in development|on our roadmap|roadmap|early access|"
     r"private beta|public beta|\bbeta\b|\balpha\b|waitlist|join the waitlist|"
     r"launching|will be available|planned|upcoming|preview)\b",
     "A feature described as live elsewhere but future here is a direct contradiction."),
    ("availability-now",
     r"\b(available now|now available|generally available|\bGA\b|out of beta|"
     r"fully supported|works with|natively integrates|seamlessly integrates|"
     r"one-click|instantly)\b",
     "Pair with roadmap-language on the same feature to find contradictions."),
    ("quantified-claim",
     r"(\b\d[\d,.]*\s*(%|percent|x\b|×)|\b\d[\d,.]*\+?\s*(customers|companies|users|"
     r"teams|businesses|brands|integrations|hours|minutes|days|countries|"
     r"downloads|installs|reviews|clients|organizations|orgs)\b|"
     r"\b(millions?|thousands?|hundreds?)\s+of\b)",
     "Numbers are the claims most likely to be stale, unsourced or contradicted."),
    ("superlative",
     r"\b(the (only|best|first|leading|fastest|#1|number one)|world'?s (best|first|"
     r"leading)|industry[- ]leading|market[- ]leading|unmatched|unrivalled|unrivaled|"
     r"revolutionary|cutting[- ]edge|state[- ]of[- ]the[- ]art|game[- ]changing)\b",
     "Unsupported superlatives are an advertising-standards and trust risk."),
    ("absolute-guarantee",
     r"\b(guarantee[ds]?|100%|always|never|zero (downtime|errors|risk)|"
     r"unlimited|forever free|free forever|risk[- ]free|no credit card|"
     r"cancel anytime|money[- ]back|refund)\b",
     "Absolutes must match the Terms and the billing reality."),
    ("pricing-statement",
     r"([$€£₹]\s?\d[\d,.]*|\b\d+\s?(usd|eur|gbp|inr)\b|\bper (user|seat|month|year|"
     r"employee)\b|\b(free|freemium|trial|starter|basic|pro|plus|premium|business|"
     r"growth|scale|enterprise|custom pricing|contact sales|talk to sales)\b)",
     "Compare plan names, prices and inclusions across Home / Pricing / FAQ."),
    ("flexibility-claim",
     r"\b(flexible (plans?|pricing)|plans? (that|to) (fit|suit|scale)|choose (a|your) plan|"
     r"tailored (plans?|pricing)|scales? with (you|your team)|pay as you go|"
     r"pricing options|any (size|budget))\b",
     "Check this against how many plans actually exist on the pricing page."),
    ("compliance-claim",
     r"\b(GDPR|CCPA|HIPAA|SOC ?2|SOC ?II|ISO ?27001|PCI[- ]?DSS|DPA|"
     r"data processing agreement|sub-?processors?|right to be forgotten|"
     r"data residency|end[- ]to[- ]end encrypt|encrypted at rest|"
     r"bank[- ]grade|military[- ]grade|penetration test|audited)\b",
     "Compliance and security wording must be backed by an artefact and match the policy pages."),
    ("trust-social-proof",
     r"\b(testimonial|trusted by|loved by|rated|rating|stars?|reviews?|G2|Capterra|"
     r"Trustpilot|Product Hunt|case stud|success story|award|certified|"
     r"as seen (in|on)|featured in)\b",
     "Every rating or logo claim needs a verifiable source."),
    ("integration-language",
     r"\b(integrat\w+|connect(s|ed|or|ors)? (with|to)|sync(s|ed|ing)? with|"
     r"works with|API|webhook|Zapier|Make\.com|Slack|Salesforce|HubSpot|Shopify|"
     r"QuickBooks|Xero|Stripe|Zoom|Teams|Google (Sheets|Drive|Workspace|Calendar)|"
     r"Outlook|Jira|Notion|Airtable|Zendesk|Intercom|WhatsApp|Twilio|SAP|Oracle|"
     r"NetSuite|Tally|Razorpay|Zoho|Marketplace|app store)\b",
     "Build the integration matrix from these, then verify each one has a real destination."),
    ("support-promise",
     r"\b(24/?7|24x7|round[- ]the[- ]clock|dedicated (account |success )?manager|"
     r"response time|SLA|uptime|onboarding|free (setup|migration|training)|"
     r"live chat|phone support|email support)\b",
     "Support promises are commitments; check they are consistent and staffed."),
    ("target-customer",
     r"\b(for (SMBs?|SMEs?|enterprises?|startups?|agencies|teams|founders|"
     r"marketers|developers|HR|finance|sales)|built for|designed for|ideal for|"
     r"whether you'?re)\b",
     "Conflicting audience statements blur positioning and hurt conversion."),
]

# Words whose casing tends to drift across a marketing site.
CASING_WATCH = re.compile(
    r"\b(e[- ]?mail|web[- ]?site|sign ?up|sign ?in|log ?in|on[- ]?board(ing)?|"
    r"real[- ]?time|start[- ]?up|SaaS|saas|Saas|A\.?I\.?|ai|API|api|Api|"
    r"data ?base|work ?flow|dash ?board|multi[- ]?tenant|no[- ]?code|"
    r"low[- ]?code|self[- ]?serve|end[- ]?user)\b")

SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+|\n")

# Command lines, code and identifiers trip the punctuation and spacing rules,
# so they are excluded from copy-defect scanning (claims still scan everything).
CODEISH = re.compile(
    r"(^\s*[$#>]\s|--[a-z]|\b(npm|npx|pip|winget|brew|apt|yum|curl|wget|sudo|git|"
    r"docker|export|cd|sh|bash|zsh)\b|[{}<>|]|::|=>|\w+\(\)|/[a-z]+/|\\|"
    r"\w+\.(js|ts|py|json|yaml|yml|sh|md|env)\b|^[A-Za-z0-9_.-]+$)")

# Common misspellings and mechanical copy defects. Deliberately small and
# high-confidence — a spell checker's long tail creates noise, not findings.
# (label, pattern, why, regex flags). Case matters for some rules and must
# be ignored by others — a single shared flag silently drops "Recieve".
COPY_DEFECTS = [
    ("missing-space-after-punctuation", r"[a-z]{2}[.,;:!?][A-Z][a-z]{2}",
     "Sentence run-together, e.g. 'features.Our team'", 0),
    ("double-space", r"\S {2,}\S", "Two or more spaces mid-sentence", 0),
    ("space-before-punctuation", r"\s+[,.;:!?](\s|$)", "Space before punctuation", 0),
    ("repeated-word", r"\b(\w{3,})\s+\1\b", "Doubled word, e.g. 'the the'", re.I),
    ("straight-and-curly-quotes", r"[‘’“”].*['\"]|['\"].*[‘’“”]",
     "Mixed straight and curly quotation marks", 0),
    ("placeholder-copy", r"\b(lorem ipsum|dolor sit amet|your (company|product) name|"
     r"insert (text|name|logo)|TBD|TBA|\[[A-Za-z][A-Za-z ]{2,28}\])\b",
     "Template or placeholder text left in production", re.I),
    ("common-misspelling",
     r"\b(recieve|seperate|occured|occuring|accomodat\w*|definately|"
     r"neccessary|neccesary|sucessful\w*|managment|enviroment|"
     r"buisness|calender|comitted|garantee\w*|independant|maintainance|"
     r"priviledge\w*|reccommend\w*|refered|responsibilty|sieze|"
     r"supercede|teh|thier|tommorow|untill|wich|writeing|loose track|"
     r"it's own|your welcome|alot|everyday use of)\b",
     "Misspelling", re.I),
    ("currency-format-drift", r"[$€£₹]\s\d|\d\s?[$€£₹]",
     "Inconsistent currency spacing", 0),
]


def load_pages(workdir):
    with open(os.path.join(workdir, "manifest.json")) as f:
        manifest = json.load(f)
    pages = []
    for rec in manifest["pages"]:
        slug = rec.get("slug")
        text = ""
        if slug:
            path = os.path.join(workdir, "text", slug + ".txt")
            if os.path.exists(path):
                with open(path) as f:
                    text = f.read().split("=" * 70, 1)[-1]
        rec["_text"] = text
        pages.append(rec)
    return manifest, pages


def sentences(text):
    for raw in SENTENCE_SPLIT.split(text):
        s = re.sub(r"\s+", " ", raw).strip()
        if 3 <= len(s) <= 400:
            yield s


def seo_checks(pages):
    """Objective metadata problems. No judgement calls."""
    html = [p for p in pages if p.get("status") == 200 and p.get("title") is not None]
    issues = []
    titles, descs = defaultdict(list), defaultdict(list)

    for p in html:
        url, t = p["url"], (p.get("title") or "").strip()
        d = (p.get("meta_description") or "").strip()
        h1s = p.get("h1") or []
        if not t:
            issues.append(("missing-title", url, "Page has no <title>"))
        else:
            titles[t.lower()].append(url)
            if len(t) > 65:
                issues.append(("long-title", url, f"{len(t)} chars — truncated in SERPs: {t!r}"))
            elif len(t) < 15:
                issues.append(("short-title", url, f"{len(t)} chars: {t!r}"))
        if not d:
            issues.append(("missing-meta-description", url, "No meta description"))
        else:
            descs[d.lower()].append(url)
            if len(d) > 165:
                issues.append(("long-meta-description", url, f"{len(d)} chars — truncated"))
            elif len(d) < 50:
                issues.append(("short-meta-description", url, f"{len(d)} chars: {d!r}"))
        if not h1s:
            issues.append(("missing-h1", url, "No H1 on the page"))
        elif len(h1s) > 1:
            issues.append(("multiple-h1", url, f"{len(h1s)} H1s: {h1s[:4]}"))
        if not p.get("canonical"):
            issues.append(("missing-canonical", url, "No canonical tag"))
        elif p.get("canonical_abs") and p["canonical_abs"].rstrip("/") != \
                (p.get("final_url") or url).rstrip("/").split("?")[0]:
            issues.append(("canonical-mismatch", url,
                           f"canonical -> {p['canonical_abs']}"))
        robots_meta = (p.get("meta_robots") or "").lower()
        if "noindex" in robots_meta:
            issues.append(("noindex", url, f"meta robots: {p['meta_robots']}"))
        xrobots = (p.get("headers_of_interest") or {}).get("x-robots-tag", "")
        if "noindex" in (xrobots or "").lower():
            issues.append(("noindex-header", url, f"X-Robots-Tag: {xrobots}"))
        og = p.get("og") or {}
        missing_og = [k for k in ("og:title", "og:description", "og:image") if not og.get(k)]
        if missing_og:
            issues.append(("incomplete-open-graph", url,
                           f"missing {', '.join(missing_og)} — poor link previews"))
        if not p.get("has_jsonld"):
            issues.append(("no-structured-data", url, "No JSON-LD schema"))
        missing_alt = p.get("images_missing_alt") or []
        if missing_alt:
            issues.append(("images-missing-alt", url,
                           f"{len(missing_alt)} of {p.get('images_total', 0)} images: "
                           f"{missing_alt[:3]}"))
        if p.get("word_count", 0) < 120:
            issues.append(("thin-content", url, f"{p.get('word_count')} words of visible text"))
        hs = [h["level"] for h in p.get("headings", [])]
        for a, b in zip(hs, hs[1:]):
            if b - a > 1:
                issues.append(("heading-level-skip", url, f"H{a} followed by H{b}"))
                break
        if not p.get("lang"):
            issues.append(("missing-lang", url, "<html> has no lang attribute"))

    for t, urls in titles.items():
        if len(urls) > 1:
            issues.append(("duplicate-title", " | ".join(urls[:5]),
                           f"{len(urls)} pages share the title {t[:80]!r}"))
    for d, urls in descs.items():
        if len(urls) > 1:
            issues.append(("duplicate-meta-description", " | ".join(urls[:5]),
                           f"{len(urls)} pages share the same description"))
    return issues


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("workdir")
    ap.add_argument("--max-per-group", type=int, default=12)
    args = ap.parse_args()
    workdir = os.path.abspath(args.workdir)
    manifest, pages = load_pages(workdir)
    live = [p for p in pages if p.get("_text")]

    # --- claim families -------------------------------------------
    claims = defaultdict(list)
    for label, pattern, why in CLAIM_PATTERNS:
        rx = re.compile(pattern, re.I)
        for p in live:
            for s in sentences(p["_text"]):
                m = rx.search(s)
                if m:
                    claims[label].append({
                        "quote": s, "match": m.group(0),
                        "url": p["url"], "page_type": p.get("page_type"),
                    })

    # --- copy defects ---------------------------------------------
    defects = defaultdict(list)
    for label, pattern, why, flags in COPY_DEFECTS:
        rx = re.compile(pattern, flags)
        for p in live:
            for s in sentences(p["_text"]):
                if CODEISH.search(s):
                    continue
                m = rx.search(s)
                if m:
                    defects[label].append({
                        "quote": s, "match": m.group(0), "url": p["url"]})

    # --- terminology / casing drift -------------------------------
    variants = defaultdict(Counter)
    where = defaultdict(set)
    for p in live:
        for m in CASING_WATCH.finditer(p["_text"]):
            token = m.group(0)
            variants[token.lower().replace("-", "").replace(" ", "")][token] += 1
            where[token.lower().replace("-", "").replace(" ", "")].add(p["url"])
    casing = {k: {"variants": dict(v), "pages": sorted(where[k])[:8]}
              for k, v in variants.items() if len(v) > 1}

    # --- copy duplicated across pages -----------------------------
    blocks = defaultdict(set)
    for p in live:
        for s in sentences(p["_text"]):
            if len(s) > 60:
                blocks[s].add(p["url"])
    # Nav and footer text legitimately repeats site-wide; body copy that
    # appears on a handful of pages is the duplication worth reporting.
    total = max(len(live), 1)
    boilerplate_cutoff = total + 1 if total < 5 else max(3, int(total * 0.8))
    duplicated = [{"quote": s, "pages": sorted(u)}
                  for s, u in blocks.items()
                  if 2 <= len(u) < boilerplate_cutoff]
    duplicated.sort(key=lambda d: -len(d["pages"]))

    # --- CTA inventory --------------------------------------------
    ctas = Counter()
    cta_pages = defaultdict(set)
    cta_rx = re.compile(
        r"^(get|start|try|book|request|schedule|sign|log|contact|talk|see|watch|"
        r"download|join|buy|subscribe|learn|explore|discover|claim|create)\b", re.I)
    for p in pages:
        for link in (p.get("links") or {}).get("internal", []) + \
                    (p.get("links") or {}).get("external", []):
            text = (link.get("text") or "").strip()
            if text and len(text) < 40 and cta_rx.match(text):
                ctas[text] += 1
                cta_pages[text].add(p["url"])

    seo = seo_checks(pages)
    seo_grouped = defaultdict(list)
    for kind, url, detail in seo:
        seo_grouped[kind].append({"url": url, "detail": detail})

    out = {
        "workdir": workdir,
        "start_url": manifest.get("start_url"),
        "pages_with_text": len(live),
        "claims": {k: v for k, v in claims.items()},
        "copy_defects": {k: v for k, v in defects.items()},
        "casing_variants": casing,
        "duplicated_copy": duplicated[:60],
        "cta_labels": [{"label": c, "count": n, "pages": sorted(cta_pages[c])[:6]}
                       for c, n in ctas.most_common(60)],
        "seo": {k: v for k, v in seo_grouped.items()},
    }
    with open(os.path.join(workdir, "evidence.json"), "w") as f:
        json.dump(out, f, indent=2)

    # --- readable digest ------------------------------------------
    lines = [f"# Evidence digest — {manifest.get('start_url')}", "",
             f"{len(live)} pages with extracted text. Every line below is a verbatim",
             "quote plus its source URL. Nothing here is a finding yet — cross-check",
             "quotes against each other before you write anything down.", ""]

    lines.append("## Claim families\n")
    why_by_label = {label: why for label, _, why in CLAIM_PATTERNS}
    for label, _, _ in CLAIM_PATTERNS:
        rows = claims.get(label, [])
        if not rows:
            continue
        lines.append(f"### {label} ({len(rows)} hits)")
        lines.append(f"_{why_by_label[label]}_\n")
        by_page = defaultdict(list)
        for r in rows:
            by_page[r["url"]].append(r)
        for url, rs in list(by_page.items())[: args.max_per_group]:
            lines.append(f"- **{url}**")
            for r in rs[:6]:
                lines.append(f"  - [{r['match']}] \"{r['quote']}\"")
        if len(by_page) > args.max_per_group:
            lines.append(f"  …{len(by_page)-args.max_per_group} more pages in evidence.json")
        lines.append("")

    if defects:
        lines.append("## Mechanical copy defects (verify each — regexes overtrigger)\n")
        for label, _, why, _flags in COPY_DEFECTS:
            rows = defects.get(label, [])
            if not rows:
                continue
            lines.append(f"### {label} ({len(rows)}) — {why}")
            for r in rows[: args.max_per_group]:
                lines.append(f"- `{r['match']}` in \"{r['quote'][:160]}\"\n  {r['url']}")
            lines.append("")

    if casing:
        lines.append("## Terminology / capitalisation drift\n")
        for key, data in sorted(casing.items()):
            forms = ", ".join(f"{k!r}×{v}" for k, v in data["variants"].items())
            lines.append(f"- {forms}\n  pages: {', '.join(data['pages'][:4])}")
        lines.append("")

    if duplicated:
        lines.append("## Body copy repeated across pages (site-wide boilerplate excluded)\n")
        for d in duplicated[:15]:
            lines.append(f"- ({len(d['pages'])} pages) \"{d['quote'][:170]}\"")
            lines.append(f"  {', '.join(d['pages'][:4])}")
        lines.append("")

    if out["cta_labels"]:
        lines.append("## CTA label inventory (look for the same action worded differently)\n")
        for c in out["cta_labels"][:40]:
            lines.append(f"- \"{c['label']}\" ×{c['count']}  ({c['pages'][0]}…)")
        lines.append("")

    lines.append("## Mechanical SEO / metadata issues\n")
    for kind in sorted(seo_grouped):
        rows = seo_grouped[kind]
        lines.append(f"### {kind} ({len(rows)})")
        for r in rows[: args.max_per_group]:
            lines.append(f"- {r['url']}\n  {r['detail']}")
        if len(rows) > args.max_per_group:
            lines.append(f"  …{len(rows)-args.max_per_group} more in evidence.json")
        lines.append("")

    digest = os.path.join(workdir, "evidence.md")
    with open(digest, "w") as f:
        f.write("\n".join(lines) + "\n")

    print(f"Claim families: " + ", ".join(f"{k}={len(v)}" for k, v in claims.items()))
    print(f"Copy defect candidates: {sum(len(v) for v in defects.values())}")
    print(f"Casing drift groups: {len(casing)}  "
          f"Duplicated blocks: {len(duplicated)}  CTA labels: {len(out['cta_labels'])}")
    print(f"SEO issue types: " + ", ".join(f"{k}={len(v)}" for k, v in seo_grouped.items()))
    print(f"\nDigest: {digest}\nRaw: {os.path.join(workdir, 'evidence.json')}")


if __name__ == "__main__":
    sys.exit(main())
