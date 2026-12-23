# Sudden decline of indexed pages

Issue codes: `regression_indexability`, `gsc_indexed_not_indexable`. Background: [crawlability-indexability.md](../crawlability-indexability.md).

## Contents

[Definition](#definition) · [Common symptoms](#common-symptoms) · [Potential root causes](#potential-root-causes) · [Data required](#data-required) · [Diagnostic steps](#diagnostic-steps) · [Tools](#tools) · [Evidence to collect](#evidence-to-collect) · [Confirming the root cause](#confirming-the-root-cause) · [Recommended solution](#recommended-solution) · [Developer implementation](#developer-implementation) · [Validation procedure](#validation-procedure) · [Potential risks](#potential-risks) · [Rollback procedure](#rollback-procedure) · [Prevention strategy](#prevention-strategy)

## Definition

The number of indexed pages in Search Console falls noticeably. This is good if unwanted URLs disappear, and bad if pages with a purpose are lost. The total alone says nothing.

## Common symptoms

- The green area in the page indexing report shrinks, one reason grows by the same amount.
- `site:` queries show fewer results. They are estimates and unsuitable as evidence.
- Clicks fall as well, or do not.

## Potential root causes

| Growing reason | Hypothesis | Test that decides |
|---|---|---|
| Excluded by 'noindex' | Release, plugin, setting | Classification |
| Blocked by robots.txt | New file | `parse_robots.py` |
| Not found (404) | Deletion, import, new addresses | `compare_crawls.py` |
| Page with redirect | Migration, new slash rule | Trace |
| Server error | Outage | Logs |
| Duplicate, Alternate page | Canonicals changed, variants cleaned up | Canonical check |
| Crawled - currently not indexed | Google reassesses quality or duplicates | Template comparison |
| Soft 404 | Empty lists, rendering | Rendered page |
| No reason grows | Report was updated later, other property | Date, property |

## Data required

Exports of indexed pages now and earlier, counts per reason over 90 days, older and new crawl, release calendar, clicks per page.

## Diagnostic steps

1. Which reason grew at the same time? That names the mechanism.
2. Which template is affected? Use filters by sitemap and folders.
3. Compare the technical state before and now.
   ```
   scripts/reporting/compare_crawls.py --before crawl-old --after crawl --changes regression
   ```
4. Are pages with clicks affected?
   ```
   scripts/gsc/compare_crawl_gsc.py --crawl crawl --indexed indexed-before.csv --performance pages.csv
   ```
5. If the pages are technically unchanged, continue with [crawled-not-indexed.md](crawled-not-indexed.md).
6. If they changed, continue with the playbook for the reason.

## Tools

Page indexing report with sitemap filter, `compare_crawls.py`, `compare_crawl_gsc.py`, `classify_indexability.py`.

## Evidence to collect

Curve of indexed pages and of the growing reason with dates, template, example URLs with old and new state, affected clicks.

## Confirming the root cause

The time of the technical change lies before the decline, the affected group is the same, and examples show the change (for example noindex since release 5.1).

## Recommended solution

| Finding | Solution |
|---|---|
| Unwanted pages gone | Success. Report it as such |
| Technical regression | Undo it, check the whole template |
| Pages removed on purpose | Redirect those with clicks or links |
| Google reassesses | Improve or merge the template |
| Report effect | Wait, compare with clicks |

## Developer implementation

Undo the release or correct the condition. Then add an automatic test for the state that was lost, see [excluded-by-noindex.md](excluded-by-noindex.md) and [google-chose-different-canonical.md](google-chose-different-canonical.md).

## Validation procedure

1. Classification of the affected list: indexable again.
2. Sitemap submitted again, key pages requested.
3. The reason shrinks and the indexed number of the *template* recovers over weeks.

## Potential risks

Bringing back everything also restores the unwanted pages. Decide per group.

## Rollback procedure

Previous release or setting. The earlier, the shorter the recovery: pages leave the index only as Google recrawls them.

## Prevention strategy

Release test with `classify_indexability.py --expect-indexable` for one URL per template. Monthly export of indexed pages. Alert if a sitemap file loses more than 10% of its indexed pages.
