# Index bloat

Issue codes: `url_parameters_indexable`, `internal_tracking_links`, `content_thin`. Background: [crawlability-indexability.md](../crawlability-indexability.md), [url-architecture.md](../url-architecture.md).

## Contents

[Definition](#definition) · [Common symptoms](#common-symptoms) · [Potential root causes](#potential-root-causes) · [Data required](#data-required) · [Diagnostic steps](#diagnostic-steps) · [Tools](#tools) · [Evidence to collect](#evidence-to-collect) · [Confirming the root cause](#confirming-the-root-cause) · [Recommended solution](#recommended-solution) · [Developer implementation](#developer-implementation) · [Validation procedure](#validation-procedure) · [Potential risks](#potential-risks) · [Rollback procedure](#rollback-procedure) · [Prevention strategy](#prevention-strategy)

## Definition

Clearly more URLs are indexed than the site has pages worth finding: tags, filters, parameters, attachments, internal search results, test pages. It is a problem when these pages outrank the right ones, tie up crawling, or shape the impression of the whole site.

## Common symptoms

- Indexed pages in Search Console far above the number of real pages.
- Impressions spread over many weak URLs, wrong page for the main query.
- The share of clicks from the bottom half of the pages is near zero.

## Potential root causes

| Hypothesis | Typical evidence | Test that decides |
|---|---|---|
| Parameters without canonical | `?color=`, `?sort=` indexed | Export, source |
| Automatic archives | Tags, authors, dates | URL patterns |
| Attachment pages | One page per image | Pattern, CMS version |
| Internal search indexed | `?s=`, `/search/` | Export |
| Old or test pages | `/test`, `-copy`, old campaigns | Look at them |
| Generated combinations | Service × place without content of its own | Near-duplicate check |
| Other hosts | Staging, `dev.`, IP address | Domain property |
| Growth is wanted | Real new pages | CMS count |

## Data required

Number of real pages per type from the CMS, export of indexed pages (1,000 examples at most, use sitemaps or folders as properties for more), crawl, Performance export of 16 months.

## Diagnostic steps

1. Set target against actual: pages per type in the CMS, in the sitemap, indexed.
2. Group indexed URLs by pattern.
   ```
   scripts/gsc/compare_crawl_gsc.py --crawl crawl --indexed indexed.csv --performance pages.csv --by directory
   scripts/urls/detect_parameters.py --file indexed.csv
   ```
3. Judge each group by purpose, clicks and own content.
   ```
   scripts/metadata/find_duplicates.py --crawl crawl --field content
   ```
4. Find out how the URLs come into being and where they are linked.
5. Decide per group with the decision tree in [crawlability-indexability.md](../crawlability-indexability.md).

## Tools

`compare_crawl_gsc.py`, `detect_parameters.py`, `classify_indexability.py --by-directory`, page indexing report, domain property.

## Evidence to collect

Table per group: number indexed, number with clicks, purpose, decision. Pages with clicks inside weak groups listed individually.

## Confirming the root cause

The generator per group is named (archive setting, filter component, import) and explains the number. Do not claim that bloat lowers rankings: say which queries show the wrong page.

## Recommended solution

| Group | Solution |
|---|---|
| Worthless and not needed | 404 or 410, remove links |
| Worthless for search, useful for visitors | noindex, keep crawlable until gone |
| Duplicates | Canonical or 301 |
| Weak but with potential | Merge into fewer, stronger pages |
| Endless patterns | Remove links, noindex, later disallow |
| Staging | Password. Removals tool as immediate help |

Work group by group, largest effect first. Leave pages with clicks out of mass measures.

## Developer implementation

Archives and attachments in WordPress: [php-wordpress.md](../implementation/php-wordpress.md). Header for whole patterns, Nginx:

```nginx
map $args $noindex_params {
    default                          "";
    "~*(^|&)(sort|view|sessionid)="  "noindex";
}
add_header X-Robots-Tag $noindex_params always;
```

`map` belongs in the `http` context. If several values are needed on one page, combine them into one header.

## Validation procedure

1. New crawl: groups show the decided state.
2. Page indexing report per group: number falls over weeks to months.
3. Main queries lead to the intended pages.
4. Clicks of the whole site stay stable. Check weekly.

## Potential risks

The largest one: removing pages that earn long-tail clicks. A noindex on templates with important links can also reduce their crawling over time.

## Rollback procedure

List all changed patterns with date. Remove the rule, request a recrawl for important pages. Recovery takes weeks, so proceed in stages of two to four weeks.

## Prevention strategy

Define the index state per page type before development. Compare the target number per type with the indexed number every month.
