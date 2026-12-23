# Sitebulb

Read this when the user works with Sitebulb or sends an audit file or an export from it.

## Overview

**Purpose.** Website crawler that explains its findings ("Hints") and visualises the structure of a site. Available as a desktop program and as a cloud version.

**Best for.** Audits that must be explained to clients, link structure and crawl maps, JavaScript sites (rendering is included), teams that share audits.

**Key features.** Hints with priority and explanation, crawl maps, comparison of audits, response against rendered HTML, structured data and Core Web Vitals checks, integration with Search Console and analytics, URL lists with own filters, schedules in the Pro version.

**Data.** URL data by topic (Internal, Indexability, Links, Duplicate Content and so on), Hints with the affected URLs, history per project.

**Limits.** Paid after a 14-day trial of the Pro version. On 2026-12-22 the vendor listed 10,000 URLs per audit for the smaller desktop plan and 500,000 for Pro, which can be raised to 2 million if the computer can handle it. Rendering costs time and memory. Hint priorities are general: they do not know which pages earn money.

**Access.** Installation on Windows or macOS, or a cloud account.

**Workflow.**
1. Create a project, choose the Chrome crawler for JavaScript sites and the HTML crawler otherwise.
2. Set the speed low at first. Watch the response time of the server while crawling.
3. Add sitemaps, Search Console and analytics as URL sources. Only then orphans can be found.
4. Read Indexability first, then Internal, Links and Duplicate Content. Leave the overall score for last.
5. Confirm important Hints on the live page. Look for the pattern (template, directory), then continue with [evidence-and-prioritization.md](../references/evidence-and-prioritization.md).

**Export.** Every URL list and every Hint as CSV, some as formatted Excel files; Google Sheets (not for millions of rows); PDF reports; the audit itself as a file to share.

**Automation.** Per project, exports can be saved to a folder or cloud drive automatically after each audit. Together with a schedule this gives a regular supply of files that a script can compare. No public API for single results was found in the documentation read on 2026-12-22.

**Without it.** `run_audit.py` for the checks, `compare_rendered.py` for response against rendering, `compare_crawls.py` for the comparison.

## Use an export with this skill

Export the list of internal URLs as CSV, and make sure that the columns `URL` and `Status Code` (or `HTTP Status Code`) exist. Rename other columns to these names if needed: `Title`, `Meta Description`, `H1`, `Canonical`, `Meta Robots`, `Crawl Depth`.

```
scripts/indexability/classify_indexability.py --crawl sitebulb_internal.csv --by-directory
scripts/gsc/compare_crawl_gsc.py --crawl sitebulb_internal.csv --indexed indexed.csv --performance pages.csv
```

Compare a few rows with the live pages before drawing conclusions from the whole file. A renamed column that means something else produces wrong findings without an error.

## Reading Hints correctly

| The Hint is marked as | Treat it as |
|---|---|
| Critical or high importance | A candidate for a verified issue. Confirm it and look for the cause |
| Medium or low importance | Group by template. Often one cause |
| Insight | Information, not a task |

The score of an audit is a summary for comparing the same site over time with the same settings. It is not a measure of rankings, and it should not become the goal of the work.
