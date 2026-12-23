# Workflow: full technical audit

Read this for "perform a complete technical SEO audit". It is the standard workflow. Other audits reuse its steps with a narrower scope.

## Contents

- [Checklist](#checklist)
- [Step 1: Understand the site](#step-1-understand-the-site)
- [Step 2: Collect data](#step-2-collect-data)
- [Step 3: Build the URL inventory](#step-3-build-the-url-inventory)
- [Step 4: Identify issues](#step-4-identify-issues)
- [Step 5: Diagnose root causes](#step-5-diagnose-root-causes)
- [Step 6: Prioritize](#step-6-prioritize)
- [Step 7: Recommend](#step-7-recommend)
- [Step 8: Report](#step-8-report)
- [Step 9: Validate after implementation](#step-9-validate-after-implementation)
- [Large sites](#large-sites)

## Checklist

Copy this list and tick it off while working:

```
- [ ] 1 Site understood: platform, business goal, page types, markets, known problems
- [ ] 2 Data collected; every missing source is named
- [ ] 3 URL inventory by template and state
- [ ] 4 Issues found by scripts and by comparing sources
- [ ] 5 Root cause per important issue: confirmed, strongly supported or open
- [ ] 6 Priorities adjusted to the business, with reasons
- [ ] 7 Recommendations can be implemented without questions
- [ ] 8 Reports checked against the evidence
- [ ] 9 Validation agreed: who, when, with which command
```

## Step 1: Understand the site

Find out by yourself what can be seen safely, then ask only for the rest.

| Question | How to answer it yourself |
|---|---|
| Platform, theme, plugins | HTML source, headers, file paths, cookies. WordPress: `/wp-json/`, `/wp-content/`. Shopify: `cdn.shopify.com`. Next.js: `/_next/` |
| Rendering | Text in the raw HTML or not |
| Page types | Navigation, sitemap file names, directories |
| Markets | hreflang, language folders, currency, shipping pages |
| Size | Number of sitemap URLs |
| Business | Home page, prices, forms, locations |

Ask in *one* message, only if it is unknown and changes the work: conversion goal, most important pages, known problems and recent changes, access to Search Console, analytics and logs, permission to crawl if the site belongs to someone else.

Do not wait for the answers. Start with step 2 for everything that needs no access.

## Step 2: Collect data

1. Run the automated part. It reads host variants, robots.txt, sitemaps, crawls, checks and scores.

   ```
   scripts/run_audit.py --url https://example.com --out-dir audit
   ```

   Default: 200 pages, a request every half second. Ask before going above about 1,000 pages, and before crawling a site the user is not responsible for.

2. Compare raw and rendered HTML for one URL per template.

   ```
   scripts/rendering/compare_rendered.py --url-file templates.txt --format json --out rendering.json
   ```

3. Get field data for the same templates.

   ```
   scripts/performance/psi_report.py --url-file templates.txt --out psi.json
   ```

   Without an API key the shared quota is often used up. Then use pagespeed.web.dev by hand, or record the gap.

4. Add what the user can supply:

| Source | What to ask for | Script |
|---|---|---|
| Search Console, Page indexing | Export of indexed pages, and one export per important reason | `compare_crawl_gsc.py` |
| Search Console, Performance | Pages, 16 months, CSV | `run_audit.py --performance` |
| Analytics | Landing pages with conversions | `find_orphans.py --landing-pages` |
| Logs | Two to four weeks from the CDN or load balancer | `analyze_logs.py` |
| Existing crawl | Screaming Frog Internal export | Accepted wherever `--crawl` is |

5. Write down every source that is missing and what cannot be said without it. The report lists them automatically if they were never supplied.

## Step 3: Build the URL inventory

`audit/inventory.csv` contains status, state, canonical, sitemap, depth, links and importance per URL. Look at it by template:

```
scripts/indexability/classify_indexability.py --crawl audit --by-directory
```

Compare the number of URLs per type with what the business really offers. Too many point to duplicates and parameters, too few to missing links or a crawl limit. Check `crawl.json`: if the crawl is incomplete, no statement about "all pages" or about orphans is allowed.

Set importance for key pages in a CSV with the columns `url` and `importance` (1 to 5), and pass it with `--important`. Otherwise all priorities rest on the assumption of 2.

## Step 4: Identify issues

Read `audit/report.md` once completely. Then compare sources, because single checks do not show contradictions:

```
scripts/gsc/compare_crawl_gsc.py --crawl audit --indexed indexed.csv --not-indexed "Crawled - currently not indexed=crawled.csv" --performance pages.csv --format json --out gsc.json
scripts/links/find_orphans.py --crawl audit --site https://example.com --known indexed=indexed.csv --format json --out orphans.json
```

Check by eye what no script sees: is the main navigation usable without JavaScript, does the content answer the search, do prices in the markup match the page, does a consent layer cover the content?

## Step 5: Diagnose root causes

Take the issues with priority high and critical, and medium ones that share a cause. For each:

1. Look for a pattern: template, directory, language, plugin, date.
2. Open the reference and playbook that the issue names (`reference` in `issues.csv`).
3. Test one hypothesis after another with the cheapest decisive check.
4. Group issues with the same cause. Ten findings are often two causes.
5. Record the result in an update file (format in [evidence-and-prioritization.md](../references/evidence-and-prioritization.md)):

   ```
   scripts/reporting/score_issues.py --findings audit/findings.json --findings gsc.json --findings psi.json --findings rendering.json --findings orphans.json --update causes.json --save final.json --register issues.csv
   ```

Never write "root cause" for something you have not tested. "Likely cause, to be confirmed by …" is a useful result.

## Step 6: Prioritize

Read the ranking critically. Does the order make sense to the owner of the business? Adjust importance, effort and dependencies in the update file, not the score. Missing descriptions and long titles stay low. Things that block crawling or indexing of money pages come first.

## Step 7: Recommend

For each issue that should be implemented: exact behaviour wanted, affected pattern, example URL with before and after, code or setting for the platform *found in step 1*, test, rollback. Use the recipes in `references/implementation/`. Propose changes only. Nothing is changed on the site without approval: [approved-implementation.md](approved-implementation.md).

## Step 8: Report

```
scripts/reporting/generate_report.py --findings final.json --type executive --out executive-summary.md
scripts/reporting/generate_report.py --findings final.json --type detailed --out report.md
scripts/reporting/generate_report.py --findings final.json --type developer --min-priority medium --out developer-tickets.md
```

The scripts supply the skeleton. Then edit: a summary in the language of the reader, three to five messages, a plan. Compare each number with its source once more. Structure: [audit-report.md](../templates/audit-report.md).

In the chat answer: the three most important findings with evidence, what is unknown, the next decision, links to the files. Not the whole report.

## Step 9: Validate after implementation

Keep `audit/` unchanged as the baseline. After each change: [post-implementation-validation.md](post-implementation-validation.md).

## Large sites

- Start with sitemaps: number and types of URLs without crawling a page (`extract_sitemap.py`).
- Crawl a sample per template (`--include /products/`, `--max-pages 300`), and say so in the report.
- Use exports of a commercial crawler for the complete picture. `--crawl` accepts a Screaming Frog CSV.
- Work per property and directory in Search Console, because exports end at 1,000 examples.
- Crawl with the operator's agreement at quiet hours, and watch the column `response_ms` in `inventory.csv`.
