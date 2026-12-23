# Crawl traps

Issue codes: `url_crawl_trap`, `url_session_id`, `log_crawl_waste`. Background: [url-architecture.md](../url-architecture.md), [technical-crawling.md](../technical-crawling.md).

## Contents

[Definition](#definition) · [Common symptoms](#common-symptoms) · [Potential root causes](#potential-root-causes) · [Data required](#data-required) · [Diagnostic steps](#diagnostic-steps) · [Tools](#tools) · [Evidence to collect](#evidence-to-collect) · [Confirming the root cause](#confirming-the-root-cause) · [Recommended solution](#recommended-solution) · [Developer implementation](#developer-implementation) · [Validation procedure](#validation-procedure) · [Potential risks](#potential-risks) · [Rollback procedure](#rollback-procedure) · [Prevention strategy](#prevention-strategy)

## Definition

Links generate practically endless numbers of addresses without new content. A crawler never finishes. On large sites this delays visits to important pages. On small ones it mostly fills reports.

## Common symptoms

- The crawl does not end, or stops at the limit with one pattern.
- "Discovered - currently not indexed" grows into tens of thousands.
- Logs show Googlebot on calendars, filters or repeated folders.

## Potential root causes

| Hypothesis | Typical evidence | Test that decides |
|---|---|---|
| Filter combinations | Several parameters in changing order | Parameter inventory |
| Calendar without end | `/events/2031-07` | Click "next month" ten times |
| Relative links | `/en/en/en/`, `/page/2/page/3` | `href` in the source |
| Session or time in the URL | New value on every visit | Load the page twice |
| Sort, view, page size | `sort`, `view`, `limit` | Same items in another order |
| Internal search linked | `?q=` in links | Source page |
| Wildcard answers | Any path returns 200 | Invented URL |
| Tracking on internal links | `utm_`, `ref` | Source page |

## Data required

Crawl with limits, parameter inventory, sample URLs of the pattern, logs for the effect.

## Diagnostic steps

1. Crawl with the default limit per pattern. `crawl.json` names patterns with skipped URLs.
   ```
   scripts/crawler/crawl_site.py --url https://example.com --out-dir crawl --max-per-pattern 30
   ```
2. Break down the parameters.
   ```
   scripts/urls/detect_parameters.py --crawl crawl
   ```
3. Take three URLs of the pattern and compare the content. Is anything new there?
4. Find the link that creates the pattern: page, element, `href`.
   ```
   scripts/links/extract_links.py --crawl crawl --to "https://example.com/events?month=2031-07"
   ```
5. Measure the effect: share of verified Googlebot requests.
   ```
   scripts/logs/analyze_logs.py access.log --site https://example.com --fetch-ranges --view kinds
   ```
6. Check whether some URLs of the pattern earn clicks. These need an exception.

## Tools

- `crawl_site.py --max-per-pattern`: stops at each pattern and reports what it skipped.
- `detect_parameters.py`: parameters with number of values and URLs.
- `extract_links.py --to`: the page and element that create the pattern.
- `analyze_logs.py`: how much crawling the pattern really costs.

## Evidence to collect

Pattern with example chain, number found and estimated, linking element, share in the logs, clicks of the pattern.

## Confirming the root cause

Following the element creates a new URL with every step while the content repeats. Without the element, a crawl on staging ends.

## Recommended solution

| Trap | Solution |
|---|---|
| Filters | Disallow, form or button instead of links, landing pages for demand |
| Calendar | Limit to months with events, 404 outside |
| Relative links | Start with `/`, or full URLs |
| Session IDs | Cookies |
| Sorting, view | No crawlable link, disallow |
| Search | Disallow, do not link results |
| Wildcard | 404 for unknown paths |
| Tracking | Measure with events or data attributes |

Order: first remove the links, then block. If the URLs are indexed: noindex, wait, then block.

## Developer implementation

```robots
User-agent: *
Disallow: /*?*sort=
Disallow: /*?*view=
Disallow: /events?month=
Allow: /events?month=2026-
Allow: /events?month=2027-
```

The longer `Allow` rules win for the current years. More patterns: [robots-and-sitemaps.md](../implementation/robots-and-sitemaps.md).

## Validation procedure

1. `parse_robots.py --proposed` against important URLs: none blocked.
2. The same crawl now ends by itself.
3. Logs: requests to the pattern fall within days.
4. "Discovered - currently not indexed" falls slowly, over months. Old addresses remain known for a long time.

## Potential risks

Too broad patterns hit useful pages (`Disallow: /*?` also blocks pagination). Blocked pages pass on no links: check that products remain reachable in other ways.

## Rollback procedure

Restore the old robots.txt and template. The file is read again within 24 hours.

## Prevention strategy

Every new filter, calendar or sort option needs a decision about crawlability before release. Monthly crawl with alert when `skipped` rises.
