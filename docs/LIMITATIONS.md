# Known limits

Read this before relying on a result, and pass on what applies in a report.

## Contents

- [What the scripts cannot see](#what-the-scripts-cannot-see)
- [Limits of the markup generator](#limits-of-the-markup-generator)
- [Not tested with real accounts](#not-tested-with-real-accounts)
- [Examples that were not executed](#examples-that-were-not-executed)
- [Facts from secondary sources](#facts-from-secondary-sources)
- [Thresholds are working rules](#thresholds-are-working-rules)
- [Operating limits](#operating-limits)

## What the scripts cannot see

| Limit | Consequence |
|---|---|
| The index and the rankings of Google | "Indexable" means allowed, never indexed. Search Console decides |
| Content that scripts add | The crawler reads raw HTML. Use `rendering/compare_rendered.py` for one URL per template |
| Google's own renderer | The local browser is an approximation. Confirm important findings with the live test of URL Inspection |
| Pages behind a login, a form or a bot wall | They appear as errors or are missing. The crawler does not try to get around protection |
| Pages without any link or sitemap entry | They need another source: Search Console, analytics, logs, database |
| Microdata and RDFa | They are counted, not validated. Use the Rich Results Test |
| Whether markup, texts or ratings are true and visible | A person has to compare |
| Quality of content | Word counts and similarity are hints, not a judgement |
| Backlinks and competitors | Not part of this skill |

A crawl is a sample as soon as it reaches a limit. The output then says so, and orphan or duplicate findings become candidates.

## Limits of the markup generator

- It reads headings, breadcrumbs, images, Open Graph and product metadata, contact links and existing JSON-LD. Prices, ratings or addresses in running text are not picked up, because a wrong guess would become a false statement. Supply them.
- "Visible" is compared with the text of the raw HTML. Text that scripts add, and text inside pictures, is reported although visitors see it.
- 22 types have a fact sheet, their subtypes use the same one. Other types of Schema.org work from a data file, with a check of names and formats, but without Google's requirements.
- Requirements and names are those of December 2026 and Schema.org 30.1.
- Samples of 20 types passed the Schema Markup Validator of schema.org without errors or warnings on 26 December 2026. Google's Rich Results Test could not be run, because the browser used for the test blocks a part of that page. Paste every block there before it goes live.
- Names such as `Europe/Berlin` for `--timezone` need the time zone data of the system. On Windows give an offset, or install the data with `pip install tzdata`.

## Not tested with real accounts

No credentials were available during development. These scripts were tested with answers in the documented format and a simulated network:

- `performance/psi_report.py`. A call without a key was tried and refused with 429, because the shared quota was used up. This error is handled.
- `performance/crux_report.py`
- `gsc/inspect_urls.py` and `gsc/fetch_search_analytics.py`

The way to an access token through the Google Cloud command line is described from documentation. Treat the first real run as a test.

## Examples that were not executed

| Kind of example | What was checked |
|---|---|
| Python | Compiles. The sitemap generator and the converter for redirect maps were run |
| JSON-LD | All examples pass the validator of this skill. Generated samples also passed the Schema Markup Validator, not Google's test |
| XML, robots.txt | Parsed and checked |
| JavaScript | Syntax checked by Node.js |
| Nginx, Apache | Compared with the vendor documentation. The redirect rules were checked with a small model, not on a server |
| PHP, WordPress, WooCommerce | Compared with vendor documentation and source code, brackets checked, not run |
| Next.js, React, Vue, Nuxt, Angular, Gatsby, Shopify | Compared with vendor documentation, brackets checked, not built |

Try every example on staging first. That is also what the recipes say.

## Facts from secondary sources

Some vendors refuse automated reading: Screaming Frog, parts of Sitebulb, Webflow and Bing's help pages. Statements about them are marked with class S in [sources.md](../references/sources.md) and need a look at the current documentation. Prices and quotas change fastest.

All facts carry the date of verification, December 2026. After six months, check numbers, limits and the availability of features again.

## Thresholds are working rules

These values are judgement, not rules of a search engine:

| Check | Value |
|---|---|
| Slow response | Median above 1,800 ms on at least 3 pages |
| Long title | More than 70 characters |
| Thin page | Fewer than 100 words in the main content |
| Near duplicate | At most 10 of 64 bits differ between two text fingerprints |
| Canonical to different content | More than 16 of 64 bits differ |
| Many pages with one canonical | At least 5 pages and 20% of the pages checked |
| Crawl trap | More than 50 variations of one parameter pattern |
| Deep page | More than 4 clicks from the start page |
| Large drop between two crawls | Half of the words or inlinks lost |
| Enough log data | 14 days |

The weights of the priority score are described in [evidence-and-prioritization.md](../references/evidence-and-prioritization.md) and can be changed with `--weights`.

## Operating limits

- **Tested environment:** Python 3.12 on Windows 10, with Node.js 20 for the syntax check of examples. The code avoids newer language features, and a test checks this for Python 3.9, but no other version or system was tried.
- **Size:** made for up to some ten thousand URLs per crawl. All records are held in memory. For larger sites use a cloud crawler and this skill for diagnosis.
- **Speed:** about two pages per second with the default delay. 1,000 pages take about nine minutes.
- **Rendering runs the scripts of the page** in a new, temporary browser profile on this computer. Use it only for sites you trust that far.
- **DNS checks** of crawlers depend on the resolver of the computer. Temporary failures are reported as "unverified", not as spoofed.
- **Firewalls** may treat this crawler differently from Googlebot. `rendering/compare_user_agents.py` shows differences, but a refusal of a simulated Googlebot proves nothing.
- **Language:** the texts are in English. The checks work for all languages. Word counts are unreliable for languages without spaces, such as Japanese or Chinese.
