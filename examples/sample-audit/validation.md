# Post-implementation validation

**Site:** https://shop.example.com/  
**Data collected:** 2026-12-22T09:00:00+00:00  
**URLs crawled:** 28  

Compared with data collected 2026-12-01T09:00:00+00:00.

## Result

| issue | before | after | result |
|---|---|---|---|
| Pages carry noindex | 0 | 3 | New issue |
| Indexable pages are missing from the sitemaps | 0 | 1 | New issue |
| Sitemap lists URLs that cannot be indexed | 6 | 3 | Original URLs fixed, others affected |
| Pages have very little main content | 13 | 14 | Accepted earlier |
| Pages have no meta description | 11 | 12 | Worse |
| Structured data could be more complete | 6 | 7 | Worse |
| Several indexable URLs have identical content | 9 | 9 | Not resolved |
| No HSTS header | 1 | 1 | Accepted earlier |
| Internal links go through redirects | 1 | 1 | Not resolved |
| Redirects take several hops | 1 | 1 | Not resolved |
| Temporary redirects where the move looks permanent | 1 | 1 | Not resolved |
| Sitemap lists URLs that do not return 200 | 2 | 2 | Not resolved |
| Indexable pages share the same title | 11 | 11 | Not resolved |
| Parameter URLs are indexable | 4 | 4 | Not resolved |
| Internal links point to error pages | 1 | 0 | Passed |
| Canonicals point to pages with different content | 6 | 0 | Passed |
| Many different pages share one canonical | 6 | 0 | Passed |
| Pages without an internal link | 1 | 0 | Pages now excluded from search |
| Structured data values have the wrong format | 6 | 0 | Passed |

## Details

### Pages carry noindex: New issue

- **Original issue:** not present before
- **Requested fix:** Confirm with the page owner whether each group should be in search. Remove the directive at its source for the pages that should.
- **Before:** 0 URL(s). **After:** 3 URL(s).
- **Newly affected:** https://shop.example.com/guides/boot-care, https://shop.example.com/guides/resoling, https://shop.example.com/guides/leather-types

### Indexable pages are missing from the sitemaps: New issue

- **Original issue:** not present before
- **Requested fix:** Add pages that should rank. Question whether the others should be indexable.
- **Before:** 0 URL(s). **After:** 1 URL(s).
- **Newly affected:** https://shop.example.com/size-guide

### Sitemap lists URLs that cannot be indexed: Original URLs fixed, others affected

- **Original issue:** declares https://shop.example.com/boots/ as canonical (a hint, not a directive)
- **Requested fix:** List only canonical, indexable URLs, or remove the directive if the page should rank.
- **Before:** 6 URL(s). **After:** 3 URL(s).
- **Remaining:** none found
- **Newly affected:** https://shop.example.com/guides/boot-care, https://shop.example.com/guides/resoling, https://shop.example.com/guides/leather-types

### Pages have very little main content: Accepted earlier

- **Original issue:** 36 words of main content in the raw HTML
- **Requested fix:** Judge the page, not the word count: complete it, merge it with a stronger page, or keep it out of the index.
- **Before:** 13 URL(s). **After:** 14 URL(s).
- **Remaining:** https://shop.example.com/, https://shop.example.com/boots/, https://shop.example.com/guides/, https://shop.example.com/about, https://shop.example.com/contact
- **Newly affected:** https://shop.example.com/size-guide

### Pages have no meta description: Worse

- **Original issue:** no meta description
- **Requested fix:** Write descriptions for pages that earn many impressions. Leave the rest to Google.
- **Before:** 11 URL(s). **After:** 12 URL(s).
- **Remaining:** https://shop.example.com/guides/, https://shop.example.com/about, https://shop.example.com/contact, https://shop.example.com/boots/?color=red, https://shop.example.com/boots/?color=red&sort=price
- **Newly affected:** https://shop.example.com/size-guide

### Structured data could be more complete: Worse

- **Original issue:** Product: aggregateRating, review
- **Requested fix:** Add only properties that are true and visible on the page.
- **Before:** 6 URL(s). **After:** 7 URL(s).
- **Remaining:** https://shop.example.com/boots/trail-boot, https://shop.example.com/boots/city-boot, https://shop.example.com/boots/winter-boot, https://shop.example.com/boots/kids-boot, https://shop.example.com/boots/work-boot
- **Newly affected:** https://shop.example.com/boots/rain-boot

### Several indexable URLs have identical content: Not resolved

- **Original issue:** same main text as https://shop.example.com/boots/?color=red, https://shop.example.com/boots/?color=red&sort=price, https://shop.example.com/boots/?color=blue
- **Requested fix:** Decide first whether colours will get lists of their own. Until then, print /boots/ as canonical on all parameter addresses and take the links to them out of the page.
- **Before:** 9 URL(s). **After:** 9 URL(s).
- **Remaining:** https://shop.example.com/boots/, https://shop.example.com/boots/?color=red, https://shop.example.com/boots/?color=red&sort=price, https://shop.example.com/boots/?color=blue, https://shop.example.com/boots/?color=blue&sort=price

### No HSTS header: Accepted earlier

- **Original issue:** no Strict-Transport-Security header
- **Requested fix:** Add Strict-Transport-Security with a short max-age first. Raise it once every subdomain works over HTTPS.
- **Before:** 1 URL(s). **After:** 1 URL(s).
- **Remaining:** https://shop.example.com/

### Internal links go through redirects: Not resolved

- **Original issue:** linked from https://shop.example.com/ and 23 more
- **Requested fix:** Update links, menus and templates to the final URL.
- **Before:** 1 URL(s). **After:** 1 URL(s).
- **Remaining:** https://shop.example.com/sale

### Redirects take several hops: Not resolved

- **Original issue:** 2 hops: https://shop.example.com/sale -> https://shop.example.com/summer-sale -> https://shop.example.com/boots/
- **Requested fix:** Point every old URL straight to the final address and combine host rules into one.
- **Before:** 1 URL(s). **After:** 1 URL(s).
- **Remaining:** https://shop.example.com/sale

### Temporary redirects where the move looks permanent: Not resolved

- **Original issue:** HTTP 302 to https://shop.example.com/summer-sale
- **Requested fix:** Use 301 or 308 when the move is permanent. Keep 302 or 307 for genuinely temporary moves.
- **Before:** 1 URL(s). **After:** 1 URL(s).
- **Remaining:** https://shop.example.com/sale

### Sitemap lists URLs that do not return 200: Not resolved

- **Original issue:** HTTP 301 to https://shop.example.com/boots/
- **Requested fix:** Remove these URLs from the sitemap source, and redirect them where the page moved.
- **Before:** 2 URL(s). **After:** 2 URL(s).
- **Remaining:** https://shop.example.com/boots/old-boot, https://shop.example.com/boots/summer-boot

### Indexable pages share the same title: Not resolved

- **Original issue:** 'Boots | Shop' on 9 pages, for example https://shop.example.com/boots/?color=red
- **Requested fix:** First check whether the pages themselves are duplicates. Then add what makes each page different.
- **Before:** 11 URL(s). **After:** 11 URL(s).
- **Remaining:** https://shop.example.com/boots/, https://shop.example.com/boots/?color=red, https://shop.example.com/boots/?color=red&sort=price, https://shop.example.com/boots/?color=blue, https://shop.example.com/boots/?color=blue&sort=price

### Parameter URLs are indexable: Not resolved

- **Original issue:** sort (sort) on an indexable page
- **Requested fix:** Decide per parameter: canonicalize, stop linking, or block crawling. detect_parameters.py lists each one.
- **Before:** 4 URL(s). **After:** 4 URL(s).
- **Remaining:** https://shop.example.com/boots/?color=red&sort=price, https://shop.example.com/boots/?color=blue&sort=price, https://shop.example.com/boots/?color=green&sort=price, https://shop.example.com/boots/?color=black&sort=price

### Internal links point to error pages: Passed

- **Original issue:** 404, linked from https://shop.example.com/ and 23 more
- **Requested fix:** Publish the size guide again under the same address, because visitors look for it on every product page.
- **Before:** 1 URL(s). **After:** 0 URL(s).
- **Remaining:** none found

### Canonicals point to pages with different content: Passed

- **Original issue:** content differs clearly from https://shop.example.com/boots/
- **Requested fix:** Make unique pages self-referencing. Use the canonical only for duplicates.
- **Before:** 6 URL(s). **After:** 0 URL(s).
- **Remaining:** none found

### Many different pages share one canonical: Passed

- **Original issue:** templates/product.php, line 4: include 'category-head.php'; that file prints the category address as canonical
- **Requested fix:** Generate the canonical from each page's own URL.
- **Before:** 6 URL(s). **After:** 0 URL(s).
- **Remaining:** none found

### Pages without an internal link: Pages now excluded from search

- **Original issue:** in the sitemap, no internal link found
- **Requested fix:** Link valuable pages from a relevant hub or category. Remove or redirect the rest.
- **Before:** 1 URL(s). **After:** 0 URL(s).
- **Remaining:** none found
- **Check:** 1 of 1 URL(s) can no longer be indexed, for example https://shop.example.com/guides/leather-types, and this check covers indexable pages only. If that was the plan, the issue is settled. If not, it is hidden, not fixed.

### Structured data values have the wrong format: Passed

- **Original issue:** Offer: price must be a plain number with a dot as decimal separator: '129,00'
- **Requested fix:** Print ISO 8601 dates, plain decimal prices and absolute URLs.
- **Before:** 6 URL(s). **After:** 0 URL(s).
- **Remaining:** none found

## Changed fields

| url | field | before | after | change |
|---|---|---|---|---|
| https://shop.example.com/guides/boot-care | state | indexable | noindex | regression |
| https://shop.example.com/guides/leather-types | state | indexable | noindex | regression |
| https://shop.example.com/guides/resoling | state | indexable | noindex | regression |
| https://shop.example.com/guides/boot-care | robots |  | noindex | changed |
| https://shop.example.com/guides/leather-types | robots |  | noindex | changed |
| https://shop.example.com/guides/resoling | robots |  | noindex | changed |
| https://shop.example.com/size-guide | status | 404 | 200 | changed |
| https://shop.example.com/boots/city-boot | canonical | https://shop.example.com/boots/ | https://shop.example.com/boots/city-boot | improvement |
| https://shop.example.com/boots/hiking-boot | canonical | https://shop.example.com/boots/ | https://shop.example.com/boots/hiking-boot | improvement |
| https://shop.example.com/boots/kids-boot | canonical | https://shop.example.com/boots/ | https://shop.example.com/boots/kids-boot | improvement |
| https://shop.example.com/boots/trail-boot | canonical | https://shop.example.com/boots/ | https://shop.example.com/boots/trail-boot | improvement |
| https://shop.example.com/boots/winter-boot | canonical | https://shop.example.com/boots/ | https://shop.example.com/boots/winter-boot | improvement |
| https://shop.example.com/boots/work-boot | canonical | https://shop.example.com/boots/ | https://shop.example.com/boots/work-boot | improvement |
| https://shop.example.com/boots/city-boot | state | canonicalized | indexable | improvement |
| https://shop.example.com/boots/hiking-boot | state | canonicalized | indexable | improvement |
| https://shop.example.com/boots/kids-boot | state | canonicalized | indexable | improvement |
| https://shop.example.com/boots/trail-boot | state | canonicalized | indexable | improvement |
| https://shop.example.com/boots/winter-boot | state | canonicalized | indexable | improvement |
| https://shop.example.com/boots/work-boot | state | canonicalized | indexable | improvement |
| https://shop.example.com/size-guide | state | client_error | indexable | improvement |
| https://shop.example.com/boots/rain-boot | new |  | indexable | added |

## Remaining concerns

- A technical pass does not mean Google has processed the change. Check the affected reports in Search Console after recrawling.

## Limits of this analysis

- The crawl reads raw HTML without running JavaScript. Use scripts/rendering/compare_rendered.py where content depends on scripts.
- Not supplied: Search Console (needed for indexing status and Google-selected canonicals).
- Not supplied: Field performance data (needed for Core Web Vitals).
- Not supplied: Access logs (needed to see what Googlebot requests).
- Priorities are estimates from a documented scoring rule, not measurements of ranking effect.
