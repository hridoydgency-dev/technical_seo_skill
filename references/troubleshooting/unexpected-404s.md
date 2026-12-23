# Unexpected 404 errors

Issue codes: `client_error`, `broken_internal_link`, `redirect_to_error`, `regression_missing`. Background: [http-status-redirects.md](../http-status-redirects.md).

## Contents

[Definition](#definition) · [Common symptoms](#common-symptoms) · [Potential root causes](#potential-root-causes) · [Data required](#data-required) · [Diagnostic steps](#diagnostic-steps) · [Tools](#tools) · [Evidence to collect](#evidence-to-collect) · [Confirming the root cause](#confirming-the-root-cause) · [Recommended solution](#recommended-solution) · [Developer implementation](#developer-implementation) · [Validation procedure](#validation-procedure) · [Potential risks](#potential-risks) · [Rollback procedure](#rollback-procedure) · [Prevention strategy](#prevention-strategy)

## Definition

URLs that should show a page return 404, 410 or another 4xx. A 404 for something that was removed on purpose is correct and needs no action. The work lies in telling the two apart.

## Common symptoms

- The number of "Not found (404)" pages rises by leaps.
- Pages with clicks lose all traffic on one day.
- Broken links in the crawl, complaints by visitors.

## Potential root causes

| Hypothesis | Typical evidence | Test that decides |
|---|---|---|
| Address changed without redirect | New page exists, old one fails | Search for the title, CMS history |
| Import or sync recreated items | Many products at the same time, new IDs | Import log |
| Rewrite rules missing | All inner pages fail, home page works | Static file works, routes do not |
| Broken link in a template | Same wrong pattern on many pages | Group the source pages |
| Relative links | Folders repeat in the URL | Look at the `href` |
| Case or encoding | Works in lower case | Compare variants |
| Deleted on purpose | Editorial decision | Ask |
| Scanner noise | Paths that never existed, only in logs | No internal source |
| 401, 403 instead of 404 | Firewall, permissions | Status and headers |

## Data required

Crawl with link sources, export of 404 from Search Console, Performance export of 16 months, sitemap, logs if available, redirect rules.

## Diagnostic steps

1. List broken links with their source pages.
   ```
   scripts/links/find_broken_links.py --crawl crawl --check-missing 200
   ```
2. Which missing URLs had clicks or are in the sitemap? They come first.
   ```
   scripts/gsc/compare_crawl_gsc.py --crawl crawl --performance pages.csv
   scripts/redirects/check_status.py --url-file gsc-404.csv
   ```
3. Compare with the previous crawl: what has disappeared since when?
   ```
   scripts/reporting/compare_crawls.py --before crawl-old --after crawl
   ```
4. Group by pattern and sort into: moved, deleted, never existed.
5. For moved pages, find the new address by title, SKU or content.
6. For whole templates, test the route: static file, rewrite rule, application log.

## Tools

- `find_broken_links.py`: broken targets with their source pages.
- `check_status.py`: status of lists from Search Console or the sitemap.
- `compare_crawls.py`: what disappeared since the previous crawl.
- `compare_crawl_gsc.py`: which of the missing URLs had clicks.
- `analyze_logs.py --view errors`: errors that visitors and crawlers really hit.

## Evidence to collect

URL, status, source of the link, clicks and external links, date of the first error, existing equivalent, pattern with number.

## Confirming the root cause

The change that removed the address is identified: release, import, permalink setting, deletion. For links: the template or text that contains the wrong address.

## Recommended solution

| Case | Solution |
|---|---|
| Moved | 301 to the new URL, correct links and sitemap |
| Deleted, equivalent exists | 301 to it |
| Deleted, nothing equivalent | Keep 404 or 410, remove links |
| Broken link | Repair it at the source |
| Rewrite rules missing | Restore them |
| Import recreates items | Keep IDs and slugs on updates, restore the old addresses |
| Noise | Ignore |

Never redirect all 404 to the home page.

## Developer implementation

Single redirects as a map, one line per URL. Nginx:

```nginx
map $uri $moved_to {
    default                    "";
    /products/old-boot         /products/trail-boot-x2;
    /services/sole-repair      /services/resoling/;
}
server {
    # ...
    if ($moved_to) { return 301 $moved_to; }
}
```

`map` belongs in the `http` context. More in [server-config.md](../implementation/server-config.md). Test the list first: `validate_redirect_map.py --offline`.

## Validation procedure

1. `validate_redirect_map.py` passes for all entries.
2. New crawl: no internal link leads to 4xx.
3. An invented URL still returns 404.
4. Clicks of the affected pages appear on the new address after recrawling.

## Potential risks

Pattern redirects catch existing pages. Redirecting to unsuitable targets frustrates visitors and counts as a soft 404.

## Rollback procedure

Remove the new rules or restore the old map. Browsers keep 301 answers: check in a private window.

## Prevention strategy

The CMS creates a redirect on every address change. Imports update instead of deleting. Weekly check for broken links, monthly look at 404 URLs with external links.
