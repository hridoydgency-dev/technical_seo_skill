# Screaming Frog SEO Spider

Read this when the user has the SEO Spider or an export from it, or when a crawl is too large for the scripts of this skill.

**Reliability of this page:** the vendor's site refused automated access on 2026-12-22. Command-line options come from published examples for version 24, prices and limits from search results. Confirm options with `--help` in the installed version.

## Overview

**Purpose.** Desktop crawler for Windows, macOS and Linux with a wide range of technical checks.

**Best for.** Complete crawls up to some hundred thousand URLs, custom extraction, exports for other tools, checks on staging sites with a login.

**Key features.** JavaScript rendering, list mode, crawl comparison, custom search and extraction (XPath, CSS, regular expressions), integrations with Search Console, GA4 and PageSpeed Insights, structured data validation, hreflang and pagination checks, scheduling, command line.

**Data.** One row per URL with status, indexability, titles, directives, canonicals, links, sizes; separate reports for redirect chains, orphans, hreflang and more.

**Limits.** The free version stops at 500 URLs and lacks, among others, JavaScript rendering, own configurations, saved crawls and scheduling. A licence is per user and year (£199 were listed; check the price). Memory limits large crawls: use database storage. It sees the site as one client from one address. Its severity labels do not know the business.

**Access.** Installation on a computer; licence for more than 500 URLs.

**Workflow.**
1. Configuration: rendering "JavaScript" only if needed, user agent Googlebot smartphone, respect robots.txt, crawl linked sitemaps, connect Search Console.
2. Limit the speed (Configuration > Speed) to what the server can take. Agree on it with the operator.
3. Crawl one template first, look at the result, then the whole site.
4. Run Crawl Analysis at the end, otherwise orphans, link score and near duplicates are missing.
5. Export Internal: HTML and continue with this skill (below).

**Export.** Every tab as CSV or Excel; bulk exports for links; saved crawl as a file.

**Automation.** Command line and scheduler. Settings files, saved crawls and more than 500 URLs need the licence.

**Without it.** `crawl_site.py` and `run_audit.py` do the same basic checks, by default for 200 pages, more after agreement.

## Use an export with this skill

`--crawl` accepts the CSV of "Internal: HTML" in place of a crawl folder:

```
scripts/indexability/classify_indexability.py --crawl internal_html.csv --by-directory
scripts/metadata/find_duplicates.py --crawl internal_html.csv --field title
scripts/gsc/compare_crawl_gsc.py --crawl internal_html.csv --indexed indexed.csv --performance pages.csv
scripts/reporting/compare_crawls.py --before internal_november.csv --after internal_december.csv
```

- Exports from other crawlers work too if the columns have the same names. Needed: `Address` (or `URL`), `Status Code`. Used if present: content type, title, description, H1, canonical, meta robots, X-Robots-Tag, word count, crawl depth, inlinks, redirect URL.
- An export contains no single links, no raw markup and no structured data. Checks that need them say so instead of reporting "no problems". For broken links, orphans and structured data crawl with `crawl_site.py`, or export those reports in the SEO Spider.
- Export in English. Column names follow the interface language.

## Command line

```bash
ScreamingFrogSEOSpiderCli.exe --crawl https://www.example.com --headless --save-crawl --timestamped-output --output-folder "C:\Crawls\example" --config "C:\Crawls\default.seospiderconfig" --export-tabs "Internal:HTML,Response Codes:Client Error (4xx)" --bulk-export "All Inlinks" --export-format csv
```

| Option | Meaning |
|---|---|
| `--crawl`, `--crawl-list`, `--crawl-sitemap` | Start URL, list of URLs, or a sitemap |
| `--config` | Settings saved in the interface: rendering, limits, exclusions, extraction |
| `--export-tabs`, `--bulk-export`, `--save-report` | What to export, as "Tab:Filter" |
| `--load-crawl` | Exports from a saved crawl, without crawling again |
| `--help export-tabs` | Lists the valid names of this version |

On macOS and Linux the program is called `screamingfrogseospider` or `ScreamingFrogSEOSpiderLauncher`. The folder for the output must exist.

## Settings that often cause wrong conclusions

| Setting | Wrong conclusion |
|---|---|
| Rendering "Text only" on a JavaScript site | "Pages without content and links" |
| "Ignore robots.txt" switched on | Blocked URLs look crawlable |
| Limit of 500 URLs reached | "Orphan pages", "only 500 pages" |
| Firewall blocks the crawler | Mass of 403 errors that Googlebot does not see: check with `compare_user_agents.py` and the logs |
| "Follow internal nofollow" off | Missing sections |
| Crawl Analysis not run | "No orphans" |
