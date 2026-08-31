# False positives

Every item below has been reported as a defect by an automated audit and been
wrong. A report that cries wolf three times gets the other forty findings
ignored. Check each of these before it reaches the document.

## Links and status codes

**403 or 503 from a WAF is not a broken link.** Cloudflare, Akamai, DataDome,
PerimeterX and Imperva all serve challenge pages to non-browser clients.
`linkcheck.py` sorts these into `blocked_unverifiable`, not `broken`. Confirm in
a browser before reporting; if you cannot, list it in section I.

**A connection failure inside a sandbox is not a site defect.** If egress is
restricted, unreachable hosts say nothing about the site. `linkcheck.py` labels
these "network-policy". Never report them as broken. If the network policy
blocked a large share of external links, say so plainly in section I.

**405 on HEAD is not a broken link.** Some servers reject HEAD and answer GET
normally. The checker already retries with GET; do not re-report those.

**429 means you were rate-limited**, not that the page is down. Re-check later
or list it as unverified.

**LinkedIn, X/Twitter, Facebook and Instagram block automated requests** almost
universally. Their status codes are meaningless here. What you *can* verify is
whether the URL points at a company profile rather than the network's front
page, and that is worth reporting on its own.

**A single timeout is not evidence.** Re-check once before reporting.

**Redirects are usually intentional.** Report a redirect only when it is a chain
of two or more hops, a loop, an internal link pointing at a redirect, or a
redirect to something unrelated to the anchor text.

**Campaign parameters on outbound links are often deliberate.** Only flag them
on the site's own internal links, where they corrupt analytics.

## Content and rendering

**A near-empty static crawl usually means client-side rendering, not empty
pages.** Low `word_count` plus many scripts means the HTML is a shell. Re-check
with `render.py` before making any claim about the copy — or state that copy
could not be assessed. Never report "the pricing page has no content" from a
static crawl of a React app.

**Cookie banners, chat widgets and consent walls appear in rendered text.**
Do not attribute their wording to the company's copywriting.

**Text extracted from code samples and command lines is not marketing copy.**
`evidence.py` already excludes code-looking lines from copy-defect scanning;
apply the same judgement when reading text dumps yourself.

**Regional spelling is not a typo.** "Organisation", "colour", "licence" (noun)
are correct in British English. Only flag spelling when the same site is
inconsistent with itself.

**Industry terms and product names are not misspellings.** Check the site's own
usage before correcting a brand name, and never "correct" a trademark.

**Repeated nav, footer and CTA text is not duplicate content.** Only body copy
duplicated across a subset of pages counts.

## Claims and proof

**"Coming soon" is not automatically a defect.** It is a defect when the same
feature is presented as available elsewhere, or when it is in a pricing tier a
customer pays for today.

**A missing testimonial photo is not proof of a fake testimonial.** Report what
you observed — no attribution, no company, a name matching the team page — and
mark the conclusion Needs verification.

**A statistic without a public source may still be true.** Report it as
unsourced, not as false. The finding is "this claim cannot be verified by a
prospect", which is a real problem regardless of its truth.

**You cannot confirm a SOC 2 or ISO certification from the outside**, and the
absence of a trust page does not prove the certification is fake. Report the
gap between the claim and the available evidence, and route it to the
compliance owner.

## SEO

**`noindex` is correct on some pages** — thank-you pages, search results,
paginated duplicates, staging previews. Report it only where the page should
rank.

**A missing sitemap is a Medium at most for a small site**, and irrelevant if
every page is linked in the nav. Weight it by the site's actual size.

**Titles over 60 characters are truncated, not broken.** Low severity.

**Multiple H1s are valid HTML5.** They are a clarity issue, not an error;
severity Medium at most, and only on pages that matter for search.

**A missing canonical is harmless when there is exactly one URL for the page.**
Check for actual duplicates (www/non-www, trailing slash, query variants both
returning 200) before reporting it.

**Structured data is an opportunity, not a defect.** Its absence is Low unless
the site competes in a category where rich results are standard.

## Design and UX

**"Looks like a template" needs specifics.** Name the section, the placeholder
heading, or the stock photo. Otherwise it is taste, not a finding.

**Stock photography is a positioning weakness, not a bug.** Report it as
Medium/Low with a reason tied to this company's credibility, or leave it out.

**One screenshot at one viewport is not a mobile audit.** Say which viewport you
tested. Horizontal overflow measured by `render.py` is real evidence; "probably
breaks on mobile" is not.

## Process

**Do not report the same defect once per page.** Site-wide problems get one
issue with the full URL list.

**Do not report anything you have not looked at.** If the crawl budget stopped
at 60 of 400 pages, say that in section I and scope the report to what you read.

**Do not soften a real finding into "consider reviewing".** If it is broken,
say it is broken. The hedging belongs only on genuinely unverifiable items, and
there it should be explicit: **Needs verification**.
