# Tool directory

Read this to choose a source of evidence, or when a tool the user expects is not available. Prices, limits and plan names were read on 2026-12-22 and change often: confirm them before a purchase decision.

## Rules for choosing

1. **Start from the question, not from the tool.** One decisive check beats three dashboards.
2. **Use the source that owns the fact.** Index status comes from Search Console, crawler visits from logs, user experience from field data. A crawler can only say what it saw itself.
3. **Never assume a paid tool.** Ask what the user has. Everything in the standard audit works with the scripts of this skill and free tools.
4. **Name the source in every finding**, with its date and its limits (sample, row limit, lab or field).
5. **Two tools disagree?** Compare user agent, date, rendering, device, location and URL variants before calling one of them wrong.

## Question to tool

| Question | First choice | Without access or budget |
|---|---|---|
| Is this URL indexed, and which canonical did Google choose? | URL Inspection in [Search Console](google-search-console.md) | Not answerable with certainty. A `site:` search is only a hint |
| Why are many URLs not indexed? | Page indexing export plus `compare_crawl_gsc.py` | `classify_indexability.py` shows technical barriers, not Google's decision |
| What does the site send to a crawler? | `crawl_site.py`, or [Screaming Frog](screaming-frog.md) and [Sitebulb](sitebulb.md) | [curl](command-line.md#curl) for single URLs |
| What does a page contain after JavaScript has run? | URL Inspection live test, `compare_rendered.py` | [Browser DevTools](browser-devtools.md) |
| Is it slow for real users? | [CrUX and PageSpeed Insights](pagespeed-insights.md) | Own measurements with the web-vitals library. A lab test is not a replacement |
| Why is it slow? | [DevTools Performance panel](browser-devtools.md#devtools-performance-panel), Lighthouse | WebPageTest |
| Does Googlebot visit the page? | [Access logs](command-line.md#server-access-logs) with `analyze_logs.py` | Crawl stats and the last crawl date in Search Console |
| Is this visitor really Googlebot? | `verify_bots.py` (reverse and forward DNS, published IP ranges) | `nslookup` by hand |
| Is the markup eligible for a rich result? | [Rich Results Test](markup-validators.md#rich-results-test) | `validate_structured_data.py` |
| Where do I get correct markup? | `generate_jsonld.py`, see [schema-generation.md](../workflows/schema-generation.md) | SEO plugin of the CMS |
| Is the markup valid at all? | [Schema Markup Validator](markup-validators.md#schema-markup-validator) | `extract_jsonld.py` |
| What changed since the last release? | `compare_crawls.py` | Crawl comparison of a commercial crawler |
| Did visibility change, and for which pages? | Performance report, `fetch_search_analytics.py --compare-previous` | Third-party estimates from [SEO platforms](seo-platforms.md): direction only, never as traffic numbers |
| Is the whole market shrinking? | [Google Trends](seo-platforms.md#google-trends) | Last year's data in Search Console |
| Is Bing affected as well? | [Bing Webmaster Tools](bing-webmaster-tools.md) | Bingbot in the access logs |
| Millions of URLs? | [Cloud crawlers](cloud-crawlers.md) | Sitemaps, logs and a sample per template |

## What a tool can prove

| Source | Proves | Does not prove |
|---|---|---|
| Own crawl | What the server answered this client at this time | What Google received, crawled or indexed |
| Rendered DOM in a local browser | That content depends on JavaScript | That Google rendered the same: its renderer has other limits |
| Search Console | What Google recorded, up to the date shown | Cause. A status is a symptom |
| Verified log entries | That Googlebot requested the URL and which status it got | That the page was rendered or indexed |
| Field data (CrUX) | Experience of real Chrome users over 28 days | The effect of yesterday's release |
| Lab data | A reproducible bottleneck | That users are affected |
| Validators | Syntax and eligibility | That a rich result will appear |
| Third-party index, visibility or authority scores | A trend in the provider's own data | Google rankings, traffic or a ranking factor |

## All tools

| Tool | Cost | Access needed | Document |
|---|---|---|---|
| Google Search Console | Free | Verified property, or permission from its owner | [google-search-console.md](google-search-console.md) |
| Bing Webmaster Tools | Free | Verified site | [bing-webmaster-tools.md](bing-webmaster-tools.md) |
| Rich Results Test, Schema Markup Validator | Free | Public URL or code | [markup-validators.md](markup-validators.md) |
| PageSpeed Insights, Lighthouse, Chrome UX Report, WebPageTest | Free; WebPageTest API paid | Public URL; API key for automation | [pagespeed-insights.md](pagespeed-insights.md) |
| Chrome DevTools with the Performance panel, rendering inspection | Free | A Chromium browser | [browser-devtools.md](browser-devtools.md) |
| Screaming Frog SEO Spider | Free up to 500 URLs, then a licence per year | Desktop installation | [screaming-frog.md](screaming-frog.md) |
| Sitebulb | Paid, 14-day trial | Desktop installation or cloud account | [sitebulb.md](sitebulb.md) |
| JetOctopus, Oncrawl, Lumar | Paid | Account; log access for the full benefit | [cloud-crawlers.md](cloud-crawlers.md) |
| Ahrefs, Semrush, DataForSEO, Google Trends, Data Studio (Looker Studio) | Mixed | Account; property for connectors | [seo-platforms.md](seo-platforms.md) |
| curl, wget, DNS utilities, header inspection, access logs, CDN dashboards | Free | Terminal; server or CDN access | [command-line.md](command-line.md) |
| Claude Code, Python, custom crawlers, MCP servers, API collection, audit pipelines | Free to set up | Keys per service | [automation.md](automation.md) |

## When a source is missing

Say it, and continue with what is available:

> Search Console was not available. The audit shows which URLs *can* be indexed, not which *are*. To close the gap: export "Page indexing" and "Performance > Pages", or grant restricted access.

`run_audit.py` writes this list of missing sources into every report. Do not replace a missing source with an estimate.
