# Technical SEO audit

**Site:** https://shop.example.com/  
**Data collected:** 2026-12-01T09:00:00+00:00  
**URLs crawled:** 27  

## Data sources

| name | status | detail |
|---|---|---|
| Crawl | used | 27 URLs, raw HTML |
| robots.txt | used | HTTP 200: Parsed as served. |
| XML sitemaps | used | 1 file(s), 16 URLs |
| Page importance | used | 7 page(s) rated by business value or clicks |
| Search Console | not supplied | needed for indexing status and Google-selected canonicals |
| Field performance data | not supplied | needed for Core Web Vitals |
| Access logs | not supplied | needed to see what Googlebot requests |

## Issue overview

| id | priority | issue | urls | evidence | effort |
|---|---|---|---|---|---|
| TSA-001 | Critical | Many different pages share one canonical | 6 of 22 checked URLs | Verified issue | low |
| TSA-002 | High | Several indexable URLs have identical content | 9 of 16 checked URLs | Verified issue | medium |
| TSA-007 | High | Canonicals point to pages with different content | 6 of 22 checked URLs | Verified issue | medium |
| TSA-003 | Medium | Sitemap lists URLs that cannot be indexed | 6 of 16 checked URLs | Verified issue | low |
| TSA-004 | Medium | Indexable pages share the same title | 11 of 16 checked URLs | Verified issue | medium |
| TSA-005 | Medium | Sitemap lists URLs that do not return 200 | 2 of 16 checked URLs | Verified issue | low |
| TSA-006 | Medium | Structured data values have the wrong format | 6 of 22 checked URLs | Verified issue | low |
| TSA-008 | Medium | Internal links point to error pages | 1 of 27 checked URLs | Verified issue | low |
| TSA-009 | Medium | Pages have very little main content | 13 of 16 checked URLs | Potential issue | high |
| TSA-010 | Medium | Pages without an internal link | 1 of 16 checked URLs | Potential issue | medium |
| TSA-011 | Medium | Parameter URLs are indexable | 4 of 16 checked URLs | Potential issue | medium |
| TSA-012 | Low | Redirects take several hops | 1 of 27 checked URLs | Verified issue | low |
| TSA-013 | Low | Internal links go through redirects | 1 of 27 checked URLs | Verified issue | low |
| TSA-014 | Low | Temporary redirects where the move looks permanent | 1 of 27 checked URLs | Potential issue | low |
| TSA-015 | Low | Structured data could be more complete | 6 of 22 checked URLs | Recommendation | medium |
| TSA-016 | Low | No HSTS header | whole site | Recommendation | low |
| TSA-017 | Low | Pages have no meta description | 11 of 16 checked URLs | Recommendation | medium |

## Indexability of crawled URLs

| state | urls |
|---|---|
| indexable | 16 |
| canonicalized | 6 |
| redirect | 3 |
| client error | 2 |

## Issues in detail

### TSA-001 Many different pages share one canonical

- **Priority:** Critical (score 77.3: impact 0.94, reach 4/5, business importance 4/5, confidence 1.00)
- **Evidence:** Verified issue, source: crawl
- **Affected:** 6 of 22 checked URLs. 6 of 6 affected URLs match /boots/{slug}: look for a cause in that template or route.
- **Severity:** critical. **Effort:** low. **Risk of the change:** low.
- **Business impact (estimate):** Google may show a different page than intended, or merge pages that should stand alone. Importance of the affected pages: 4/5.
- **Status:** open

**Why it matters.** If Google follows the tag, all these pages disappear from search in favour of one.

| url | observed | expected |
|---|---|---|
| https://shop.example.com/boots/trail-boot | templates/product.php, line 4: include 'category-head.php'; that file prints the category address as canonical | the product's own address |
| https://shop.example.com/boots/trail-boot | canonical is https://shop.example.com/boots/, the same on 6 pages | a self-referencing canonical on every unique page |
| https://shop.example.com/boots/city-boot | canonical is https://shop.example.com/boots/, the same on 6 pages | a self-referencing canonical on every unique page |
| https://shop.example.com/boots/winter-boot | canonical is https://shop.example.com/boots/, the same on 6 pages | a self-referencing canonical on every unique page |
| https://shop.example.com/boots/kids-boot | canonical is https://shop.example.com/boots/, the same on 6 pages | a self-referencing canonical on every unique page |
| https://shop.example.com/boots/work-boot | canonical is https://shop.example.com/boots/, the same on 6 pages | a self-referencing canonical on every unique page |
| https://shop.example.com/boots/hiking-boot | canonical is https://shop.example.com/boots/, the same on 6 pages | a self-referencing canonical on every unique page |

**Root cause (confirmed).** The product template includes the head of the category template, which prints the category address as canonical. Confirmed by: On the staging copy, a separate head for products gave all six products their own canonical. Undoing it brought the fault back.

**Recommendation.** Generate the canonical from each page's own URL.

**Validation.** Re-crawl the template and confirm self-referencing canonicals.

### TSA-002 Several indexable URLs have identical content

- **Priority:** High (score 68.8: impact 0.69, reach 5/5, business importance 5/5, confidence 1.00)
- **Evidence:** Verified issue, source: crawl
- **Affected:** 9 of 16 checked URLs. 9 of 9 affected URLs match /boots/: look for a cause in that section.
- **Severity:** medium. **Effort:** medium. **Risk of the change:** medium.
- **Business impact (estimate):** Pages compete with copies of themselves or give little reason to be indexed. Importance of the affected pages: 5/5.
- **Fix first:** TSA-011 Parameter URLs are indexable
- **Status:** open

**Why it matters.** Google indexes one of them and may not choose the one you want.

**Observed.** 1 group(s) of identical pages.

| url | observed | expected |
|---|---|---|
| https://shop.example.com/boots/ | same main text as https://shop.example.com/boots/?color=red, https://shop.example.com/boots/?color=red&sort=price, https://shop.example.com/boots/?color=blue | one indexable URL per piece of content |

_1 example for 9 affected URLs. The findings file lists them._

**Root cause (confirmed).** The colour links only add a parameter. The category template ignores it and prints the same list, with the parameter address as canonical. Confirmed by: The main text of /boots/ and of all eight parameter addresses is identical in the crawl, and category.php does not read the parameter.

**Recommendation.** Decide first whether colours will get lists of their own. Until then, print /boots/ as canonical on all parameter addresses and take the links to them out of the page.

**Validation.** Run find_duplicates.py and compare Google-selected canonicals in URL Inspection.

### TSA-007 Canonicals point to pages with different content

- **Priority:** High (score 51.6: impact 0.62, reach 4/5, business importance 4/5, confidence 1.00)
- **Evidence:** Verified issue, source: crawl
- **Affected:** 6 of 22 checked URLs. 6 of 6 affected URLs match /boots/{slug}: look for a cause in that template or route.
- **Severity:** medium. **Effort:** medium. **Risk of the change:** low.
- **Business impact (estimate):** Google may show a different page than intended, or merge pages that should stand alone. Importance of the affected pages: 4/5.
- **Fix first:** TSA-001 Many different pages share one canonical
- **Status:** open

**Why it matters.** A canonical is for duplicates. When the content differs Google may ignore it, or this page loses its place in search.

| url | observed | expected |
|---|---|---|
| https://shop.example.com/boots/trail-boot | content differs clearly from https://shop.example.com/boots/ | a canonical only between duplicate or near-duplicate pages |
| https://shop.example.com/boots/city-boot | content differs clearly from https://shop.example.com/boots/ | a canonical only between duplicate or near-duplicate pages |
| https://shop.example.com/boots/winter-boot | content differs clearly from https://shop.example.com/boots/ | a canonical only between duplicate or near-duplicate pages |
| https://shop.example.com/boots/kids-boot | content differs clearly from https://shop.example.com/boots/ | a canonical only between duplicate or near-duplicate pages |
| https://shop.example.com/boots/work-boot | content differs clearly from https://shop.example.com/boots/ | a canonical only between duplicate or near-duplicate pages |
| https://shop.example.com/boots/hiking-boot | content differs clearly from https://shop.example.com/boots/ | a canonical only between duplicate or near-duplicate pages |

**Root cause (confirmed).** Same fault as the shared canonical: products name the category page, which has other content. Confirmed by: Both issues list the same six URLs, and the test on staging removed both.

**Recommendation.** Make unique pages self-referencing. Use the canonical only for duplicates.

**Validation.** Compare Google-selected and declared canonicals in URL Inspection.

### TSA-003 Sitemap lists URLs that cannot be indexed

- **Priority:** Medium (score 41.2: impact 0.50, reach 4/5, business importance 4/5, confidence 1.00)
- **Evidence:** Verified issue, source: sitemap and crawl
- **Affected:** 6 of 16 checked URLs. 6 of 6 affected URLs match /boots/{slug}: look for a cause in that template or route.
- **Severity:** medium. **Effort:** low. **Risk of the change:** low.
- **Business impact (estimate):** Search engines get an unreliable list of the site's pages. Importance of the affected pages: 4/5.
- **Fix first:** TSA-001 Many different pages share one canonical
- **Status:** open

**Why it matters.** The sitemap asks for indexing while the page declines it.

| url | observed | expected |
|---|---|---|
| https://shop.example.com/boots/trail-boot | declares https://shop.example.com/boots/ as canonical (a hint, not a directive) | only canonical, indexable URLs in the sitemap |
| https://shop.example.com/boots/city-boot | declares https://shop.example.com/boots/ as canonical (a hint, not a directive) | only canonical, indexable URLs in the sitemap |
| https://shop.example.com/boots/winter-boot | declares https://shop.example.com/boots/ as canonical (a hint, not a directive) | only canonical, indexable URLs in the sitemap |
| https://shop.example.com/boots/kids-boot | declares https://shop.example.com/boots/ as canonical (a hint, not a directive) | only canonical, indexable URLs in the sitemap |
| https://shop.example.com/boots/work-boot | declares https://shop.example.com/boots/ as canonical (a hint, not a directive) | only canonical, indexable URLs in the sitemap |
| https://shop.example.com/boots/hiking-boot | declares https://shop.example.com/boots/ as canonical (a hint, not a directive) | only canonical, indexable URLs in the sitemap |

**Possible root causes (hypotheses to test).** Noindex or canonical rules not applied to the sitemap generator.

**Recommendation.** List only canonical, indexable URLs, or remove the directive if the page should rank.

**Validation.** Run compare_sitemap_crawl.py.

### TSA-004 Indexable pages share the same title

- **Priority:** Medium (score 37.5: impact 0.38, reach 5/5, business importance 5/5, confidence 1.00)
- **Evidence:** Verified issue, source: crawl
- **Affected:** 11 of 16 checked URLs. 9 of 11 affected URLs match /boots/: look for a cause in that section.
- **Severity:** low. **Effort:** medium. **Risk of the change:** low.
- **Business impact (estimate):** Results in search describe pages poorly. Importance of the affected pages: 5/5.
- **Fix first:** TSA-002 Several indexable URLs have identical content; TSA-011 Parameter URLs are indexable
- **Status:** open

**Why it matters.** Same titles make pages hard to tell apart and can reveal duplicate pages.

**Observed.** 2 text(s) shared by several indexable pages.

| url | observed | expected |
|---|---|---|
| https://shop.example.com/boots/ | 'Boots \| Shop' on 9 pages, for example https://shop.example.com/boots/?color=red | a distinct title per page |
| https://shop.example.com/about | 'Shop' on 2 pages, for example https://shop.example.com/contact | a distinct title per page |

_2 examples for 11 affected URLs. The findings file lists them._

**Possible root causes (hypotheses to test).** Missing variable in the template; Several URLs for one page; Paginated series.

**Recommendation.** First check whether the pages themselves are duplicates. Then add what makes each page different.

**Validation.** Run find_duplicates.py and confirm that the groups are gone.

### TSA-005 Sitemap lists URLs that do not return 200

- **Priority:** Medium (score 32.5: impact 0.50, reach 3/5, business importance 3/5, confidence 1.00)
- **Evidence:** Verified issue, source: sitemap and crawl
- **Affected:** 2 of 16 checked URLs. The affected URLs share no pattern: check them individually.
- **Severity:** medium. **Effort:** low. **Risk of the change:** low.
- **Business impact (estimate):** Search engines get an unreliable list of the site's pages. Importance of the affected pages: 3/5.
- **Status:** open

**Why it matters.** A sitemap should name only final URLs. Errors and redirects waste requests and weaken it as a signal.

| url | observed | expected |
|---|---|---|
| https://shop.example.com/boots/old-boot | HTTP 301 to https://shop.example.com/boots/ | HTTP 200 |
| https://shop.example.com/boots/summer-boot | HTTP 404 | HTTP 200 |

**Possible root causes (hypotheses to test).** File not regenerated after URLs changed; Deleted pages still exported.

**Recommendation.** Remove these URLs from the sitemap source, and redirect them where the page moved.

**Validation.** Run compare_sitemap_crawl.py.

### TSA-006 Structured data values have the wrong format

- **Priority:** Medium (score 30.9: impact 0.38, reach 4/5, business importance 4/5, confidence 1.00)
- **Evidence:** Verified issue, source: crawl
- **Affected:** 6 of 22 checked URLs. 6 of 6 affected URLs match /boots/{slug}: look for a cause in that template or route.
- **Severity:** medium. **Effort:** low. **Risk of the change:** low.
- **Business impact (estimate):** Rich results may be missing. Importance of the affected pages: 4/5.
- **Status:** open

**Why it matters.** A badly formatted date, price or URL can make the property unusable.

| url | observed | expected |
|---|---|---|
| https://shop.example.com/boots/trail-boot | Offer: price must be a plain number with a dot as decimal separator: '129,00' | values in the documented format |
| https://shop.example.com/boots/city-boot | Offer: price must be a plain number with a dot as decimal separator: '149,00' | values in the documented format |
| https://shop.example.com/boots/winter-boot | Offer: price must be a plain number with a dot as decimal separator: '169,00' | values in the documented format |
| https://shop.example.com/boots/kids-boot | Offer: price must be a plain number with a dot as decimal separator: '79,00' | values in the documented format |
| https://shop.example.com/boots/work-boot | Offer: price must be a plain number with a dot as decimal separator: '139,00' | values in the documented format |
| https://shop.example.com/boots/hiking-boot | Offer: price must be a plain number with a dot as decimal separator: '189,00' | values in the documented format |

**Root cause (confirmed).** The template formats the price for readers (129,00) and prints the same text in the structured data. Confirmed by: product.php calls number_format($price, 2, ',', '.') once and uses the result in both places.

**Recommendation.** Print ISO 8601 dates, plain decimal prices and absolute URLs.

**Validation.** Run validate_structured_data.py and the Rich Results Test.

### TSA-008 Internal links point to error pages

- **Priority:** Medium (score 23.8: impact 0.50, reach 2/5, business importance 2/5, confidence 1.00)
- **Evidence:** Verified issue, source: crawl
- **Affected:** 1 of 27 checked URLs.
- **Severity:** medium. **Effort:** low. **Risk of the change:** low.
- **Business impact (estimate):** Important pages are harder to find for visitors and crawlers. Importance of the affected pages: 2/5 (assumed, because no importance was supplied for them).
- **Status:** open

**Why it matters.** Visitors and crawlers reach a dead end, and the link passes nothing to a live page.

**Observed.** 24 link(s) point at 1 URL(s) that return an error.

| url | observed | expected |
|---|---|---|
| https://shop.example.com/size-guide | 404, linked from https://shop.example.com/ and 23 more | a link to a URL that returns 200 |

**Root cause (confirmed).** The footer links to the size guide, which was deleted together with the old help pages. Confirmed by: The page is in the content backup of 2 November and missing in that of 9 November.

**Recommendation.** Publish the size guide again under the same address, because visitors look for it on every product page.

**Validation.** Re-crawl and confirm that no internal link returns 4xx or 5xx.

### TSA-009 Pages have very little main content

- **Priority:** Medium (score 21.9: impact 0.44, reach 5/5, business importance 5/5, confidence 0.50)
- **Evidence:** Potential issue, source: crawl
- **Affected:** 13 of 16 checked URLs. Almost every checked URL is affected: look for a sitewide cause (server, CDN, global template).
- **Severity:** low. **Effort:** high. **Risk of the change:** low.
- **Business impact (estimate):** Pages compete with copies of themselves or give little reason to be indexed. Importance of the affected pages: 5/5.
- **Status:** accepted

**Why it matters.** Pages that offer little of their own are often crawled and then left out of the index.

**Observed.** Reviewed on 1 December: home, category, contact and about pages do their job with little text. The parameter addresses belong to the duplicate content issue.

| url | observed | expected |
|---|---|---|
| https://shop.example.com/ | 36 words of main content in the raw HTML | enough content to serve the visit |
| https://shop.example.com/boots/ | 59 words of main content in the raw HTML | enough content to serve the visit |
| https://shop.example.com/guides/ | 19 words of main content in the raw HTML | enough content to serve the visit |
| https://shop.example.com/about | 20 words of main content in the raw HTML | enough content to serve the visit |
| https://shop.example.com/contact | 20 words of main content in the raw HTML | enough content to serve the visit |
| https://shop.example.com/boots/?color=red | 59 words of main content in the raw HTML | enough content to serve the visit |
| https://shop.example.com/boots/?color=red&sort=price | 59 words of main content in the raw HTML | enough content to serve the visit |
| https://shop.example.com/boots/?color=blue | 59 words of main content in the raw HTML | enough content to serve the visit |

_8 examples for 13 affected URLs. The findings file lists them._

**Possible root causes (hypotheses to test).** Empty category or tag page; Content loaded by JavaScript; Template with only an image or form.

**Recommendation.** Judge the page, not the word count: complete it, merge it with a stronger page, or keep it out of the index.

**Validation.** Check the page indexing status of the group after Google has crawled it again.

### TSA-010 Pages without an internal link

- **Priority:** Medium (score 20.5: impact 0.69, reach 3/5, business importance 2/5, confidence 0.50)
- **Evidence:** Potential issue, source: crawl and sitemap
- **Affected:** 1 of 16 checked URLs.
- **Severity:** medium. **Effort:** medium. **Risk of the change:** low.
- **Business impact (estimate):** Important pages are harder to find for visitors and crawlers. Importance of the affected pages: 2/5 (assumed, because no importance was supplied for them).
- **Status:** open

**Why it matters.** Pages known only from the sitemap get weaker signals and are often crawled less.

| url | observed | expected |
|---|---|---|
| https://shop.example.com/guides/leather-types | in the sitemap, no internal link found | at least one crawlable internal link |

**Possible root causes (hypotheses to test).** Page left out of menus and listings; Links added only by JavaScript; Crawl stopped early.

**Recommendation.** Link valuable pages from a relevant hub or category. Remove or redirect the rest.

**Validation.** Re-crawl completely and confirm at least one internal link.

### TSA-011 Parameter URLs are indexable

- **Priority:** Medium (score 20.2: impact 0.56, reach 4/5, business importance 2/5, confidence 0.50)
- **Evidence:** Potential issue, source: crawl
- **Affected:** 4 of 16 checked URLs. The affected URLs share no pattern: check them individually.
- **Severity:** medium. **Effort:** medium. **Risk of the change:** medium.
- **Business impact (estimate):** Duplicate addresses dilute signals and use up crawling. Importance of the affected pages: 2/5 (assumed, because no importance was supplied for them).
- **Status:** open

**Why it matters.** Sorted, tracked or searched versions of a page compete with it and use up crawling.

| url | observed | expected |
|---|---|---|
| https://shop.example.com/boots/?color=red&sort=price | sort (sort) on an indexable page | a canonical to the clean URL, or no crawlable link to it |
| https://shop.example.com/boots/?color=blue&sort=price | sort (sort) on an indexable page | a canonical to the clean URL, or no crawlable link to it |
| https://shop.example.com/boots/?color=green&sort=price | sort (sort) on an indexable page | a canonical to the clean URL, or no crawlable link to it |
| https://shop.example.com/boots/?color=black&sort=price | sort (sort) on an indexable page | a canonical to the clean URL, or no crawlable link to it |

**Possible root causes (hypotheses to test).** No canonical to the clean URL; Filter and sort links are crawlable.

**Recommendation.** Decide per parameter: canonicalize, stop linking, or block crawling. detect_parameters.py lists each one.

**Validation.** Re-crawl and confirm that only intended parameters are indexable.

### TSA-012 Redirects take several hops

- **Priority:** Low (score 18.7: impact 0.31, reach 2/5, business importance 3/5, confidence 1.00)
- **Evidence:** Verified issue, source: crawl
- **Affected:** 1 of 27 checked URLs.
- **Severity:** low. **Effort:** low. **Risk of the change:** low.
- **Business impact (estimate):** Old addresses lose value or load slowly. Importance of the affected pages: 3/5.
- **Status:** open

**Why it matters.** Each hop adds delay, and Google advises keeping chains ideally at three hops or fewer.

| url | observed | expected |
|---|---|---|
| https://shop.example.com/sale | 2 hops: https://shop.example.com/sale -&gt; https://shop.example.com/summer-sale -&gt; https://shop.example.com/boots/ | one hop to https://shop.example.com/boots/ |

**Possible root causes (hypotheses to test).** Rules from successive migrations; Separate rules for protocol, host and path.

**Recommendation.** Point every old URL straight to the final address and combine host rules into one.

**Validation.** Trace the URLs and confirm one hop.

### TSA-013 Internal links go through redirects

- **Priority:** Low (score 14.9: impact 0.25, reach 2/5, business importance 3/5, confidence 1.00)
- **Evidence:** Verified issue, source: crawl
- **Affected:** 1 of 27 checked URLs.
- **Severity:** low. **Effort:** low. **Risk of the change:** low.
- **Business impact (estimate):** Important pages are harder to find for visitors and crawlers. Importance of the affected pages: 3/5.
- **Fix first:** TSA-012 Redirects take several hops
- **Status:** open

**Why it matters.** Direct links are faster and send one consistent signal about the preferred URL.

**Observed.** 24 internal link(s) go through a redirect.

| url | observed | expected |
|---|---|---|
| https://shop.example.com/sale | linked from https://shop.example.com/ and 23 more | link straight to https://shop.example.com/boots/ |

**Possible root causes (hypotheses to test).** URLs changed after the links were written; Links to http or the other www variant; Missing or extra trailing slash.

**Recommendation.** Update links, menus and templates to the final URL.

**Validation.** Re-crawl and confirm that no internal link returns 3xx.

### TSA-014 Temporary redirects where the move looks permanent

- **Priority:** Low (score 7.5: impact 0.25, reach 2/5, business importance 3/5, confidence 0.50)
- **Evidence:** Potential issue, source: crawl
- **Affected:** 1 of 27 checked URLs.
- **Severity:** low. **Effort:** low. **Risk of the change:** low.
- **Business impact (estimate):** Old addresses lose value or load slowly. Importance of the affected pages: 3/5.
- **Status:** open

**Why it matters.** 302, 303 and 307 are weak canonical signals, so Google may keep the old URL.

| url | observed | expected |
|---|---|---|
| https://shop.example.com/sale | HTTP 302 to https://shop.example.com/summer-sale | 301 or 308 if the move is permanent |

**Possible root causes (hypotheses to test).** Framework or plugin default; Redirect added for a test and never changed.

**Recommendation.** Use 301 or 308 when the move is permanent. Keep 302 or 307 for genuinely temporary moves.

**Validation.** Request the URL and check the status code.

### TSA-015 Structured data could be more complete

- **Priority:** Low (score 7.2: impact 0.12, reach 4/5, business importance 4/5, confidence 0.70)
- **Evidence:** Recommendation, source: crawl
- **Affected:** 6 of 22 checked URLs. 6 of 6 affected URLs match /boots/{slug}: look for a cause in that template or route.
- **Severity:** low. **Effort:** medium. **Risk of the change:** low.
- **Business impact (estimate):** Rich results may be missing. Importance of the affected pages: 4/5.
- **Status:** open

**Why it matters.** Recommended properties can add detail to a rich result, but they are optional.

| url | observed | expected |
|---|---|---|
| https://shop.example.com/boots/trail-boot | Product: aggregateRating, review | recommended properties where the information is true and visible |
| https://shop.example.com/boots/city-boot | Product: aggregateRating, review | recommended properties where the information is true and visible |
| https://shop.example.com/boots/winter-boot | Product: aggregateRating, review | recommended properties where the information is true and visible |
| https://shop.example.com/boots/kids-boot | Product: aggregateRating, review | recommended properties where the information is true and visible |
| https://shop.example.com/boots/work-boot | Product: aggregateRating, review | recommended properties where the information is true and visible |
| https://shop.example.com/boots/hiking-boot | Product: aggregateRating, review | recommended properties where the information is true and visible |

**Possible root causes (hypotheses to test).** Data not collected; Plugin field left empty.

**Recommendation.** Add only properties that are true and visible on the page.

**Validation.** Test in the Rich Results Test.

### TSA-016 No HSTS header

- **Priority:** Low (score 4.4: impact 0.06, reach 5/5, business importance 5/5, confidence 0.70)
- **Evidence:** Recommendation, source: crawl
- **Affected:** whole site. This concerns the whole site.
- **Severity:** low. **Effort:** low. **Risk of the change:** medium.
- **Business impact (estimate):** Browsers may warn visitors, and trust suffers. Importance of the affected pages: 5/5.
- **Status:** accepted

**Why it matters.** HSTS lets browsers skip the insecure request. It is a security and speed measure, not a ranking factor.

**Observed.** Planned together with the new server in spring.

| url | observed | expected |
|---|---|---|
| https://shop.example.com/ | no Strict-Transport-Security header | HSTS once every host works over HTTPS |

**Possible root causes (hypotheses to test).** Header not configured.

**Recommendation.** Add Strict-Transport-Security with a short max-age first. Raise it once every subdomain works over HTTPS.

**Validation.** Check the response header.

### TSA-017 Pages have no meta description

- **Priority:** Low (score 0.0: impact 0.00, reach 5/5, business importance 2/5, confidence 0.70)
- **Evidence:** Recommendation, source: crawl
- **Affected:** 11 of 16 checked URLs. The affected URLs share no pattern: check them individually.
- **Severity:** low. **Effort:** medium. **Risk of the change:** low.
- **Business impact (estimate):** Results in search describe pages poorly. Importance of the affected pages: 2/5 (assumed, because no importance was supplied for them).
- **Status:** open

**Why it matters.** Google then builds the snippet from the page. The description is not a ranking factor.

| url | observed | expected |
|---|---|---|
| https://shop.example.com/guides/ | no meta description | a page-specific summary on pages that earn clicks |
| https://shop.example.com/about | no meta description | a page-specific summary on pages that earn clicks |
| https://shop.example.com/contact | no meta description | a page-specific summary on pages that earn clicks |
| https://shop.example.com/boots/?color=red | no meta description | a page-specific summary on pages that earn clicks |
| https://shop.example.com/boots/?color=red&sort=price | no meta description | a page-specific summary on pages that earn clicks |
| https://shop.example.com/boots/?color=blue | no meta description | a page-specific summary on pages that earn clicks |
| https://shop.example.com/boots/?color=blue&sort=price | no meta description | a page-specific summary on pages that earn clicks |
| https://shop.example.com/boots/?color=green | no meta description | a page-specific summary on pages that earn clicks |

_8 examples for 11 affected URLs. The findings file lists them._

**Possible root causes (hypotheses to test).** Field left empty; Template without a fallback.

**Recommendation.** Write descriptions for pages that earn many impressions. Leave the rest to Google.

**Validation.** Compare click-through rate for the changed pages over several weeks.

## Limits of this analysis

- The crawl reads raw HTML without running JavaScript. Use scripts/rendering/compare_rendered.py where content depends on scripts.
- Not supplied: Search Console (needed for indexing status and Google-selected canonicals).
- Not supplied: Field performance data (needed for Core Web Vitals).
- Not supplied: Access logs (needed to see what Googlebot requests).
- Priorities are estimates from a documented scoring rule, not measurements of ranking effect.
