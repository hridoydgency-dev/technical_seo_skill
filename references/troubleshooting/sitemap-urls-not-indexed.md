# Sitemap submitted but URLs not indexed

Issue codes: `sitemap_non_200`, `sitemap_not_indexable`, `sitemap_invalid`, `sitemap_defect`. Background: [technical-crawling.md](../technical-crawling.md).

## Definition

Search Console accepted the sitemap, yet a noticeable part of its URLs is not indexed. A sitemap only proposes addresses. The cause lies either in the file (wrong URLs), in the pages (not indexable) or in Google's decision about them.

## Common symptoms

- Status "Success", but few of the URLs are indexed.
- "Couldn't fetch", "Sitemap could not be read", or 0 discovered pages.
- Reasons such as "Page with redirect" or "noindex" for submitted URLs.

## Potential root causes

| Hypothesis | Typical evidence | Test that decides |
|---|---|---|
| File cannot be read | HTML instead of XML, 403, wrong namespace | Validation of the file |
| URLs of another host or protocol | http or non-www in `loc` | Validation |
| URLs redirect, fail or carry noindex | Status and directives | Request the URLs |
| Canonical names another URL | Variants in the sitemap | Classification |
| Sitemap is outdated | Deleted products, old `lastmod` | Compare with the CMS |
| Pages are fine, Google declines | "Crawled" or "Discovered - currently not indexed" | Reasons for submitted pages |
| Just submitted | Date | Wait |

## Data required

Sitemap address, page indexing report filtered by this sitemap ("Submitted pages"), export of the reasons.

## Diagnostic steps

1. Validate the files, and request a sample of the URLs.
   ```
   scripts/sitemap/validate_sitemap.py --site https://example.com --check-urls --sample 300
   ```
2. Compare with the crawl: which URLs are not indexable, which are not linked?
   ```
   scripts/sitemap/compare_sitemap_crawl.py --crawl crawl --check-missing 100
   ```
3. In Search Console, open the page indexing report with the filter for the sitemap and note the count per reason.
4. Sort the reasons into three groups: file, page, decision by Google.
5. For the third group, use [crawled-not-indexed.md](crawled-not-indexed.md) or [discovered-not-indexed.md](discovered-not-indexed.md).
6. For "Couldn't fetch": live test of the sitemap URL, firewall events, response headers.

## Tools

`validate_sitemap.py`, `extract_sitemap.py`, `compare_sitemap_crawl.py`, Sitemaps report, page indexing report.

## Evidence to collect

Number of URLs per file, share by status and state, reasons in Search Console with counts, answer headers of the file, generator and time of the last generation.

## Confirming the root cause

For file and page causes: the listed URL demonstrably redirects, fails or forbids indexing, and the generator does not consider this state. For a decision by Google: all technical checks pass.

## Recommended solution

| Cause | Solution |
|---|---|
| File unreadable | Correct XML, UTF-8, content type `application/xml`, access for verified crawlers |
| Wrong URLs | Generate from the canonical URL |
| Not indexable | Remove from the sitemap, or make the page indexable if it should be in search |
| Outdated | Regenerate on changes, purge cache |
| Decision by Google | Improve pages and links. Resubmitting changes nothing |

## Developer implementation

The generator needs the same condition as the page: published, status 200, no noindex, canonical to itself. As a query in words: "all products that are public, not hidden from search, with their canonical path and the date of the last content change". Formats and examples: [robots-and-sitemaps.md](../implementation/robots-and-sitemaps.md).

## Validation procedure

1. `validate_sitemap.py --check-urls` without findings.
2. Sitemaps report: "Success", number of discovered pages equals the file.
3. The reasons "redirect", "noindex" and "404" for submitted pages fall to zero after recrawling.

## Potential risks

Removing URLs from the sitemap does not remove them from the index. Leaving out good pages by an overly strict rule goes unnoticed, so compare the number before and after.

## Rollback procedure

Keep the previous file. Restoring it has no lasting side effects.

## Prevention strategy

One file per template, weekly validation, alert when the number of URLs changes by more than 10% overnight.
