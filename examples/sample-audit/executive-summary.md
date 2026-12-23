# Technical SEO: executive summary

**Site:** https://shop.example.com/  
**Data collected:** 2026-12-01T09:00:00+00:00  
**URLs crawled:** 27  

## Overall findings

- 15 open issue types: 1 critical, 2 high, 7 medium, 5 low.
- 16 of 22 pages that load (73%) can technically be indexed. Whether Google has indexed them is a separate question that needs Search Console.

## Top problems

1. **Many different pages share one canonical** (Critical, 6 of 22 checked URLs, verified issue)  
   If Google follows the tag, all these pages disappear from search in favour of one. Most affected pages follow the pattern `/boots/{slug}`, which points to one shared cause.
2. **Several indexable URLs have identical content** (High, 9 of 16 checked URLs, verified issue)  
   Google indexes one of them and may not choose the one you want. Most affected pages follow the pattern `/boots/`, which points to one shared cause.
3. **Canonicals point to pages with different content** (High, 6 of 22 checked URLs, verified issue)  
   A canonical is for duplicates. When the content differs Google may ignore it, or this page loses its place in search. Most affected pages follow the pattern `/boots/{slug}`, which points to one shared cause.
4. **Sitemap lists URLs that cannot be indexed** (Medium, 6 of 16 checked URLs, verified issue)  
   The sitemap asks for indexing while the page declines it. Most affected pages follow the pattern `/boots/{slug}`, which points to one shared cause.
5. **Indexable pages share the same title** (Medium, 11 of 16 checked URLs, verified issue)  
   Same titles make pages hard to tell apart and can reveal duplicate pages. Most affected pages follow the pattern `/boots/`, which points to one shared cause.

## What this means for the business

- Google may show a different page than intended, or merge pages that should stand alone.
- Pages compete with copies of themselves or give little reason to be indexed.
- Search engines get an unreliable list of the site's pages.
- Results in search describe pages poorly.
- Rich results may be missing.
- Important pages are harder to find for visitors and crawlers.
- Duplicate addresses dilute signals and use up crawling.
- This analysis does not forecast traffic or rankings. Technical fixes remove obstacles; they do not guarantee indexing or positions.

## Critical recommendations

- **Many different pages share one canonical:** Generate the canonical from each page's own URL.
- **Several indexable URLs have identical content:** Decide first whether colours will get lists of their own. Until then, print /boots/ as canonical on all parameter addresses and take the links to them out of the page.
- **Canonicals point to pages with different content:** Make unique pages self-referencing. Use the canonical only for duplicates.

## Implementation roadmap

Order is an estimate based on priority, effort and risk.

| stage | issue | priority | effort | risk |
|---|---|---|---|---|
| Now | Many different pages share one canonical | Critical | low | low |
| Now | Several indexable URLs have identical content | High | medium | medium |
| Now | Canonicals point to pages with different content | High | medium | low |
| Next | Sitemap lists URLs that cannot be indexed | Medium | low | low |
| Next | Sitemap lists URLs that do not return 200 | Medium | low | low |
| Next | Structured data values have the wrong format | Medium | low | low |
| Next | Internal links point to error pages | Medium | low | low |
| Later | Indexable pages share the same title | Medium | medium | low |
| Later | Pages without an internal link | Medium | medium | low |
| Later | Parameter URLs are indexable | Medium | medium | medium |
| Later | Redirects take several hops | Low | low | low |
| Later | Internal links go through redirects | Low | low | low |
| Later | Temporary redirects where the move looks permanent | Low | low | low |
| Later | Structured data could be more complete | Low | medium | low |
| Later | Pages have no meta description | Low | medium | low |

## Data sources

| name | status | detail |
|---|---|---|
| Crawl | used | 27 URLs, raw HTML |
| robots.txt | used | HTTP 200: Parsed as served. |
| XML sitemaps | used | 1 file(s), 16 URLs |
| Page importance | used | 7 page(s) rated by business value or clicks |
| Search Console | not supplied | needed for indexing status and Google-selected canonicals |
| Field performance data | not supplied | needed for Core Web Vitals |
| Access logs | not supplied | needed to see what Googlebot requests |

## Limits of this analysis

- The crawl reads raw HTML without running JavaScript. Use scripts/rendering/compare_rendered.py where content depends on scripts.
- Not supplied: Search Console (needed for indexing status and Google-selected canonicals).
- Not supplied: Field performance data (needed for Core Web Vitals).
- Not supplied: Access logs (needed to see what Googlebot requests).
- Priorities are estimates from a documented scoring rule, not measurements of ranking effect.
