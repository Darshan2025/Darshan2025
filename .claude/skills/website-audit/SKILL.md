---
name: website-audit
description: Deep B2B SaaS website audit from a URL, covering product claims, pricing, integrations, trust and social proof, links/QA, copy, content strategy, legal, UX, SEO, technical QA and conversion. Use when asked to audit, review, critique or QA a website, marketing site or landing page; to find broken links, misleading or contradictory claims, SEO problems or conversion blockers; or to produce a website audit report for a founder, CEO or product owner.
---

# Website Audit

Audit a website the way a senior product owner, UX reviewer, B2B SaaS marketer,
SEO specialist, QA engineer and conversion copywriter would if they reviewed it
together — and hand back one evidence-backed, severity-ranked report a founder
can act on without checking your work.

## The rule that matters most

**Every issue must be traceable to something you actually observed on the site.**

A generic best-practice list is worthless and actively damages trust in the
report. So:

- Quote the evidence verbatim — the exact sentence, tag, URL or status code.
- Never assume a feature is live because marketing copy says so. Copy is a
  claim, not proof.
- Never call a link broken because a checker could not reach it. Bot walls,
  rate limits and sandbox network policy all masquerade as 404s.
- When you cannot confirm something, write **Needs verification** and say
  exactly what would settle it and who can settle it.
- Report zero issues in a category if you found zero. An empty category is a
  finding; a padded one is a lie.

`references/false-positives.md` catalogues the traps that most often produce
confident-sounding nonsense. Read it before writing findings.

## Inputs

Required: the site URL.

Ask up-front **only** if the answer changes the work, and ask everything in one
round:

- Scope limits (subdomains, locales, an app subdomain that needs login).
- Anything already known to be broken or mid-migration.
- The audience for the report, if it might not be the founder/CEO.

Otherwise proceed with sensible defaults and state your assumptions in the
report. Never ask for credentials; audit gated pages from the outside and mark
them as unverifiable.

## Workflow

Do not skip to writing findings. Each phase feeds the next, and the
cross-page pass in Phase 5 produces the highest-value issues in the report.

### Phase 0 — Set up

Create a working directory outside the user's project (use the session
scratchpad if one is configured) and keep every artefact there. Scripts live in
`scripts/` next to this file — they are stdlib-only Python 3, no install step.

### Phase 1 — Discover and crawl

```bash
python3 scripts/crawl.py https://SITE --out WORKDIR --max-pages 60
```

It reads robots.txt and every sitemap, then crawls in priority order so
pricing, features, integrations, FAQ, contact, legal and auth pages are reached
before a 2,000-URL blog sitemap eats the budget. Useful flags:

- `--max-per-type 6` caps blog/docs/misc pages (0 disables the cap).
- `--exclude '/(de|fr|es)/'` skips locale duplicates.
- `--max-pages`, `--max-depth`, `--delay` tune reach and politeness.
- `--ignore-robots` only if the site owner has asked you to crawl blocked paths.

Outputs: `manifest.json` (SEO tags, headings, links, forms, scripts, per page),
`pages/*.html`, `text/*.txt` (visible text, for reading), plus `robots.txt` and
`sitemap-urls.txt`.

### Phase 2 — Check coverage before auditing

Open `manifest.json` and confirm you reached every page type the audit needs:
homepage, features, product/solution, pricing, FAQ, contact, resources, blog,
knowledge base, privacy, terms, about, and login/signup/demo. If a type is
missing, look for it in `sitemap-urls.txt` and the homepage nav, then re-crawl
with a higher `--max-pages` or a direct URL. If it genuinely does not exist,
that absence is itself a finding (no pricing page, no privacy policy).

**If pages come back with very low `word_count` but many scripts, the site is
client-rendered and the static crawl is not evidence.** Switch to Phase 3's
browser step before judging any copy.

### Phase 3 — Mechanical checks

```bash
python3 scripts/linkcheck.py WORKDIR/manifest.json --workers 8
python3 scripts/evidence.py WORKDIR
```

`linkcheck.py` resolves every internal, external, social, booking, marketplace,
mailto and tel link, following redirects hop by hop. It sorts results into
**broken** (report these), **blocked/unverifiable** (bot walls and network
policy — never report as broken), **redirects**, and **suspicious**
(placeholder URLs, generic social links, campaign params on internal links,
undialable phone numbers, consumer email on a B2B site).

`evidence.py` writes `evidence.md`: verbatim quotes grouped into claim families
(roadmap language, availability claims, quantified claims, superlatives,
guarantees, pricing, flexibility, compliance, social proof, integrations,
support promises, target customer), plus copy defects, capitalisation drift,
duplicated body copy, a CTA label inventory, and mechanical SEO issues. It
makes no judgements — it just puts quotes side by side with their URLs.

Optional but valuable, especially for a JS-rendered site:

```bash
python3 scripts/render.py WORKDIR --from-manifest --limit 12 --mobile --screenshot
```

It needs Playwright (`pip install playwright && python3 -m playwright install
chromium`) and reports console errors, uncaught exceptions, failed and 4xx
subrequests, dead CTAs (`href="#"`, `javascript:void(0)`), broken images and
horizontal overflow at 390px. If it cannot run, say so in section I rather than
guessing at runtime behaviour.

### Phase 4 — Read the pages

Scripts find candidates; only reading finds the real issues. Work through
`WORKDIR/text/*.txt` (or `rendered/*.txt`) page by page with
`references/audit-categories.md` open — it lists the specific probes for all
twelve categories and what counts as evidence for each.

Read the commercially important pages in full: homepage, pricing, features,
integrations, FAQ, about, and the legal pages. Skim blog and docs for strategy
and obvious breakage.

### Phase 5 — Cross-page contradiction pass

This is where the findings a founder cannot get anywhere else come from. Build
these four tables before writing anything:

1. **Feature matrix** — every named feature × every page that mentions it ×
   how it is described (live / beta / coming soon / silent). Any feature that
   is live on one page and future on another is at minimum a High.
2. **Integration matrix** — every named integration × where it is claimed ×
   whether a link, logo, doc page or marketplace listing backs it up.
3. **Pricing matrix** — every plan × price × what each page says is included.
   Compare the homepage's summary, the pricing page, the FAQ and the terms.
4. **Claim ledger** — every number, rating, customer count, uptime figure and
   superlative × its source page × whether anything on the site substantiates it.

`evidence.md` is the raw input for all four. Grep the text files for a feature
or integration name to find every mention:

```bash
grep -rin "quickbooks\|coming soon\|unlimited" WORKDIR/text/ | head -50
```

### Phase 6 — Score, then write

Assign severity with the rubric in `references/report-format.md`, sort by what
could mislead a customer, damage trust, break a journey, create legal exposure
or lose a conversion, then write the report to its template — sections A–I, one
numbered entry per issue with severity, category, page, URL, exact problem,
evidence, why it matters and a recommended fix.

## Deliverable

Write the report as a Markdown file in the working directory and give the user
the path. Publish it as an artifact as well when the user wants something to
share — it is a finished document with an audience.

Keep the tone factual and specific. No hedging, no filler, no praise sandwich.
A founder should be able to hand any single issue to an engineer or a copywriter
and have them fix it without asking a follow-up question.

## Reference files

- `references/audit-categories.md` — the twelve categories, with the specific
  probes for each and what counts as evidence.
- `references/report-format.md` — severity rubric, the issue template, all nine
  report sections, and a worked example of a good and a bad finding.
- `references/false-positives.md` — findings that look real and are not, and
  how to check each one before it reaches the report.
