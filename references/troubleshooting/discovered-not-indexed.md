# Discovered - currently not indexed

Issue code: `gsc_eligible_not_indexed`. Background: [search-engine-fundamentals.md](../search-engine-fundamentals.md), [technical-crawling.md](../technical-crawling.md).

## Contents

[Definition](#definition) · [Common symptoms](#common-symptoms) · [Potential root causes](#potential-root-causes) · [Data required](#data-required) · [Diagnostic steps](#diagnostic-steps) · [Tools](#tools) · [Evidence to collect](#evidence-to-collect) · [Confirming the root cause](#confirming-the-root-cause) · [Recommended solution](#recommended-solution) · [Developer implementation](#developer-implementation) · [Validation procedure](#validation-procedure) · [Potential risks](#potential-risks) · [Rollback procedure](#rollback-procedure) · [Prevention strategy](#prevention-strategy)

## Definition

Google knows the URL but has not fetched it. The last crawl date is empty. Google postponed the visit because of expected load on the server or because the URL did not seem urgent enough. It is not a verdict about the text of the page, because Google has not read it.

## Common symptoms

- The number rises after a relaunch, an import or a new filter.
- Whole sections are affected, usually deep or automatically created ones.
- New products or articles appear in search late.

## Potential root causes

| Hypothesis | Typical evidence | Test that decides |
|---|---|---|
| Far more known URLs than useful pages | Parameters, tags, combinations in the export | Pattern analysis, sitemap against known URLs |
| Host is slow or unstable | Rising response time, 5xx, 429 in Crawl Stats | Logs and Crawl Stats over 90 days |
| Pages are weakly linked | Only in the sitemap, or deep in a list | Inlinks, depth |
| Similar pages of the template turned out poor | The same template has many "Crawled - currently not indexed" | Status per template |
| Site or section is new | Domain or folder a few weeks old | Dates, trend |
| Important crawls go elsewhere | High share of parameters and redirects | Logs |

## Data required

Export of this reason, crawl, sitemaps, Crawl Stats. For more than about 10,000 URLs: access logs.

## Diagnostic steps

1. Check the size. On a site with 200 pages this is rarely about crawl budget: look at links and at the quality of the section.
2. Group the export by pattern. How many URLs belong in search at all?
   ```
   scripts/urls/detect_parameters.py --file discovered.csv
   scripts/gsc/compare_crawl_gsc.py --crawl crawl --not-indexed "Discovered - currently not indexed=discovered.csv" --by in_sitemap
   ```
3. Read Crawl Stats: requests per day, average response time, host status, share by response.
4. For important URLs, check inlinks and depth.
   ```
   scripts/links/find_orphans.py --crawl crawl --site https://example.com --known discovered=discovered.csv
   ```
5. With logs, compare what verified Googlebot requests instead.
   ```
   scripts/logs/analyze_logs.py access.log --site https://example.com --crawl crawl --fetch-ranges --view kinds
   ```
6. Compare with the neighbour status "Crawled - currently not indexed" in the same template. If it is high as well, treat quality first.

## Tools

Page indexing report, Crawl Stats, `compare_crawl_gsc.py`, `find_orphans.py`, `analyze_logs.py`.

## Evidence to collect

Share of URLs with and without purpose. Response time curve. Inlinks of affected and crawled pages. Requests per URL type from the logs.

## Confirming the root cause

- **Inventory:** the share of worthless patterns among known URLs is large *and* the log shows Googlebot busy with them.
- **Host:** the number of crawls falls when response time rises, and recovers afterwards.
- **Links:** within one template, crawled pages have clearly more or closer links.

## Recommended solution

| Cause | Solution |
|---|---|
| Too many URLs | Stop creating links to them, disallow the pattern, answer empty combinations with 404 |
| Slow host | Cache, faster queries, more capacity. Never "ask for more crawling" first |
| Weak links | Link from hubs and from pages that Google visits often |
| Weak template | Improve or reduce it, see [crawled-not-indexed.md](crawled-not-indexed.md) |
| New site | Time, links from other sites, a correct sitemap |

## Developer implementation

robots.txt patterns: [robots-and-sitemaps.md](../implementation/robots-and-sitemaps.md). Caching and conditional requests: [server-config.md](../implementation/server-config.md). Filter controls without crawlable links: [url-architecture.md](../url-architecture.md).

## Validation procedure

1. New crawl: important URLs have at least one link from an indexable page and a sensible depth.
2. Logs after one to two weeks: more requests for the wanted pages, fewer for the blocked pattern.
3. Page indexing report after four weeks: compare the share for the template, not the total.

## Potential risks

A disallow rule that is too broad blocks useful pages. Test it with `parse_robots.py --proposed` against important URLs. Blocking URLs that are already indexed freezes them in the index.

## Rollback procedure

Restore the previous robots.txt from version control and request a recrawl of the file in Search Console. It is read again within 24 hours.

## Prevention strategy

Decide about crawlability before a filter, calendar or import goes live. Monitor the number of known URLs against the number of real pages, and response time during crawl peaks.
