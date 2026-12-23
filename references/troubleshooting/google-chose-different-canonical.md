# Google chose a different canonical than the user

Issue codes: `gsc_canonical_differs`, `canonical_multiple`, `canonical_many_to_one`, `canonical_different_content`, `canonical_cross_domain`, `canonical_to_redirect`, `canonical_to_error`, `canonical_to_http`, `canonical_chain`, `canonical_loop`, `host_not_consolidated`, `regression_canonical`. Background: [canonicalization.md](../canonicalization.md).

## Contents

[Definition](#definition) · [Common symptoms](#common-symptoms) · [Potential root causes](#potential-root-causes) · [Data required](#data-required) · [Diagnostic steps](#diagnostic-steps) · [Tools](#tools) · [Evidence to collect](#evidence-to-collect) · [Confirming the root cause](#confirming-the-root-cause) · [Recommended solution](#recommended-solution) · [Developer implementation](#developer-implementation) · [Validation procedure](#validation-procedure) · [Potential risks](#potential-risks) · [Rollback procedure](#rollback-procedure) · [Prevention strategy](#prevention-strategy)

## Definition

The page declares canonical A. Google groups it with other pages and shows B instead. The declaration is a hint that other signals outvoted. Google's choice can be better than yours.

## Common symptoms

- "Duplicate, Google chose different canonical than user" in the page indexing report.
- The page of another country, the http version or a parameter URL appears in results.
- A page has impressions on a different URL than expected.

## Potential root causes

| Hypothesis | Typical evidence | Test that decides |
|---|---|---|
| Signals contradict each other | Links and sitemap name B, canonical names A | Table of votes for A and B |
| Declared target is unsuitable | Redirect, error, noindex, blocked, http | `check_canonicals.py --fetch-targets` |
| Pages are too similar | Regional versions, variants, location pages | Similarity of the main text |
| Canonical points to different content | Category to home page, page 2 to page 1 | Compare the texts |
| Two canonicals | Theme and plugin, HTML and header | Source and response header |
| Template fault | The same canonical on many pages | Count per target |
| Https is not trustworthy | Certificate error, https redirects to http | Host variant check |
| Other domain wins | Syndication, copy, server answers for foreign hosts, hack | Look at the foreign page, check headers |

## Data required

List of affected URLs with `user_canonical` and `google_canonical`, a crawl, sitemaps. For regions: hreflang.

## Diagnostic steps

1. Collect both canonicals for the affected templates.
   ```
   scripts/gsc/inspect_urls.py --site sc-domain:example.com --url-file samples.txt --format json --out inspection.json
   scripts/gsc/compare_crawl_gsc.py --crawl crawl --inspection inspection.json
   ```
2. Ask first: is Google's choice harmful? If visitors get the right content, adapt the declaration and close the case.
3. Check the technical validity of the declaration and its target.
   ```
   scripts/canonical/check_canonicals.py --crawl crawl --fetch-targets 100
   ```
4. Count the votes for A and B: redirect, canonical, internal links, sitemap, hreflang, https.
   ```
   scripts/links/extract_links.py --crawl crawl --to https://example.com/page-b
   ```
5. Compare the main content of A and B. Nearly identical means that grouping is correct, and only selection is open to influence.
6. For foreign domains: open the page without scripts, check when it was published, look for syndication contracts, check the own site for a hack.

## Tools

- URL Inspection or `inspect_urls.py`: declared and selected canonical, date of the last crawl.
- `check_canonicals.py --fetch-targets`: whether the declared target is usable.
- `extract_links.py --to`: internal links that vote for the other URL.
- `check_hreflang.py`: contradictions between regional versions.

## Evidence to collect

Table with A, B, similarity, all signals per URL, dates of the last crawl of both, number of affected pages per template.

## Confirming the root cause

Contradicting signal found, corrected on some pages of the template, and Google's choice follows there after recrawling, while unchanged pages stay the same. Before that: strongly supported diagnosis.

## Recommended solution

| Cause | Solution |
|---|---|
| Contradicting signals | Align links, sitemap, hreflang and canonical to A. Redirect B if nobody needs it |
| Unsuitable target | Point to the final 200, indexable, https URL |
| Pages too similar | Make them really different, or accept one representative |
| Different content | Self-referencing canonical |
| Two canonicals | Remove one source |
| Syndication | Partner sets noindex |
| Copied site | Contact host, legal steps are the owner's decision |
| Hack | Stop, see [security-seo.md](../security-seo.md) |

## Developer implementation

[html-head.md](../implementation/html-head.md) for the tag, [server-config.md](../implementation/server-config.md) for redirects, [php-wordpress.md](../implementation/php-wordpress.md) and [javascript-frameworks.md](../implementation/javascript-frameworks.md) for the generator.

## Validation procedure

1. `check_canonicals.py` without faults for the template.
2. All five signals name the same URL.
3. URL Inspection after recrawling both URLs. Allow two weeks after that for regrouping.

## Potential risks

Redirecting B when it earns the traffic can cost clicks in the short term. Changing canonicals on a template affects every page of it.

## Rollback procedure

Restore the template and rule, purge caches. If B was redirected with 301, browsers cache it: use 302 during a trial phase.

## Prevention strategy

Compare declared and selected canonical for 20 key pages each month. Test canonicals in the build. Keep regional pages different where it matters: price, stock, address, contact.
