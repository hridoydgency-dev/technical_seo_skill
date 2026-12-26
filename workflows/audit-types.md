# Audit types: scope, commands, references

Read this when the user asks for a specific kind of audit. Each row names the smallest set of steps that gives a reliable answer. All types end like the [full audit](full-audit.md): root cause, priority, recommendation, validation, limits.

## Contents

- [Overview](#overview)
- [Focused audits](#focused-audits)
- [Enterprise audit](#enterprise-audit)
- [WordPress audit](#wordpress-audit)
- [Search Console audit](#search-console-audit)

## Overview

| # | Audit | Use this | Minimum data |
|---|---|---|---|
| 1 | Full technical audit | [full-audit.md](full-audit.md) | URL |
| 2 | Quick audit | [quick-audit.md](quick-audit.md) | URL |
| 3 | Indexability | [indexing-investigation.md](indexing-investigation.md), below | URLs, better with exports |
| 4 | Crawlability | Below | URL, better with logs |
| 5 | Sitemap | Below | URL |
| 6 | robots.txt | Below | URL |
| 7 | Canonical | Below | URL, URL Inspection for Google's choice |
| 8 | Redirect | Below | URL or map |
| 9 | JavaScript SEO | [javascript-audit.md](javascript-audit.md) | One URL per template |
| 10 | Core Web Vitals | Below | URLs, API key or manual export |
| 11 | Structured data | Below | URL |
| 12 | International SEO | Below | URL of each version |
| 13 | Ecommerce | [ecommerce-audit.md](ecommerce-audit.md) | URL, assortment figures |
| 14 | WordPress | Below | URL, better with admin access |
| 15 | Migration | [migration-audit.md](migration-audit.md) | Old and new URLs |
| 16 | Enterprise | Below | Exports, logs |
| 17 | Technical regression | [regression-monitoring.md](regression-monitoring.md) | Two crawls |
| 18 | Search Console | Below | Exports or API access |

## Focused audits

Commands that need `--crawl crawl` expect a crawl first:

```
scripts/crawler/crawl_site.py --url https://example.com --out-dir crawl --sitemap
```

### Indexability

```
scripts/indexability/classify_indexability.py --crawl crawl --by-directory
scripts/sitemap/compare_sitemap_crawl.py --crawl crawl
```

Question to answer: which pages *should* be indexable and are not, and the reverse? Reference: [crawlability-indexability.md](../references/crawlability-indexability.md).

### Crawlability

```
scripts/robots/parse_robots.py --site https://example.com --test-file key-pages.txt
scripts/urls/detect_parameters.py --crawl crawl
scripts/links/find_orphans.py --crawl crawl --site https://example.com
scripts/logs/analyze_logs.py access.log --site https://example.com --crawl crawl --fetch-ranges
```

Question: do crawlers reach the important pages quickly, and how much effort goes elsewhere? References: [technical-crawling.md](../references/technical-crawling.md), [url-architecture.md](../references/url-architecture.md), [log-file-analysis.md](../references/log-file-analysis.md).

### Sitemap

```
scripts/sitemap/validate_sitemap.py --site https://example.com --check-urls --sample 300
scripts/sitemap/compare_sitemap_crawl.py --crawl crawl --check-missing 100
```

Question: does the sitemap contain exactly the canonical, indexable pages, with honest dates? Reference: [technical-crawling.md](../references/technical-crawling.md).

### robots.txt

```
scripts/robots/parse_robots.py --site https://example.com --test-file key-pages.txt
```

Test for Googlebot, Bingbot and the crawlers the user cares about (`--agent`). Check all hosts and subdomains. Question: is anything blocked that should be found, and is anything blocked in the belief that this removes it from search? References: [crawlability-indexability.md](../references/crawlability-indexability.md), for AI crawlers [ai-search-discoverability.md](../references/ai-search-discoverability.md).

### Canonical

```
scripts/canonical/check_canonicals.py --crawl crawl --fetch-targets 200
scripts/redirects/check_host_variants.py --site https://example.com
scripts/metadata/find_duplicates.py --crawl crawl --field content
```

Question: do canonical, links, sitemap, redirects and hreflang name the same URL? And does Google agree (URL Inspection)? Reference: [canonicalization.md](../references/canonicalization.md).

### Redirect

```
scripts/redirects/check_host_variants.py --site https://example.com
scripts/redirects/trace_redirects.py --url-file old-urls.txt
scripts/links/find_broken_links.py --crawl crawl --check-missing 200
```

Question: does each old URL reach an equivalent page in one permanent hop? Reference: [http-status-redirects.md](../references/http-status-redirects.md).

### Core Web Vitals

```
scripts/performance/psi_report.py --url-file landing-pages.txt --strategy both --save-raw psi
scripts/performance/crux_report.py --origin https://example.com --history
```

Question: which metric fails for real users, on which template, because of which part? Lab values explain, field values decide. Reference: [core-web-vitals.md](../references/core-web-vitals.md).

### Structured data

```
scripts/structured-data/validate_structured_data.py --crawl crawl
scripts/structured-data/extract_jsonld.py --crawl crawl --type Product
```

Question: which features are the pages eligible for, does the markup match the visible page, and are there several generators? Confirm with the Rich Results Test. To write or repair the markup: [schema-generation.md](schema-generation.md). Reference: [structured-data.md](../references/structured-data.md).

### International SEO

```
scripts/hreflang/check_hreflang.py --crawl crawl --fetch-targets 200
scripts/canonical/check_canonicals.py --crawl crawl
```

Crawl every version. For separate domains, one crawl per domain and `--fetch-targets` for the partner pages. Question: do visitors from each country land on their version (Performance report by country)? Reference: [international-seo.md](../references/international-seo.md).

## Enterprise audit

More than about 50,000 URLs, several teams, several systems.

1. **Do not crawl first.** Start with sitemaps, Search Console per directory, logs, and existing exports.
2. **Segment** by template and by responsible team. Findings without an owner are not implemented.
3. **Sample** 200 to 300 URLs per template. State the sample size with every number.
4. **Logs are mandatory** for statements about crawl budget.
5. **Look for governance problems** behind faults: no release checks, robots.txt edited by hand, redirects in five systems, no owner for templates.
6. **Report by theme** (indexing control, templates, performance, process) with a plan per quarter. Developer tickets per team.
7. **Agree on crawl rate** and window with the operators.

Exports from Screaming Frog, Sitebulb, Lumar, Oncrawl or JetOctopus: [tool-directory.md](../tools/tool-directory.md).

## WordPress audit

```
scripts/run_audit.py --url https://example.com --out-dir audit --audit-type wordpress
```

Then, in this order: site address and permalinks, "Discourage search engines", which plugin prints metadata (only one), sitemap source, archives (author, date, tag, attachment), theme output (`wp_head`, H1, markup), page builder, caching layers, WooCommerce. With admin access, read Site Health and the plugin list. Isolate plugin conflicts on staging, never on the live site. Reference: [wordpress-seo.md](../references/wordpress-seo.md).

## Search Console audit

| Report | Question | Script |
|---|---|---|
| Page indexing | Which reasons grow, for which template? | `compare_crawl_gsc.py --not-indexed` |
| Performance | Which pages and queries changed? | `fetch_search_analytics.py --compare-previous` |
| Sitemaps | Read, how many URLs, which reasons for submitted pages? | `validate_sitemap.py` |
| URL Inspection | Selected canonical, last crawl, rendered page | `inspect_urls.py` |
| Core Web Vitals | Which URL groups? | `crux_report.py` |
| Enhancements | Invalid items, since when? | `validate_structured_data.py` |
| Crawl Stats | Host status, response time, response types | `analyze_logs.py` |
| Manual actions, Security issues | Anything at all? | None, look first |
| Links | Pages with external links that return errors | `check_status.py` |

Access, exports and limits: [google-search-console.md](../tools/google-search-console.md).
