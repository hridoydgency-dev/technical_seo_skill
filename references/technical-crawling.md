# Technical crawling and discovery

Read this for XML and HTML sitemaps, internal link graphs, crawl depth, orphan pages, crawl traps, and for comparing sitemap, crawl, Search Console and analytics.

## Contents

- [Concept](#concept)
- [How it works](#how-it-works): links, sitemaps, depth and link score, large sites
- [SEO implications](#seo-implications)
- [Common problems](#common-problems)
- [Diagnostic method](#diagnostic-method): compare five sources
- [Tools](#tools)
- [Implementation](#implementation)
- [Validation](#validation)
- [Troubleshooting](#troubleshooting)
- [Prevention](#prevention)

## Concept

Search engines find URLs through links and sitemaps. Links also carry context (anchor text) and show which pages the site itself treats as important. A sitemap only says that a URL exists and when it changed.

A healthy site gives the same answer in every source: the pages it links to, lists, wants indexed and earns traffic with are the same pages. Differences between the sources are the findings.

## How it works

### Links

- Google follows `<a href="...">` with a resolvable URL. It does not follow `onclick`, `<span data-href>`, `<button>`, `javascript:` or form submissions.
- Anchor text comes from the text, else the `title` attribute, and for image links from `alt`.
- `rel="nofollow"`, `sponsored` and `ugc` are hints. They do not keep a URL out of the index.
- Every page that matters needs at least one internal link from another indexable page.

### XML sitemaps

| Rule | Detail |
|---|---|
| Size | 50,000 URLs or 50 MB uncompressed per file, 50,000 sitemaps per index, no nested indexes |
| Content | Only canonical, indexable URLs that return 200 |
| `lastmod` | Used only if it is consistently accurate. It should change when the main content, structured data or links change, not with every build |
| `priority`, `changefreq` | Ignored by Google |
| Location | A sitemap covers its own folder and below, unless it is submitted in Search Console or named in robots.txt |
| Extensions | Images, video, news (only articles from the last two days, at most 1,000), hreflang |

Submission is a hint. A sitemap helps large, new and weakly linked sites most. A site with fewer than about 500 well-linked pages may do without.

**Segment by template, not by count.** Files such as `products-boots.xml`, `categories.xml` and `guides.xml` let you read the indexing rate per page type in Search Console. That turns "62% indexed" into "guides 97%, filters 8%".

### HTML sitemaps

An HTML sitemap is an ordinary page with links. It helps when the navigation cannot reach a section. On a site with working navigation it adds little. It should be a stopgap, not the reason a page is found.

### Depth, link score and link graph

- **Click depth** is the shortest path from the home page. Four or more clicks for an important page is a warning, not a rule.
- **Link score** in `extract_links.py --summary` is a PageRank-like value from 0 to 100 *within one crawl*. Use it to compare pages of the same site. It is not a Google metric.
- Navigation links reach every page and say little about priority. Links in the main content say more.

### Large sites

- Crawl a sample per template first (`--max-per-pattern 50`), then the sections with findings in full.
- Split sitemaps and Search Console properties by section, because the page indexing report shows 1,000 examples per reason.
- Combine the crawl with logs: a crawler shows what is reachable, logs show what Google visits.

## SEO implications

- An important page without internal links depends on a sitemap alone and carries no signal about its role.
- Sitemaps full of redirects and errors make `lastmod` and the whole file less credible, and they hide real problems in the reports.
- Traps can keep a crawler busy in worthless URLs for weeks while new products wait.

## Common problems

| Problem | Signal | Root causes to test |
|---|---|---|
| Sitemap lists URLs that redirect, fail or carry noindex | `sitemap_non_200`, `sitemap_not_indexable` | Generator reads the database, not the published state. Cached file |
| Indexable pages missing from the sitemap | `sitemap_missing_pages` | New post type not enabled, generation job fails |
| Orphan pages | Known from sitemap, analytics or Search Console, no internal link | Removed from navigation, landing pages, search-only products |
| Deep pages | Important page at depth 5 or more | Pagination as the only path, missing hub pages |
| Crawl trap | Same path pattern with thousands of URLs | Filters, calendar, relative links such as `href="page/2"` |
| Links that are none | `link_uncrawlable` | JavaScript components without `href` |
| Every `lastmod` identical | `sitemap_defect` | Generator prints the build date |
| Sitemap not named in robots.txt | `sitemap_undeclared` | Never added. Matters only for engines where it was not submitted |

## Diagnostic method

### Compare five sources

Collect, normalize (same protocol, host, slash style) and join them on the URL:

| Source | Shows | How to get it |
|---|---|---|
| A. Sitemaps | What the site declares | `scripts/sitemap/extract_sitemap.py --site https://example.com` |
| B. Crawl | What can be reached through links | `scripts/crawler/crawl_site.py --url https://example.com --out-dir crawl` |
| C. Search Console: indexed | What Google kept | Page indexing report, "View data about indexed pages", export |
| D. Search Console: not indexed, per reason | What Google knows and left out | Export of each reason |
| E. Analytics landing pages, or the Performance report | What earns visits | GA4 landing page report, Pages table |

```
scripts/sitemap/compare_sitemap_crawl.py --crawl crawl --check-missing 100
scripts/links/find_orphans.py --crawl crawl --site https://example.com --known gsc=indexed.csv --landing-pages ga4.csv
scripts/gsc/compare_crawl_gsc.py --crawl crawl --indexed indexed.csv --not-indexed "Discovered - currently not indexed=discovered.csv" --performance pages.csv
```

| Sitemap | Crawl | Indexed | Visits | Reading | Action |
|---|---|---|---|---|---|
| yes | yes | yes | yes | Healthy | None |
| yes | yes | no | no | Eligible, Google declined | [crawled-not-indexed](troubleshooting/crawled-not-indexed.md) |
| yes | no | yes | any | Orphan with value | Add contextual links |
| yes | no | no | no | Orphan, or outdated entry | Request it: status decides |
| no | yes | yes | yes | Sitemap has a gap | Fix the generator |
| no | yes | yes | no | Possible bloat | Judge the template |
| no | no | yes | yes | Forgotten page that earns traffic | Link it or redirect it with care |
| no | no | yes | no | Leftover: old URL, parameter, other version | Redirect, canonicalize or let it drop |
| no | no | no | yes | Tagged URL, app traffic, wrong analytics filter | Clean the data first |

Two traps in the comparison itself: exports stop at 1,000 examples, so absence from an export proves nothing on large sites. And a crawl that hit its limit makes linked pages look like orphans.

### Examine the link graph

1. List pages by link score and compare with the list of important pages.
   ```
   scripts/links/extract_links.py --crawl crawl --summary
   ```
2. For each important page with a low score, list who links to it and with which anchor.
   ```
   scripts/links/extract_links.py --crawl crawl --to https://example.com/services/resoling
   ```
3. Look for elements that seem to be links but give crawlers no URL.
   ```
   scripts/links/extract_links.py --crawl crawl --uncrawlable
   ```

### Recognise a crawl trap

Stop the crawl when the number of queued URLs grows faster than the number of crawled ones. In `crawl.json`, `skipped` counts URLs beyond the limit per pattern. A single pattern with hundreds of skipped variations is the trap. Then confirm that two of its URLs show the same content.

## Tools

| Task | Free | Paid alternative |
|---|---|---|
| Crawl up to a few thousand pages | `scripts/crawler/crawl_site.py`, Screaming Frog free mode (500 URLs) | Screaming Frog licence, Sitebulb |
| Crawl millions of pages | Sampling plus logs | Lumar, Oncrawl, JetOctopus |
| Sitemap check | `scripts/sitemap/validate_sitemap.py --check-urls` | Any crawler in list mode |
| Discovery source of one URL | URL Inspection | none |

## Implementation

A sitemap index split by template:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <sitemap>
    <loc>https://www.example.com/sitemaps/products-1.xml</loc>
    <lastmod>2026-12-18T09:30:00+01:00</lastmod>
  </sitemap>
  <sitemap>
    <loc>https://www.example.com/sitemaps/guides.xml</loc>
    <lastmod>2026-12-02T14:05:00+01:00</lastmod>
  </sitemap>
</sitemapindex>
```

A component that works for people, keyboards and crawlers. The script enhances the link, it does not replace it:

```html
<a class="card" href="/services/resoling/">Boot resoling</a>
```

Generators for the common platforms, hreflang and image sitemaps: [implementation/robots-and-sitemaps.md](implementation/robots-and-sitemaps.md).

**Internal linking that carries weight:** link from pages with authority to pages with commercial value, in the main content, with an anchor that names the target. One relevant sentence on a strong guide beats a block of forty footer links.

## Validation

- `validate_sitemap.py --check-urls` reports every checked URL as ok.
- `compare_sitemap_crawl.py` lists no redirect, error or noindex in the sitemap.
- Former orphans show at least one inlink from an indexable page, and a sensible depth.
- After two to four weeks, the sitemap filter in the page indexing report shows a higher indexed share for the template. That is Google's decision, so report it as an observation.

## Troubleshooting

| Observation | Likely cause | Check |
|---|---|---|
| "Couldn't fetch" for a sitemap that opens in the browser | Firewall or bot rule, wrong content type, robots.txt | Live test of the sitemap URL, server log |
| Sitemap says "Success", discovered pages stay at 0 | Wrong namespace, URLs of another host | `validate_sitemap.py` |
| Script reports orphans that are linked | Links appear only after JavaScript, or the crawl was cut short | `compare_rendered.py`, crawl limits |
| Crawl finds far fewer pages than the CMS has | Navigation needs JavaScript, nofollow, login | `extract_links.py --uncrawlable` |
| Sitemap has more URLs than the site has pages | Attachment pages, variants or tags are listed | Group the sitemap by directory |

## Prevention

- Generate sitemaps from the same rule that decides canonical and noindex, so they cannot disagree.
- Run `validate_sitemap.py --check-urls --fail-on medium` weekly.
- Make "which existing pages link to it" part of the checklist for every new page.

Sources: [sources.md](sources.md), section "Sitemaps, URLs, links and facets".
