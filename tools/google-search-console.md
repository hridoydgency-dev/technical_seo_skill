# Google Search Console

Read this when Search Console data is available, when a user must be told what to export, or when API access has to be set up.

## Contents

- [Overview](#overview)
- [Reports and their traps](#reports-and-their-traps)
- [Properties: the way around the 1,000-row limit](#properties-the-way-around-the-1000-row-limit)
- [Exports the scripts read](#exports-the-scripts-read)
- [API access](#api-access)
- [Bulk data export](#bulk-data-export)
- [Actions that need approval](#actions-that-need-approval)

## Overview

**Purpose.** Google's own record of how it crawls, indexes and shows a site. It is the only source for the index status and the canonical Google selected.

**Best for.** Indexing investigations, traffic changes by page and query, sitemap processing, crawl problems, manual actions and security issues.

**Key features.** Page indexing, URL Inspection with live test, Performance, Crawl stats, Sitemaps, robots.txt report, Core Web Vitals groups, rich result reports, Links, Manual actions, Security issues, Removals, Change of address.

**Data.** Performance for 16 months. Index state per URL with last crawl, referring page and canonical. Crawl requests for 90 days.

**Limits.** At most 1,000 example URLs per reason and 1,000 rows per export. Rare queries are hidden, so rows do not add up to the totals. Data arrives after two to three days; dates follow Pacific time. The live test cannot predict duplicates, the canonical or the index decision.

**Access.** Verified owner, or a permission an owner grants. *Restricted* is enough to read most reports. *Full* is needed for the complete URL Inspection and for submitting sitemaps.

**Workflow.**
1. Performance, 16 months: when did it start, which pages, impressions or clicks?
2. Page indexing: did a reason grow at the same time? Look at reasons with "Source: Website" first.
3. Compare the exports with a crawl:

   ```
   scripts/gsc/compare_crawl_gsc.py --crawl crawl --indexed indexed.csv --not-indexed "Crawled - currently not indexed=crawled.csv" --performance pages.csv --by directory
   ```

4. Inspect 5 to 10 URLs per pattern, not one. Note last crawl, canonical and "Page fetch".
5. Crawl stats: response codes and host status for the same period.

**Export.** Every report has an export button (CSV, Excel, Google Sheets). Larger volumes: API or bulk data export to BigQuery.

**Automation.** `fetch_search_analytics.py` and `inspect_urls.py` with a read-only token, see [API access](#api-access). There is no API for the Page indexing report, for Crawl stats or for validation.

## Reports and their traps

| Report | Answers | Trap |
|---|---|---|
| Page indexing | How many URLs are indexed and why others are not | A reason is a symptom with several possible causes. Many "not indexed" URLs are correct, such as redirects and alternates with a proper canonical |
| Page indexing, filter "All submitted pages" | Which sitemap URLs are not indexed | Works per submitted sitemap: one sitemap per template makes it far more useful |
| URL Inspection | Google's record of one URL | "Indexing allowed? Yes" also appears for URLs blocked by robots.txt. "URL is not on Google" can mean that a duplicate is shown instead |
| URL Inspection, live test | Can Google fetch and render the page now | Passing does not mean it will be indexed |
| Performance | Clicks, impressions, position by page, query, country, device | Average position mixes queries. Filters on queries drop the hidden ones |
| Generative AI performance | Clicks and impressions in AI features by page, country, date, device | No queries |
| Crawl stats | Requests by response, file type, purpose and Googlebot type | Only for domain properties and root-level prefixes. Useful above about 1,000 pages |
| robots.txt report | Fetched versions of the last 30 days for the 20 largest hosts | A file that returned 404 for 30 days disappears from the report |
| Sitemaps | Read status and number of URLs | Lists only submitted sitemaps, not those named only in robots.txt |
| Core Web Vitals | Groups of similar URLs with field data | Lags by up to 28 days. One slow URL can stand for a whole group |
| Rich results | Valid and invalid items | Only types Google supports. "Improve appearance" entries are recommendations |
| Links | Most linked pages | A sample. Not a complete list of links |
| Removals | Hides a URL for about six months | Not a way to deindex, canonicalize or clean up 404s |

How the reasons in the Page indexing report map to checks and actions: [crawlability-indexability.md](../references/crawlability-indexability.md).

## Properties: the way around the 1,000-row limit

- Create a **domain property** for the complete picture: all protocols and subdomains.
- Add **URL-prefix properties** for important directories (`https://example.com/products/`). Each has its own 1,000 examples, its own row limits and its own quota of 2,000 inspections per day.
- Use prefix properties per market: `/de/`, `/fr/`.
- A new property starts to collect some reports only after it was added. Set them up before a migration, not after it.

## Exports the scripts read

Switch the interface to English before exporting. File names and column headings follow the interface language, and the scripts look for the English ones. The export is a ZIP with several CSV files.

| File for the script | Where to click | Used by |
|---|---|---|
| `pages.csv` | Performance > date range > Pages > Export, the file for pages | `run_audit.py --performance`, `compare_crawl_gsc.py --performance` |
| `indexed.csv` | Page indexing > View data about indexed pages > Export, the table | `compare_crawl_gsc.py --indexed` |
| `crawled.csv` and others | Page indexing > click the reason > Export, the table | `compare_crawl_gsc.py --not-indexed "REASON=FILE"` |

Write the reason exactly as the report shows it. The script then knows which checks apply.

## API access

The scripts need a token with the scope `https://www.googleapis.com/auth/webmasters.readonly`. This scope can read and cannot change anything. Never ask for the wider scope.

**Do not let the user paste a token into the chat.** It would become part of the conversation. The user sets the environment variable `GSC_ACCESS_TOKEN` in the terminal *before* starting Claude Code, or runs the command alone.

| Way | Good for | Steps |
|---|---|---|
| OAuth 2.0 Playground (`developers.google.com/oauthplayground`) | One quick export | Enter the scope, sign in with the account that has access, exchange the code, copy the access token. It expires after a short time, usually an hour |
| gcloud with an own OAuth client | Regular use by one person | Enable the Google Search Console API in a Cloud project, create an OAuth client of type "Desktop app", then use the commands below |
| Service account | Unattended jobs | Create the account, add its address as a user of the property, let the job request short-lived tokens. Never commit the key file |

```bash
gcloud auth application-default login --client-id-file=client.json \
  --scopes=https://www.googleapis.com/auth/webmasters.readonly,https://www.googleapis.com/auth/cloud-platform
export GSC_ACCESS_TOKEN="$(gcloud auth application-default print-access-token)"
```

In PowerShell: `$env:GSC_ACCESS_TOKEN = gcloud auth application-default print-access-token`

Then:

```
scripts/gsc/fetch_search_analytics.py --site sc-domain:example.com --compare-previous --out change.csv
scripts/gsc/inspect_urls.py --site sc-domain:example.com --url-file pages.txt --max 100 --out inspections.json
scripts/gsc/compare_crawl_gsc.py --crawl crawl --inspection inspections.json
```

| Limit | Value |
|---|---|
| Search Analytics | 25,000 rows per request, 50,000 rows per day of data and search type |
| URL Inspection | 2,000 per day and 600 per minute, per property |
| Totals | Correct only without the dimensions `page` and `query` |

Typical errors: `403` means that the account has no permission for exactly this property, or that the API is not enabled in the project. A domain property is written `sc-domain:example.com`, a prefix property with protocol and trailing slash. `401` means the token has expired.

## Bulk data export

Writes the performance data to BigQuery every day, without the row limits of interface and API. Hidden queries stay hidden; they are counted, not named.

- Only owners can set it up: Settings > Bulk data export. It needs a Cloud project with BigQuery and billing. Storage and queries can cost money beyond the free quota.
- The first export comes within 48 hours. **There is no backfill:** history starts on that day, so set it up early.
- Data stays forever unless an expiry is set. If one is set, choose 14 days or longer.

Worth it for sites with more than about 50,000 page and query combinations a day, or when more than 16 months must be kept.

## Actions that need approval

Reading is harmless. These change something and always need an explicit yes from the owner: requesting indexing, submitting or deleting sitemaps, starting a validation, removals, change of address, adding users, changing the "Search generative AI" setting. This skill's scripts do none of them.

- **Request indexing** is meant for a few important URLs after a verified fix. It is a hint, not a cure.
- **Start validation** only after the fix is live on *all* listed examples. One remaining fault ends the validation.
- **Removals** hide the URL in search quickly but temporarily. Combine them with a real fix (404, 410, noindex or a login).
