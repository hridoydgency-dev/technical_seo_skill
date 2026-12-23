# Workflow: indexing investigation

Read this for "why is this page not in Google", for Search Console reasons, and for lists of URLs that are not indexed.

## Contents

- [Checklist](#checklist)
- [Before you start](#before-you-start)
- [Steps](#steps)
- [Which playbook for which status](#which-playbook-for-which-status)
- [Answer](#answer)

## Checklist

```
- [ ] 1  URLs collected, unwanted ones removed
- [ ] 2  Search Console status and date of the last crawl
- [ ] 3  HTTP status and redirects
- [ ] 4  robots.txt
- [ ] 5  Meta robots and X-Robots-Tag
- [ ] 6  Declared and Google-selected canonical
- [ ] 7  Sitemap entry
- [ ] 8  Internal links and depth
- [ ] 9  Rendered content
- [ ] 10 Content of its own compared with indexed siblings
- [ ] 11 Root cause with evidence class
- [ ] 12 Correction and validation plan
```

## Before you start

- **Should the URL be in search at all?** Redirects, parameters, feeds, carts and duplicates are supposed to be missing. Say so and leave them out.
- **Is it really missing?** URL Inspection decides. A `site:` search is not evidence.
- **How old is the page?** Under two weeks without crawl means waiting, plus better links.
- **One URL or a pattern?** With more than ten URLs, work on templates instead of single pages.

## Steps

1. **Collect.** Save the URLs in `urls.txt`, one per line, or use the Search Console export directly.

2. **Status in Google.** With access through the API:

   ```
   scripts/gsc/inspect_urls.py --site sc-domain:example.com --url-file urls.txt --format json --out inspection.json
   ```

   Without: ask for the export of the reason, or for the text of URL Inspection for two or three examples. How to get a token: [google-search-console.md](../tools/google-search-console.md).

3. **Status, robots, noindex, canonical** (steps 3 to 6) in one pass on the live pages:

   ```
   scripts/indexability/classify_indexability.py --url-file urls.txt
   ```

   | Result | Meaning |
   |---|---|
   | Not `indexable` | Technical reason found. Is it intended? Go to the playbook |
   | `indexable`, but Google names an old reason | Compare the date of the last crawl with the date of the correction |
   | `indexable`, Google has no reason to exclude it | Continue with steps 7 to 10 |

4. **Sitemap and links** (steps 7 and 8). This needs a crawl of the site.

   ```
   scripts/crawler/crawl_site.py --url https://example.com --out-dir crawl --sitemap
   scripts/gsc/compare_crawl_gsc.py --crawl crawl --not-indexed "Crawled - currently not indexed=crawled.csv" --inspection inspection.json --by directory
   scripts/links/extract_links.py --crawl crawl --to https://example.com/services/resoling
   ```

5. **Rendered content** (step 9):

   ```
   scripts/rendering/compare_rendered.py --url-file samples.txt
   ```

   The better source is "View crawled page" in URL Inspection: it shows what Google has stored, not what a browser sees today.

6. **Content of its own** (step 10). Choose five affected and five indexed pages of the *same* template and compare text, links, depth and age.

   ```
   scripts/metadata/find_duplicates.py --crawl crawl --field content
   ```

7. **Root cause** (step 11). It must explain why these pages are missing *and* why the others are not. If the evidence does not separate the two groups, the cause is still unknown.

8. **Correction and validation** (step 12). Follow the playbook. Agree on dates: technical check at once, recrawl after days, share of the template after four and eight weeks.

## Which playbook for which status

| Status in Search Console | Playbook |
|---|---|
| Crawled - currently not indexed | [crawled-not-indexed.md](../references/troubleshooting/crawled-not-indexed.md) |
| Discovered - currently not indexed | [discovered-not-indexed.md](../references/troubleshooting/discovered-not-indexed.md) |
| URL is unknown to Google | [important-urls-not-discovered.md](../references/troubleshooting/important-urls-not-discovered.md) |
| Duplicate without user-selected canonical | [duplicate-no-user-canonical.md](../references/troubleshooting/duplicate-no-user-canonical.md) |
| Duplicate, Google chose different canonical than user | [google-chose-different-canonical.md](../references/troubleshooting/google-chose-different-canonical.md) |
| Alternate page with proper canonical tag | Correct, no action |
| Page with redirect | Correct if intended |
| Blocked by robots.txt; Indexed, though blocked | [blocked-by-robots.md](../references/troubleshooting/blocked-by-robots.md) |
| Excluded by 'noindex' tag | [excluded-by-noindex.md](../references/troubleshooting/excluded-by-noindex.md) |
| Soft 404 | [soft-404.md](../references/troubleshooting/soft-404.md) |
| Not found (404) | [unexpected-404s.md](../references/troubleshooting/unexpected-404s.md) |
| Blocked due to unauthorized request (401), access forbidden (403) | [unexpected-404s.md](../references/troubleshooting/unexpected-404s.md), check firewall and login |
| Server error (5xx) | [server-errors-5xx.md](../references/troubleshooting/server-errors-5xx.md) |
| Redirect error | [redirect-loops.md](../references/troubleshooting/redirect-loops.md) |
| Page indexed without content | [javascript-content-not-rendered.md](../references/troubleshooting/javascript-content-not-rendered.md) |
| Submitted sitemap, few indexed | [sitemap-urls-not-indexed.md](../references/troubleshooting/sitemap-urls-not-indexed.md) |

One status can have several causes at the same time. Split the list by template before you explain it.

## Answer

State for the list as a whole: how many URLs should not be indexed anyway, how many have a technical reason, how many are eligible and still missing. Then the cause per group with evidence class, the correction, and how success will be measured. Never promise that a change leads to indexing.
