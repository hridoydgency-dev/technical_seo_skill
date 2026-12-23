# SEO platforms and data services: Ahrefs, Semrush, DataForSEO, Google Trends, Data Studio

Read this when the user has data from one of these services or asks which one helps with a technical question.

## Contents

- [What third-party data can and cannot say](#what-third-party-data-can-and-cannot-say)
- [Ahrefs](#ahrefs)
- [Semrush](#semrush)
- [DataForSEO](#dataforseo)
- [Google Trends](#google-trends)
- [Data Studio, formerly Looker Studio](#data-studio-formerly-looker-studio)

## What third-party data can and cannot say

- Traffic, visibility and authority numbers of these services are **estimates from their own keyword and link databases**. Quote them as "Ahrefs estimates …", never as the site's traffic. For the user's own site use Search Console and analytics.
- Domain Rating, Authority Score and similar values are not used by Google.
- "Toxic links" are a classification of the tool. Google recommends the disavow file only for a manual action or a serious risk of one. Never disavow because a score is red.
- Their site audits are ordinary crawls. Confirm findings before reporting them.
- Their real strength for technical work: known URLs with links (for redirects after a migration), and a view of sites the user does not own.

## Ahrefs

**Purpose.** Link index and keyword database with a site crawler.

**Best for.** Finding old URLs with external links before a migration, lost links that point to 404 pages, a free cloud crawl of the user's own site.

**Key features.** Site Explorer, Site Audit, Keywords Explorer, Rank Tracker, and *Ahrefs Free* (formerly Ahrefs Webmaster Tools) for verified sites.

**Data.** Backlinks with target URLs and status codes, estimated organic keywords, audit issues.

**Limits.** Ahrefs Free: verified sites only, 5,000 crawl credits per project and month (only HTML pages with status 200 count), limited rows. Paid plans limit credits and rows.

**Access.** Account. Free after verifying the site, for example through Search Console. Competitors, API and MCP server need a paid plan.

**Workflow.**
1. Export "Best by links" with the filter 404 to find valuable broken targets.
2. Before a migration export all linked URLs and add them to the redirect map as known URLs:

   ```
   scripts/links/find_orphans.py --crawl crawl --site https://example.com --known backlinks=ahrefs-pages.csv
   ```

3. Check the current status of the list with `scripts/redirects/check_status.py --url-file ahrefs-pages.csv`.

**Export.** CSV and Google Sheets, limited by plan.

**Automation.** API and hosted MCP server from the Lite plan, measured in units.

**Without it.** Links report in Search Console, referrers in the access logs.

## Semrush

**Purpose.** Marketing suite with keyword, competitor and link data and a site audit.

**Best for.** Teams that already use it for rankings and want recurring audits with a history.

**Key features.** Site Audit with JavaScript rendering, comparison of audits, position tracking, log file analyser, API, MCP server.

**Data.** Errors, warnings and notices per URL, estimated positions and traffic, backlinks.

**Limits.** Pages per month and audit depend on the plan: 100 without a paid plan, 100,000 per month and 20,000 per audit in Pro, more in Guru and Business. Error counts depend on the page limit: a larger crawl finds more errors without the site getting worse.

**Access.** Account; ownership is not required, but crawl only with permission.

**Workflow.**
1. Fix scope and page limit once and keep them, otherwise the trend is worthless.
2. Allow the crawler in robots.txt and in the firewall, or read "blocked" as a finding about the crawler.
3. Take the list per issue, look for the template, confirm on two or three pages.
4. Leave out "issues" without a consequence, such as a low text-to-HTML ratio.

**Export.** CSV, PDF, Google Sheets.

**Automation.** API (version 4 for the audit; version 3 is deprecated), measured in units; MCP server in several plans.

**Without it.** `run_audit.py` on a schedule and `compare_crawls.py`.

## DataForSEO

**Purpose.** Pay-per-use APIs for search results, keywords, links and on-page crawls.

**Best for.** Own tools and pipelines: thousands of result pages, ranking checks without scraping, crawling without own infrastructure.

**Key features.** SERP, Keywords, Backlinks and OnPage APIs, optional JavaScript execution and browser rendering, sandbox, MCP server.

**Data.** JSON per task: crawled pages with checks, result pages with all features, keyword metrics.

**Limits.** Costs depend on parameters. On 2026-12-22 the OnPage API cost $0.00015 per page, ten times that with JavaScript and 34 times that with browser rendering. A forgotten page limit becomes expensive.

**Access.** Account with a deposit; login and API password.

**Workflow.**
1. Try the request in the sandbox.
2. Set `max_crawl_pages`, and calculate the cost before sending: pages × price with the chosen parameters. Tell the user the amount and get a yes.
3. Store the raw answers with date. They are evidence.

**Export.** JSON.

**Automation.** REST API, official clients and MCP server. Credentials belong in environment variables.

**Without it.** `crawl_site.py`, Search Console API for own rankings.

## Google Trends

**Purpose.** Shows how search interest in a topic develops.

**Best for.** The question "did we lose, or did demand fall?" in a traffic drop, and seasons for planning migrations.

**Key features.** Comparison of terms and topics, regions, related queries, YouTube, News and Shopping search.

**Data.** Relative interest from 0 to 100, scaled to the maximum of the chosen period and region.

**Limits.** No search volumes. Small terms are noisy or missing. Two charts with different settings cannot be compared.

**Access.** Free, no account. The official API is an alpha with application.

**Workflow.**
1. Compare the main topic (not a single spelling) for the last five years in the user's market.
2. Look at the same weeks of last year.
3. Interest falls like impressions: demand. Interest stable, impressions fall: continue with [organic-traffic-decline.md](../references/troubleshooting/organic-traffic-decline.md).

**Export.** CSV per chart.

**Automation.** Alpha API only. Do not build a process on scraped endpoints.

**Without it.** Impressions of the last 16 months in Search Console.

## Data Studio, formerly Looker Studio

**Purpose.** Dashboards from Google and other sources. Google renamed Looker Studio to Data Studio in April 2026; older instructions use the former name.

**Best for.** Monthly monitoring for clients with Search Console, GA4, CrUX and issue data in one place.

**Key features.** Search Console connector, BigQuery, Google Sheets, sharing, scheduled mails, calculated fields and segments by URL pattern.

**Data.** Whatever the connected sources deliver.

**Limits.** The Search Console connector offers "Site Impression" or "URL Impression" per data source: numbers of the two do not match and must not be mixed. Row limits of the API apply. Hidden queries appear as one empty row.

**Access.** Google account, and permission for each source. Sharing a report can show data to everyone with the link: check it.

**Workflow.**
1. One page per question: visibility by template, index state, field data, open issues.
2. Mark releases and migrations in the charts.
3. Feed issues from `compare_crawls.py` or `score_issues.py --register` through a Google Sheet.
4. Compare the totals with Search Console before sharing.

**Export.** PDF, scheduled mail, CSV per chart.

**Automation.** Scheduled refresh of sources; the bulk data export in BigQuery for more than 16 months.

**Without it.** `generate_report.py --type monthly`.
