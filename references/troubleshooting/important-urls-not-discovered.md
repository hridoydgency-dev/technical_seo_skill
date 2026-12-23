# Important URLs not discovered

Issue codes: `link_uncrawlable`, `page_nofollow`, `deep_page`, `sitemap_missing`, `sitemap_missing_pages`, `log_important_not_crawled`. Background: [technical-crawling.md](../technical-crawling.md).

## Contents

[Definition](#definition) · [Common symptoms](#common-symptoms) · [Potential root causes](#potential-root-causes) · [Data required](#data-required) · [Diagnostic steps](#diagnostic-steps) · [Tools](#tools) · [Evidence to collect](#evidence-to-collect) · [Confirming the root cause](#confirming-the-root-cause) · [Recommended solution](#recommended-solution) · [Developer implementation](#developer-implementation) · [Validation procedure](#validation-procedure) · [Potential risks](#potential-risks) · [Rollback procedure](#rollback-procedure) · [Prevention strategy](#prevention-strategy)

## Definition

Google does not know a page that matters ("URL is unknown to Google"), or knows it and has not visited it for a long time. The page itself may be perfect. The way to it is missing.

## Common symptoms

- URL Inspection: "URL is not on Google", "URL is unknown to Google".
- New products or services are missing for weeks.
- Visitors reach the page only through search, filters, sliders or a map.

## Potential root causes

| Hypothesis | Typical evidence | Test that decides |
|---|---|---|
| Links are not links | `onclick`, `button`, `div`, links created on click | `extract_links.py --uncrawlable` |
| Links appear only after rendering | Raw HTML without them | `compare_rendered.py` |
| No internal link at all | In the CMS, not in the navigation | Orphan check |
| Deep in lists | Page 14 of a category | Depth in the crawl |
| Linking pages are noindex, nofollow or blocked | Filter or tag pages as the only path | State of the linking pages |
| Missing in the sitemap | New content type | Sitemap comparison |
| New site without links from outside | Whole domain unknown | Search Console, sitemaps |

## Data required

List of important URLs, crawl, sitemaps, URL Inspection for the examples. Logs if available.

## Diagnostic steps

1. Confirm the state for the important URLs.
   ```
   scripts/gsc/inspect_urls.py --site sc-domain:example.com --url-file important-urls.txt
   ```
2. Who links to them, from where, with which anchor?
   ```
   scripts/links/extract_links.py --crawl crawl --to https://example.com/services/resoling
   ```
3. Find elements that look like links and are none.
   ```
   scripts/links/extract_links.py --crawl crawl --uncrawlable
   ```
4. Compare known pages with linked pages.
   ```
   scripts/links/find_orphans.py --crawl crawl --site https://example.com --known important=important-urls.txt
   ```
5. If links are missing in the raw HTML, check the rendered DOM.
   ```
   scripts/rendering/compare_rendered.py --url https://example.com/services/
   ```
6. Note depth and state of the linking pages.

## Tools

- `inspect_urls.py`: whether Google knows the URL and when it last crawled it.
- `extract_links.py --to` and `--uncrawlable`: real links, and elements that only look like links.
- `find_orphans.py`: known pages without links.
- `compare_sitemap_crawl.py`: gaps between sitemap and crawl.
- `analyze_logs.py --important`: whether crawlers visit the pages at all.

## Evidence to collect

Per important URL: inlinks, depth, sitemap entry, index status, last crawl. For false links: the HTML of the element.

## Confirming the root cause

The page is missing from the crawl that starts at the home page and follows only `<a href>`, and the element that should lead there is identified. After adding one normal link on staging, the crawler finds it.

## Recommended solution

| Cause | Solution |
|---|---|
| False links | `<a href>` with a real address, script only as enhancement |
| No link | Contextual links from the hub and two or three related pages |
| Deep in lists | Subcategories, "popular" and "new" lists, better pagination |
| nofollow on internal links | Remove it |
| Sitemap gap | Extend the generator. In addition to links, not instead of them |
| New site | Submit the sitemap, earn first links from partners and profiles |

## Developer implementation

```html
<!-- before: invisible to crawlers and keyboards -->
<div class="card" onclick="location.href='/services/resoling/'">Boot resoling</div>

<!-- after -->
<a class="card" href="/services/resoling/">Boot resoling</a>
```

Router links in frameworks: [javascript-frameworks.md](../implementation/javascript-frameworks.md).

## Validation procedure

1. New crawl from the home page finds the URL, with the expected depth.
2. `extract_links.py --to` shows the new links with a meaningful anchor.
3. URL Inspection changes to "Discovered" or "Crawled" within days to weeks. Request indexing once for the most important ones.

## Potential risks

Hundreds of links in footers or menus dilute their meaning and burden visitors. Add few, relevant ones.

## Rollback procedure

Links can be removed again without after-effects. Keep the previous template version.

## Prevention strategy

A new page is finished only when it is linked from its hub. Release test: every URL on the list of important pages is found by a crawl with a depth of three.
