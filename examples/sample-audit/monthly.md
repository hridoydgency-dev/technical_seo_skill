# Monthly technical monitoring

**Site:** https://shop.example.com/  
**Data collected:** 2026-12-22T09:00:00+00:00  
**URLs crawled:** 28  

Previous period: 2026-12-01T09:00:00+00:00.

## New issues

| title | before | after | priority |
|---|---|---|---|
| Pages carry noindex | 0 | 3 | Medium |
| Indexable pages are missing from the sitemaps | 0 | 1 | Low |

## Resolved issues

| title | before | after | priority |
|---|---|---|---|
| Internal links point to error pages | 1 | 0 | Medium |
| Canonicals point to pages with different content | 6 | 0 | High |
| Many different pages share one canonical | 6 | 0 | Critical |
| Structured data values have the wrong format | 6 | 0 | Medium |

## Issues that grew or reached other pages

| title | before | after | newly affected | priority |
|---|---|---|---|---|
| Sitemap lists URLs that cannot be indexed | 6 | 3 | 3 | Medium |
| Pages have very little main content | 13 | 14 | 1 | Medium |
| Pages have no meta description | 11 | 12 | 1 | Low |
| Structured data could be more complete | 6 | 7 | 1 | Low |

## Not checked again

These earlier issues are neither open nor solved.

- **Pages without an internal link:** 1 of 1 URL(s) can no longer be indexed, for example https://shop.example.com/guides/leather-types, and this check covers indexable pages only. If that was the plan, the issue is settled. If not, it is hidden, not fixed.

## Regressions

| url | field | before | after |
|---|---|---|---|
| https://shop.example.com/guides/boot-care | state | indexable | noindex |
| https://shop.example.com/guides/leather-types | state | indexable | noindex |
| https://shop.example.com/guides/resoling | state | indexable | noindex |

## Crawl and indexability trend

| measure | previous | current |
|---|---|---|
| URLs crawled | 27 | 28 |
| Pages that load | 22 | 24 |
| Indexable pages | 16 | 21 |
| Median response time (ms) | 140 | 140 |
| indexable | 16 | 21 |
| canonicalized | 6 | 0 |
| redirect | 3 | 3 |
| client error | 2 | 1 |
| noindex | 0 | 3 |

## Performance

No performance data was supplied for this period.

## Next actions

1. Find out for each regression above whether it was intended.
2. Several indexable URLs have identical content (High): Choose one URL per piece of content. Redirect the others, or canonicalize them if they must stay reachable.
3. Sitemap lists URLs that cannot be indexed (Medium, new or grown): List only canonical, indexable URLs, or remove the directive if the page should rank.
4. Pages have very little main content (Medium, new or grown): Judge the page, not the word count: complete it, merge it with a stronger page, or keep it out of the index.
5. Pages carry noindex (Medium, new or grown): Confirm with the page owner whether each group should be in search. Remove the directive at its source for the pages that should.

## Limits of this analysis

- The crawl reads raw HTML without running JavaScript. Use scripts/rendering/compare_rendered.py where content depends on scripts.
- Not supplied: Search Console (needed for indexing status and Google-selected canonicals).
- Not supplied: Field performance data (needed for Core Web Vitals).
- Not supplied: Access logs (needed to see what Googlebot requests).
- Priorities are estimates from a documented scoring rule, not measurements of ranking effect.
