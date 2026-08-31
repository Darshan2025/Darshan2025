# Report format

The report goes to a founder, CEO or product owner. Assume they are smart,
busy, and will forward individual issues straight to an engineer, a designer or
a copywriter. Every issue must be actionable on its own, without them coming
back to ask what you meant.

## Severity rubric

Assign severity by consequence, not by how hard it is to fix.

**Critical** — Actively misleads a customer, creates legal or compliance
exposure, or breaks a revenue path.
Examples: a compliance certification claimed without backing; pricing that
contradicts the Terms; a signup or checkout flow that fails; an employee quote
presented as a customer testimonial; `noindex` on the homepage; a feature sold
as live that is not built.

**High** — Damages trust or blocks a real conversion for a meaningful share of
visitors, but is not itself deceptive or unlawful.
Examples: a feature described as live on one page and "coming soon" on another;
a broken primary CTA; an integration claimed with no backing anywhere; a demo
booking link that does not load; unsourced ratings or customer counts; a
missing privacy policy link; a 404 on a page the nav links to.

**Medium** — Weakens the site's effectiveness or credibility; a visitor may
notice but can still proceed.
Examples: inconsistent CTA labels; duplicate meta descriptions; missing OG
images; testimonials without attribution; thin or off-topic blog content;
inconsistent terminology; a form with unnecessary friction; heading hierarchy
problems on important pages.

**Low / Polish** — Craft and consistency. Cumulatively they signal neglect.
Examples: typos in secondary copy; capitalisation drift; missing alt text on
decorative images; minor spacing and style inconsistencies; a redirect chain on
a low-traffic page.

Two rules that override the examples:

1. If an issue could cause a customer to buy something that does not exist, it
   is at least High and usually Critical.
2. Something you could not verify is never given a severity as though it were
   confirmed. Mark it **Needs verification** and severity it as *if confirmed*:
   "High if confirmed".

## Issue template

Use this exact shape for every issue, numbered continuously across the whole
report (Critical starts at 1 and the numbering runs on through Low).

```
### Issue N — <one-line summary in plain language>

- **Severity:** Critical | High | Medium | Low  (add "— Needs verification" where it applies)
- **Category:** <one of the twelve>
- **Page:** <human name, e.g. Pricing>
- **URL:** <full URL>
- **Problem:** <what is wrong, in one or two sentences, stated as fact>
- **Evidence:** <verbatim quote, status code, or tag — with the second URL if this is a contradiction>
- **Why it matters:** <the business consequence, specific to this company>
- **Recommended fix:** <what to change, concretely enough to action without a follow-up question>
```

### A good finding

> ### Issue 3 — QuickBooks integration is sold as live on the homepage and listed as roadmap on the pricing page
>
> - **Severity:** High
> - **Category:** Integrations
> - **Page:** Homepage; Pricing
> - **URL:** https://example.com/ ; https://example.com/pricing
> - **Problem:** The homepage presents the QuickBooks integration as an available capability. The pricing page describes the same integration as planned. No integration page, documentation or marketplace listing for QuickBooks exists on the site.
> - **Evidence:** Homepage: "Integrations with Slack, QuickBooks and Xero are available now." Pricing page: "QuickBooks integration is on our roadmap for next year." A site-wide crawl of 43 pages found no other QuickBooks reference and no `/integrations/quickbooks` page.
> - **Why it matters:** Finance teams evaluating this product will filter on accounting integrations. A prospect can reach a signed contract believing QuickBooks sync exists, which produces refund requests and churn at exactly the point of highest acquisition cost.
> - **Recommended fix:** Decide the true status. If it is not shipped, change the homepage to "Coming soon" and remove QuickBooks from the "available now" sentence. If it is shipped, correct the pricing page and publish an integration page with setup steps.

### A bad finding

> ### Issue 3 — Improve your integrations messaging
>
> - **Severity:** High
> - **Problem:** Integration claims should be consistent and well documented across the site. Best practice is to maintain a dedicated integrations page.

It names no page, quotes nothing, and would be equally true of any website. Do
not write findings like this. If you cannot fill in Evidence with something you
observed, you do not have an issue.

## Report sections

Produce all nine, in this order.

### A. Executive summary

Six to ten sentences, no bullet-point padding. Cover: what was audited and when;
how many pages; the overall state of the site in one honest sentence; the two or
three themes that generated the most serious issues; the count by severity; and
the single thing to fix first. Write it so that a CEO who reads only this
section knows whether to be worried.

### B. Critical issues

Full issue entries. If there are none, say "No Critical issues found." and mean
it.

### C. High priority issues

### D. Medium priority issues

### E. Low priority / polish

May be grouped where issues are of the same kind (e.g. one entry listing eleven
pages missing meta descriptions), but keep the URL list complete.

### F. Quick wins

Issues from any severity that take under roughly an hour each and need no
decision from anyone. Reference them by issue number rather than repeating
them: "Issues 12, 19, 24 — all copy fixes on the pricing page."

### G. Recommended fix order

An ordered list with reasoning, sequenced by risk and dependency, not severity
alone. Group into phases where that is clearer — e.g. "This week: legal
exposure and broken journeys (Issues 1, 2, 5)". Say what unblocks what.

### H. Pages reviewed

A table: page name, URL, page type, HTTP status, and whether it was read in full
or skimmed. This is what makes the audit's scope auditable.

### I. Pages and areas that could not be verified

Every gap, with the reason and who can close it. Include: pages behind login;
pages blocked by robots.txt; external destinations behind bot protection;
claims needing an internal source (ratings, certifications, customer counts);
anything the sandbox's network policy blocked; browser checks that could not
run. Also note pages that exist in the sitemap but were outside the crawl
budget, with the count.

**This section is not an admission of weakness. It is what separates an audit
from a guess.** A reader who sees a specific, honest list of unverifiable items
trusts the verified ones more.

## Formatting

- Markdown, with `##`/`###` headings as above.
- One numbered issue per `###` block; never merge two distinct problems.
- Quote evidence inside quotation marks, verbatim, including any typo — add
  `[sic]` only where a reader might think you introduced the error.
- Always give full URLs, not "the pricing page".
- No emoji. No severity colour-coding beyond the words. No praise for the
  parts that work, except one sentence in the executive summary if it is true.
