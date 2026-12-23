# Crawled - currently not indexed

Issue codes: `gsc_eligible_not_indexed`, `content_thin`. Background: [canonicalization.md](../canonicalization.md), [crawlability-indexability.md](../crawlability-indexability.md).

## Contents

[Definition](#definition) · [Common symptoms](#common-symptoms) · [Potential root causes](#potential-root-causes) · [Data required](#data-required) · [Diagnostic steps](#diagnostic-steps) · [Tools](#tools) · [Evidence to collect](#evidence-to-collect) · [Confirming the root cause](#confirming-the-root-cause) · [Recommended solution](#recommended-solution) · [Developer implementation](#developer-implementation) · [Validation procedure](#validation-procedure) · [Potential risks](#potential-risks) · [Rollback procedure](#rollback-procedure) · [Prevention strategy](#prevention-strategy)

## Definition

Google fetched the page and decided not to keep it, at least for now. Crawling works. The status says nothing about the reason, and Google does not publish when it will reconsider.

## Common symptoms

- URLs appear under this reason in the page indexing report, often in groups of one template.
- URL Inspection shows a successful fetch, indexing allowed, no canonical chosen by Google.
- Requesting indexing helps for days or not at all.

## Potential root causes

| Hypothesis | Typical evidence | Test that decides |
|---|---|---|
| Not meant for search: feeds, parameters, files, API addresses | URL pattern | Look at 20 examples. Often most of the list |
| Near duplicate of another page | Same text, other place or variant name | Content comparison within the template |
| Little content of its own | Few words, empty lists, only navigation | Word count, rendered page |
| Content missing when Google rendered it | Raw HTML almost empty | "View crawled page" in URL Inspection |
| Soft error not classified as such | "Not available", expired, sold out | Read the page |
| Weakly linked | One link from page 14 of a list | Inlinks compared with indexed siblings |
| Too many similar pages for the demand | Thousands of tags, locations, combinations | Indexed share per template |
| New page or new site | Published days ago | Age, trend |
| Report is out of date | Last crawl weeks ago, page changed since | Inspect the URL, compare dates |

## Data required

Export of this reason (1,000 examples at most), export of indexed pages, a crawl, one or more *indexed* pages of the same template. Useful: Performance export, publication dates.

## Diagnostic steps

1. Remove what does not belong in search. Continue with the pages that should be there.
2. Join the export with the crawl and group it.
   ```
   scripts/gsc/compare_crawl_gsc.py --crawl crawl --indexed indexed.csv --not-indexed "Crawled - currently not indexed=crawled.csv" --by directory
   ```
3. For the largest group, check eligibility again: status, noindex, canonical.
   ```
   scripts/indexability/classify_indexability.py --url-file crawled.csv
   ```
4. Compare content: duplicates and near duplicates inside the group and against indexed pages.
   ```
   scripts/metadata/find_duplicates.py --crawl crawl --field content
   ```
5. Compare five affected pages with five indexed pages of the same template: unique words, inlinks, depth, age, impressions.
6. If the raw HTML is thin, compare with the rendered DOM, then with Google's stored copy.
   ```
   scripts/rendering/compare_rendered.py --url-file samples.txt
   ```

## Tools

`compare_crawl_gsc.py`, `find_duplicates.py`, `compare_rendered.py`, URL Inspection ("View crawled page"), page indexing report with the sitemap filter.

## Evidence to collect

Number of URLs per template and share of the template. Two pairs of pages, one indexed and one not, with their differences. Last crawl dates. Google's stored HTML for one example.

## Confirming the root cause

The difference you name must separate indexed from non-indexed pages in most of the pairs. "Google thinks it is thin" is a guess. "Of 40 location pages, the 31 without own text are missing, the 9 with staff, prices and photos are indexed" is evidence. Without such a contrast, report a strongly supported diagnosis at most.

## Recommended solution

| Cause | Solution |
|---|---|
| Not meant for search | Nothing, or remove the links that expose them |
| Near duplicates | Merge into one strong page, redirect the rest. Or add information that really differs |
| Little content | Complete it for the visitor's question, or remove the page |
| Rendering | Deliver the content in the HTML |
| Weak links | Contextual links from related, indexed pages |
| Too many pages | Reduce the template to combinations with demand |
| New page | Wait two to four weeks, improve links, no repeated requests |

Do not add filler text, change dates, or create links on hidden pages to force indexing.

## Developer implementation

Typical tickets: automatic noindex for tags and filters below a minimum number of items ([php-wordpress.md](../implementation/php-wordpress.md)), server rendering of main content ([javascript-frameworks.md](../implementation/javascript-frameworks.md)), redirects for merged pages ([server-config.md](../implementation/server-config.md)).

## Validation procedure

1. Classification: changed pages are indexable, merged ones redirect in one hop.
2. Request indexing for three to five important URLs, not for hundreds.
3. After two, four and eight weeks compare the indexed share *of the template* with the starting value.

## Potential risks

Merging or removing pages can lose rankings for long-tail searches. Check impressions of the last 16 months for every page before removing it. Mass noindex can hit useful pages.

## Rollback procedure

Keep the list of removed and merged URLs with their content. Restoring means: page back online, redirect removed, links restored. Expect weeks until Google recrawls.

## Prevention strategy

Define for every template what makes a page worth keeping, and publish only pages that meet it. Track the indexed share per sitemap file every month.
