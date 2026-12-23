# Cloud crawlers: JetOctopus, Oncrawl, Lumar

Read this for sites with hundreds of thousands of URLs or more, when crawl, logs and Search Console have to be joined at scale, or when the user already has one of these accounts.

## Contents

- [When a cloud crawler is worth it](#when-a-cloud-crawler-is-worth-it)
- [JetOctopus](#jetoctopus)
- [Oncrawl](#oncrawl)
- [Lumar](#lumar)
- [Work with their data in this skill](#work-with-their-data-in-this-skill)
- [Questions before buying](#questions-before-buying)

## When a cloud crawler is worth it

Yes, if at least two of these are true: more than about 500,000 URLs, continuous log analysis is needed, several people work with the data, releases must be monitored automatically. Otherwise a desktop crawler, logs with `analyze_logs.py` and Search Console by directory answer the same questions.

Statements about features come from the vendors' own sites, read on 2026-12-22. None of the three was tested for this skill.

## JetOctopus

**Purpose.** Cloud platform that joins crawl, server logs, Search Console and GA4 for large sites.

**Best for.** Crawl budget questions on large shops and marketplaces, continuous log monitoring, visits of AI crawlers.

**Key features.** Crawler with JavaScript rendering, log analyser with direct log integration, joined tables of crawl, logs and Search Console, alerts, Looker Studio connector, API and MCP server in the listed plans.

**Data.** URLs with crawl state, bot visits, clicks and impressions in one table.

**Limits.** Paid. Plans are measured in crawled pages and log lines per month. Results depend on complete logs: requests that a CDN answers from its cache are missing unless the CDN's logs are connected.

**Access.** Account; log delivery from the server or CDN; Search Console permission.

**Workflow.**
1. Connect logs first, because they need time to accumulate.
2. Crawl with the smartphone user agent, rendering only for templates that need it.
3. Segment by template and importance.
4. Look for overlaps: indexable but never visited; often visited but not indexable; visited but without impressions.
5. Take 20 URLs per segment and confirm the pattern by hand.

**Export.** Tables as CSV or to Google Sheets, connector for dashboards.

**Automation.** Scheduled crawls, API, MCP server for assistants such as Claude.

**Without it.** `crawl_site.py`, `analyze_logs.py --crawl` and `compare_crawl_gsc.py` on a sample per template.

## Oncrawl

**Purpose.** Cloud platform for crawl, log and search data with a focus on analysis across sources.

**Best for.** Enterprise sites, data teams that want raw data, studies on which factors go together with crawling and visits.

**Key features.** Crawler with rendering, log analysis for search and AI bots, own segmentation, crawl over crawl comparison, ready-made dashboards, API, MCP server.

**Data.** Crawl fields per URL, bot hits, Search Console and analytics values, links.

**Limits.** Paid, usually by contract. Cross-analysis shows correlation: "pages with more inlinks are crawled more often" is not yet a cause.

**Access.** Account; log upload or connection; Search Console and analytics permission.

**Workflow.**
1. Define segments (template, depth, stock, age) before the first crawl.
2. Compare crawled, visited by Googlebot and visited by people per segment.
3. Derive a hypothesis, test it on one segment, measure again.

**Export.** CSV, API, connection to own data stores.

**Automation.** API for starting crawls and reading results, scheduled crawls.

**Without it.** The same comparison with `compare_crawl_gsc.py --by directory` and `analyze_logs.py --view directories`.

## Lumar

**Purpose.** Cloud platform for website quality in large organisations, formerly DeepCrawl. Covers technical SEO, accessibility and speed.

**Best for.** Many domains or teams, governance, checks before each release.

**Key features.** Large crawls with rendering, health scores, monitoring with alerts, dashboards over many domains, tests in the release pipeline, GraphQL API.

**Data.** URLs, issues by category, trend per domain and segment.

**Limits.** Paid, by contract. Health scores condense very different problems into one number: always open the report behind it.

**Access.** Account; optional connections to Search Console, analytics and logs.

**Workflow.**
1. One project per domain or market with the same settings, so that values can be compared.
2. Alerts only for changes that need an action: noindex on key templates, share of 5xx, canonical changes.
3. Block a release only for a short list of tests that never give false alarms.

**Export.** CSV, API, connectors for dashboards.

**Automation.** API (GraphQL), scheduled crawls, tests in the build pipeline.

**Without it.** `run_audit.py --fail-on critical`, `classify_indexability.py --expect-indexable` and `parse_robots.py --expect-allowed` in the pipeline, `compare_crawls.py` after each release ([regression-monitoring.md](../workflows/regression-monitoring.md)).

## Work with their data in this skill

1. Export the URL table as CSV.
2. Rename the columns to `URL`, `Status Code`, `Title`, `Canonical`, `Meta Robots`, `Crawl Depth` and `Inlinks` where they differ.
3. Pass the file to `--crawl`. Large files are read completely into memory: filter to one segment if there are more than about a million rows.
4. State in the report that the crawl came from the platform, with date and settings.

## Questions before buying

- Which decision will be better with it, and who will act on the findings?
- Can logs be delivered automatically, and does data protection allow it (IP addresses are personal data in many countries)?
- How many URLs and log lines per month really occur? Count them first with `extract_sitemap.py` and one day of logs.
- Can all raw data be exported at the end of the contract?
