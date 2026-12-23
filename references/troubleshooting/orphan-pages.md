# Orphan pages

Issue codes: `orphan_candidate`, `gsc_indexed_not_in_crawl`, `regression_links`. Background: [technical-crawling.md](../technical-crawling.md).

## Definition

A page exists and returns 200, but no other page of the site links to it. It is known only from sitemap, Search Console, analytics, logs or external links. Not every orphan is a fault: campaign pages are often meant to be unlinked.

## Common symptoms

- Pages with visits that a crawl does not find.
- URLs in the sitemap without inlinks.
- Rankings fall slowly after a navigation change.

## Potential root causes

| Hypothesis | Typical evidence | Test that decides |
|---|---|---|
| Removed from navigation or lists | Earlier crawl had links | `compare_crawls.py` |
| Created without a link | New landing page | Date, author |
| Only linked by script | Rendered DOM has the link | `compare_rendered.py` |
| Linked only from excluded pages | noindex, nofollow, blocked | State of the linking pages |
| Leftover of the old site | Old design, old date | Look at it |
| Intended | Campaign, print code | Ask |
| Crawl incomplete | Page or depth limit reached | `crawl.json` |
| Address variant | Same page with slash or parameter is linked | Normalize |

## Data required

Complete crawl, sitemaps, Search Console exports (indexed pages, Performance), analytics landing pages, logs if possible.

## Diagnostic steps

1. Check that the crawl is complete. `crawl.json` must say so.
2. Compare all known sources with the linked pages.
   ```
   scripts/links/find_orphans.py --crawl crawl --site https://example.com --known indexed=indexed.csv --known clicks=pages.csv --landing-pages ga4.csv
   ```
3. Request the candidates: which return 200 and are indexable?
4. Remove variants of linked pages.
5. Add clicks, conversions and external links, and sort by them.
6. Decide per page or group: integrate, merge, leave, remove.

## Tools

- `find_orphans.py`: combines sitemap, Search Console, analytics and own lists with the crawl.
- `extract_links.py --to`: proves that no link exists.
- `compare_crawls.py`: former links that a release removed.

## Evidence to collect

URL, status, source from which it is known, clicks, external links, former links, proposal for the linking page.

## Confirming the root cause

Complete crawl without a link, rendered DOM checked, and the change that removed the link found, or the publishing process that never sets one.

## Recommended solution

| Case | Solution |
|---|---|
| Valuable page | Links from hub and two or three related pages, breadcrumb |
| Similar page exists | Merge, 301 |
| Outdated, with visits or links | 301 to the closest equivalent |
| Outdated, without value | 410, remove from the sitemap |
| Campaign page | Leave, noindex if it duplicates another page |

## Developer implementation

Automatic lists prevent orphans: related items by category, "newest" lists, HTML overviews per topic. A build or cron report lists published pages without inlinks. Example for WordPress: [php-wordpress.md](../implementation/php-wordpress.md).

## Validation procedure

1. New crawl finds the pages with depth 3 or less.
2. `extract_links.py --to` shows links with meaningful anchors from indexable pages.
3. After four to eight weeks: compare crawl date and impressions.

## Potential risks

Mass linking of unimportant pages dilutes the structure. Removing pages without a check for links and clicks loses value.

## Rollback procedure

Remove the new links again. For deleted pages: restore from the backup.

## Prevention strategy

Before navigation changes, list which pages lose links (`compare_crawls.py` between live and staging). Publishing rule: no page without at least one inlink.
