# Sudden organic traffic decline

Issue code: `gsc_traffic_lost`. Background: [search-engine-fundamentals.md](../search-engine-fundamentals.md).

## Contents

[Definition](#definition) · [Common symptoms](#common-symptoms) · [Potential root causes](#potential-root-causes) · [Data required](#data-required) · [Diagnostic steps](#diagnostic-steps) · [Tools](#tools) · [Evidence to collect](#evidence-to-collect) · [Confirming the root cause](#confirming-the-root-cause) · [Recommended solution](#recommended-solution) · [Developer implementation](#developer-implementation) · [Validation procedure](#validation-procedure) · [Potential risks](#potential-risks) · [Rollback procedure](#rollback-procedure) · [Prevention strategy](#prevention-strategy)

## Definition

Clicks from organic search fall clearly within days or weeks, beyond the usual variation. Technical faults are one group of causes among several. The first task is to find out *what* fell.

## Common symptoms

- A step in the curve on one day, or a slope over weeks.
- Analytics shows a decline and Search Console does not, or the reverse.
- Only some templates, countries, devices or queries are affected.

## Potential root causes

| Pattern | Hypotheses | Next check |
|---|---|---|
| Analytics down, Search Console stable | Tag, consent banner, filter, attribution | Tracking, not SEO |
| Impressions *and* clicks down, one template | Deindexed, noindex, errors, removed pages | Index report, crawl comparison |
| Impressions and clicks down, everywhere, one day | robots.txt, noindex, server, manual action, hack | Technical check today |
| Positions down, pages indexed | Competition, update, removed content or links | Pages and queries before and after |
| Impressions stable, clicks down | Positions, search features, titles, AI answers | Results page |
| Same decline last year | Season | Year-on-year comparison |
| Only brand queries | Demand, press, competitor ads | Query groups |
| Only one country or device | hreflang, mobile version, local competitor | Filters |
| Decline ends a peak | One viral article, event | Page level |

## Data required

Performance data of 16 months by page, query, country and device. Release calendar. Page indexing report, manual actions, security issues. Older crawl if available.

## Diagnostic steps

1. **Verify the drop.** Search Console against analytics. Leave out the last two to three days, they are incomplete.
2. **Locate it.** Compare with the previous period *and* the previous year.
   ```
   scripts/gsc/fetch_search_analytics.py --site sc-domain:example.com --dimensions page --start 2026-11-01 --end 2026-11-28 --compare-previous
   scripts/gsc/fetch_search_analytics.py --site sc-domain:example.com --dimensions query --start 2026-11-01 --end 2026-11-28 --compare-previous
   ```
3. **Split the change** of each page: impressions (demand, indexing), position, click rate.
4. **Exclude hard faults:** manual actions, security issues, robots.txt, noindex, status codes.
   ```
   scripts/gsc/compare_crawl_gsc.py --crawl crawl --performance pages-before.csv
   ```
5. **Compare with the earlier state.**
   ```
   scripts/reporting/compare_crawls.py --before crawl-old --after crawl --changes regression
   ```
6. **Set events beside the curve:** releases, content changes, domain changes, Google's confirmed updates (Search Status Dashboard), holidays.
7. **Compare losers with stable pages** of the same template.
8. If no technical cause remains, say so. Position losses with sound technology are a matter of content and competition.

## Tools

Performance report, `fetch_search_analytics.py`, `compare_crawl_gsc.py`, `compare_crawls.py`, manual actions and security reports, Search Status Dashboard, Google Trends.

## Evidence to collect

Start date, size of the drop, contribution per template and query group, position before and after, list of events with dates, technical differences.

## Confirming the root cause

Date, affected group and mechanism fit together, *and* unaffected pages do not show the feature. An update at the same time is a correlation. It confirms no cause.

## Recommended solution

| Cause | Solution |
|---|---|
| Technical block | Remove it at once, request recrawling for key pages |
| Removed pages or content | Restore or redirect |
| Lost internal links | Restore |
| Tracking | Repair it, mark the period in reports |
| Click rate | Titles, snippets, structured data |
| Position | Improve pages for the queries concerned. No quick technical fix |
| Season or demand | Adjust expectations |

## Developer implementation

Depends on the finding: [excluded-by-noindex.md](excluded-by-noindex.md), [blocked-by-robots.md](blocked-by-robots.md), [server-errors-5xx.md](server-errors-5xx.md), [unexpected-404s.md](unexpected-404s.md), [migration-traffic-loss.md](migration-traffic-loss.md).

## Validation procedure

1. Technical fault gone (repeat the check).
2. Affected pages crawled again after the repair.
3. Clicks of the affected group against the same weeks of the previous year, for eight weeks. No promise about the level.

## Potential risks

Hasty measures (disavow lists, mass deletion, new titles everywhere) add new causes and hide the first one. Change one thing per group.

## Rollback procedure

If the drop follows a release directly: roll back the release first, analyse afterwards. Record both dates.

## Prevention strategy

Monthly crawl and Search Console export as a baseline. Alerts for noindex, robots.txt, 5xx. Release calendar that marketing and development share.
