# Audit categories

Twelve categories. For each: what to probe, and what counts as evidence. If a
probe yields nothing, that category simply contributes fewer issues — say so
rather than manufacturing findings.

Evidence is always one of: a verbatim quote with its URL, an HTTP status code,
a tag or attribute from the page source, a screenshot, or a specific absence
you checked for (e.g. "no pricing page exists in the sitemap or the nav").

---

## 1. Product claims

**Probes**

- Write down, in one sentence, what the homepage says the product does. Then
  do the same for the features page, the pricing page, the About page and the
  meta description. Differences between those five sentences are findings.
- List every named feature. For each, record every page that mentions it and
  the tense used: shipped, beta, "coming soon", or silent.
- Flag any feature that is live on one page and future on another. This is the
  single most damaging contradiction on a SaaS site — it means a buyer can be
  sold something that does not exist yet.
- Flag capability claims with no supporting page: a feature named on the
  homepage with no features-page entry, no docs, no screenshot.
- Flag claims that imply an outcome the product cannot control ("increase
  revenue 40%") unless the site sources them.
- Check the FAQ against the feature list — FAQs are written later than
  homepages and are where stale contradictions surface.

**Evidence** Quote both conflicting sentences with both URLs, side by side.

---

## 2. Pricing

**Probes**

- Do prices exist at all? If pricing is "contact sales" only, that is a
  conversion finding, not necessarily a defect — report it as such.
- Compare the feature list inside each plan against the features page. Anything
  advertised sitewide but absent from every plan needs an explanation.
- Count the plans. Then check for "flexible plans", "plans that scale with
  you", "choose the plan that fits" against that count. One plan plus
  flexibility language is a misleading-claim finding.
- Check billing terms are consistent: per user vs per seat vs flat, monthly vs
  annual, currency and tax treatment. Check the same plan's price on the
  homepage, pricing page and FAQ.
- Check trial and refund language against the Terms. "Cancel anytime" or
  "money-back guarantee" that the Terms contradict is a legal-risk finding.
- Check for hidden-cost signals: setup fees, minimum seats, overage rates
  mentioned in the FAQ but not the pricing table.
- Check that every plan CTA goes somewhere plan-specific, not all to the same
  generic form.

**Evidence** The plan name, the price as written, the URL, and the conflicting
statement with its URL.

---

## 3. Integrations

**Probes**

- Build the full list of every integration named anywhere: homepage logos,
  features page, pricing tiers, FAQ, blog, footer.
- For each, find the backing: a dedicated page, docs, a marketplace listing, or
  nothing. "Nothing" is the finding.
- Logo walls need particular care. A logo can mean "we integrate with them",
  "they are a customer", or "we use their product". If the page does not say
  which, that ambiguity is a finding — and if the logos are customers, see
  category 4.
- Check tense and hedging: "integrates with", "connects to" vs "will support",
  "on our roadmap", "coming soon". Cross-check the same integration across
  pages.
- Test the destination of every integration link, marketplace listing and
  "browse all integrations" CTA. A marketplace listing that 404s or shows an
  unpublished app contradicts the claim outright.
- Check whether an "API" claim is backed by API documentation.

**Evidence** The integration name, every page claiming it, and the status code
or absence of its backing page.

---

## 4. Trust and credibility

**Probes**

- For each testimonial: is there a full name, a role, a company, and a photo or
  logo? Anonymous or first-name-only testimonials are weak proof.
- Check whether the quoted person is on the team. Search the About/team page
  for the name. **A testimonial from a founder or employee presented as a
  customer testimonial is a High or Critical trust finding.** If you cannot
  tell, say Needs verification and name the check the owner should run.
- Check whether testimonial text reads like marketing copy rather than speech —
  identical phrasing across several testimonials, or product taglines inside
  quotes, suggests they were written in-house.
- For every statistic (customer counts, uptime, time saved, ROI, "trusted by
  N"): is a source, date or methodology given? Do the same numbers appear
  consistently across pages?
- For every rating claim (G2, Capterra, Trustpilot, "4.9 stars"): does it link
  to the profile? Does the profile exist and show that rating and review count?
  Unlinked rating claims are a Needs-verification item at minimum.
- Check award, certification and "as seen in" badges for links and dates.
- Check for social proof that is suspiciously round, undated, or unchanged
  across obviously different time periods.

**Evidence** Quote the testimonial or statistic, give the URL, and state the
specific verification that succeeded or failed.

---

## 5. Links and QA

Run `scripts/linkcheck.py`, then reason about its output rather than pasting it.

**Probes**

- Internal links returning 4xx/5xx — always report, with the pages they appear on.
- External links returning 4xx/5xx — verify the destination is genuinely dead
  before reporting; see `false-positives.md`.
- `mailto:` — valid syntax, a domain the company controls, and a monitored
  address. A consumer address (gmail.com) on a B2B site is a credibility finding.
- `tel:` — dialable, with a country code.
- Social links — do they reach a real company profile, or the network's front
  page? Is the profile active? A footer icon pointing at `facebook.com/` is a
  finding.
- Demo/booking links (Calendly, HubSpot meetings) — do they load a real,
  bookable calendar owned by this company?
- App marketplace links — does the listing exist and is the app published?
- CTA buttons — every primary CTA on every page: where does it actually go?
  `href="#"`, `javascript:void(0)` and empty hrefs are dead CTAs.
- Forms — action, method, required fields, and whether a submission has any
  visible success state. Do not submit fake data to production forms without
  the owner's permission; inspect and report instead.
- 404 page — request a URL you know does not exist. Does it return status 404
  (not 200), and does it help the user recover?
- Redirects — chains longer than one hop, internal links pointing at redirects,
  and http→https behaviour.
- Placeholder URLs, stale campaign params on internal links, and links to
  staging or localhost.

**Evidence** URL, status code, the pages it appears on, and the anchor text.

---

## 6. Content and copy

Work from `evidence.md`'s copy-defect section plus your own reading — the
regexes catch mechanics, not awkwardness.

**Probes**

- Spelling, grammar, punctuation, missing spaces, doubled words.
- Terminology consistency: one name per concept. If the product calls the same
  thing "workspace", "project" and "board", that is a finding.
- Capitalisation drift: product name, feature names, "Sign up" vs "Signup",
  "email" vs "e-mail", "real-time" vs "realtime".
- Tagline consistency: the homepage h1, the meta title, the OG title, the
  footer and the About page should tell one story.
- CTA consistency: the same action should have one label. "Get started",
  "Start free trial", "Try it free" and "Sign up" scattered across the site
  dilute the journey. Use the CTA inventory in `evidence.md`.
- Duplicate copy: the same paragraph on multiple pages (excluding nav/footer)
  wastes the page and creates SEO cannibalisation.
- Awkward or machine-translated phrasing, sentence fragments, unfinished
  sentences.
- Reading level and jargon density against the stated audience.
- Placeholder text that shipped: lorem ipsum, "TBD", `[insert name]`.

**Evidence** The exact string, the URL, and the correction.

---

## 7. Content strategy

**Probes**

- Read the blog/resource index. For each of the most recent 10–15 posts, ask:
  would the stated target customer search for this?
- Flag off-topic content — personal essays, unrelated news, generic listicles —
  on a site selling to businesses. It is not neutral; it weakens positioning
  and it is what a prospect finds when they search the brand.
- Flag titles that promise more than the post delivers.
- Flag thin posts (a few hundred words with no substance), empty categories,
  and resource pages listing assets that do not exist or do not download.
- Check publication dates. A blog whose newest post is two years old signals
  an abandoned product; an undated blog hides that but reads as evasive.
- Check whether posts link back to product pages at all.
- Check gated resources: does the form deliver the asset?

**Evidence** Post title, URL, date, and the specific mismatch with the audience
or positioning.

---

## 8. Legal and compliance

**You are not giving legal advice.** Report observable gaps and inconsistencies,
and route each to the legal/compliance owner for verification.

**Probes**

- Does a Privacy Policy exist, is it linked from the footer, and does it load?
- Does a Terms of Service exist and load?
- Are they dated or versioned? Is the effective date plausible?
- Do they name the actual legal entity, and does it match the About page?
- Template residue: another company's name, placeholder brackets, or clauses
  for a business model this company does not operate.
- Does the site use cookies or analytics without a cookie notice or consent
  mechanism? Check the crawl's third-party scripts and Set-Cookie headers.
- Do GDPR/CCPA claims in marketing copy match what the Privacy Policy actually
  commits to (data location, retention, sub-processors, DSR process)?
- Do security claims ("SOC 2 certified", "ISO 27001", "bank-grade encryption",
  "HIPAA compliant") appear anywhere they are not backed by a report,
  certificate, trust page or attestation date? Certification claims are among
  the highest-risk statements on a B2B site.
- Payment claims: PCI wording, refund and cancellation terms, auto-renewal
  disclosure, currency and tax statements — consistent with the pricing page?
- Contact/company details required in some jurisdictions: registered address,
  company number, VAT/GST.

**Evidence** Quote the claim and the policy text (or note its absence), give
both URLs, and state plainly that legal/compliance must confirm.

---

## 9. UX and design

**Probes**

- Navigation: is every primary page reachable from the nav? Are there nav items
  that go nowhere useful? Is pricing in the nav?
- Information hierarchy: does the page answer "what is this", "who is it for",
  "why should I care" in the first screen?
- CTA placement: is there a clear primary action above the fold and at the end
  of every long page? Are there competing primary CTAs?
- Visual consistency: button styles, colours, spacing, typography, heading
  sizes across pages. Inconsistency usually means pages were built at
  different times by different people and signals neglect.
- Template residue: default section headings, unstyled components, sections
  that look like the theme's demo content, "Feature one / Feature two"
  placeholders.
- Stock imagery, especially generic office photos, and whether product
  screenshots are real, current and legible.
- Forms: field count, labels, required-field marking, error and success states,
  and whether the field count matches the promised effort ("book a demo in 30
  seconds" behind an 11-field form is a finding).
- Mobile: run `render.py --mobile`. Horizontal overflow, tap targets, hidden
  nav, unreadable tables.
- Trust presentation: are proof elements placed near the decision points
  (pricing, signup) or buried?

**Evidence** Screenshot path or a precise description with the URL and viewport.

---

## 10. SEO

`evidence.py` produces the mechanical list. Interpret it — do not paste it.

**Probes**

- Title tags: present, unique, under ~60 characters, descriptive.
- Meta descriptions: present, unique, 120–160 characters.
- Exactly one H1 per page; heading levels that do not skip.
- Canonical tags: present and self-referential unless there is a reason.
- robots.txt: exists, does not block important pages, points at the sitemap.
- sitemap.xml: exists, returns 200, lists current URLs, contains no 404s or
  redirects, and is not missing important pages.
- Indexability: `noindex` meta tags or `X-Robots-Tag` headers on pages that
  should rank. A `noindex` on a money page is a Critical.
- Internal linking: are key pages linked from anywhere but the nav? Orphan
  pages that appear only in the sitemap?
- Image alt text on content images.
- Open Graph and Twitter card metadata — missing OG image means every share
  looks broken.
- Structured data: any JSON-LD? Organization, Product, FAQPage, Article where
  they apply.
- Duplicate titles/descriptions across pages.
- URL structure: readable slugs, no stray query strings or duplicate
  trailing-slash variants both indexable.

**Evidence** The tag's literal content or its absence, plus the URL.

---

## 11. Technical QA

**Probes**

- HTTP → HTTPS: does the http:// version redirect, in one hop, to https://?
- www vs non-www: does one canonicalise to the other, or do both serve 200?
  Both serving 200 is a duplicate-content finding.
- Status codes: any 4xx/5xx among crawled pages; a soft-404 (200 status on a
  "page not found" page) is worse than a real 404.
- Redirect chains and loops.
- Broken subresources: images, CSS, JS returning 4xx — from `render.py`.
- Console errors and uncaught exceptions — from `render.py`. An uncaught
  exception on a pricing or signup page is High or Critical.
- Obvious performance problems: very large images, unusually slow responses
  (the crawl records `elapsed_ms`), render-blocking third-party scripts.
- Third-party widgets: chat, analytics, CRM, cookie banners, A/B tools. List
  them; note any that fail to load, and any privacy implications for category 8.
- Embedded tools: forms, calendars, video players — do they render and work?
- Security headers present in the crawl (HSTS, CSP) — note absence without
  overstating it.
- Mixed content: https pages loading http subresources.

**Evidence** Status code, console message, URL, and how you observed it.

---

## 12. Conversion

Read the site once as a buyer with a budget and a problem. Answer each question
with a yes/no and a reason grounded in what is on the page.

- Within five seconds of the homepage, is it clear **what the product does**?
- Is it clear **who it is for**? Would the target customer recognise themselves?
- Is the value proposition specific, or interchangeable with any competitor's?
  ("Streamline your workflow" is interchangeable.)
- Is there one obvious next step, and does its label match what happens next?
- Is there enough proof at the moment of decision?
- Are the obvious objections answered anywhere — price, security, migration,
  contract length, support, what happens to my data?
- Does pricing let a buyer self-qualify, or does every path go to a sales form?
- Is the demo/signup journey short, clear, and free of surprises? Count the
  clicks and the form fields from homepage to booked demo or created account.
- Is there any dead end — a page with no next action?

**Evidence** Describe the journey you actually followed, page by page with URLs,
and point at the specific element that helps or blocks it.
