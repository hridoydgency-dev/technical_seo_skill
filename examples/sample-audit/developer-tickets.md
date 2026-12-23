# Developer implementation report

**Site:** https://shop.example.com/  
**Data collected:** 2026-12-01T09:00:00+00:00  
**URLs crawled:** 27  

Review each ticket against the existing code before changing anything. Test on staging, keep a backup, and deploy only after approval.

## TSA-001 Many different pages share one canonical

**Requirement.** Generate the canonical from each page's own URL.

- **Priority:** Critical. **Effort:** low. **Risk:** low.
- **Component:** templates/product.php
- **Affected:** 6 of 22 checked URLs. 6 of 6 affected URLs match /boots/{slug}: look for a cause in that template or route.
- **Current behaviour (observed):** templates/product.php, line 4: include 'category-head.php'; that file prints the category address as canonical
- **Expected behaviour:** the product's own address
- **Example:** https://shop.example.com/boots/trail-boot
- **Root cause (confirmed):** The product template includes the head of the category template, which prints the category address as canonical.

**Implementation guidance.**

Give the product template its own head and build the canonical from the product's address, without query string:

```php
<link rel="canonical" href="<?= htmlspecialchars('https://shop.example.com/boots/' . rawurlencode($product['slug']), ENT_QUOTES) ?>">
```

Recipe with tests and rollback: `references/implementation/html-head.md`.

**Acceptance criteria.**

- The example URL shows the expected behaviour: the product's own address.
- URLs outside the affected group behave as before.
- The change is recorded with date, author and reason.

**Test procedure.** Re-crawl the template and confirm self-referencing canonicals.

**Rollback.** Restore the previous version of the changed file or setting, clear caches, and repeat the test procedure.

## TSA-002 Several indexable URLs have identical content

**Requirement.** Decide first whether colours will get lists of their own. Until then, print /boots/ as canonical on all parameter addresses and take the links to them out of the page.

- **Priority:** High. **Effort:** medium. **Risk:** medium.
- **Component:** templates/category.php
- **Affected:** 9 of 16 checked URLs. 9 of 9 affected URLs match /boots/: look for a cause in that section.
- **Current behaviour (observed):** same main text as https://shop.example.com/boots/?color=red, https://shop.example.com/boots/?color=red&sort=price, https://shop.example.com/boots/?color=blue
- **Expected behaviour:** one indexable URL per piece of content
- **Example:** https://shop.example.com/boots/
- **Root cause (confirmed):** The colour links only add a parameter. The category template ignores it and prints the same list, with the parameter address as canonical.
- **Fix first:** TSA-011 Parameter URLs are indexable

**Implementation guidance.** See `references/canonicalization.md` in the skill. Choose the example that matches the stack in use.

**Acceptance criteria.**

- The example URL shows the expected behaviour: one indexable URL per piece of content.
- URLs outside the affected group behave as before.
- The change is recorded with date, author and reason.

**Test procedure.** Run find_duplicates.py and compare Google-selected canonicals in URL Inspection.

**Rollback.** Restore the previous version of the changed file or setting, clear caches, and repeat the test procedure.

## TSA-007 Canonicals point to pages with different content

**Requirement.** Make unique pages self-referencing. Use the canonical only for duplicates.

- **Priority:** High. **Effort:** medium. **Risk:** low.
- **Component:** templates/product.php
- **Affected:** 6 of 22 checked URLs. 6 of 6 affected URLs match /boots/{slug}: look for a cause in that template or route.
- **Current behaviour (observed):** content differs clearly from https://shop.example.com/boots/
- **Expected behaviour:** a canonical only between duplicate or near-duplicate pages
- **Example:** https://shop.example.com/boots/trail-boot
- **Root cause (confirmed):** Same fault as the shared canonical: products name the category page, which has other content.
- **Fix first:** TSA-001 Many different pages share one canonical

**Implementation guidance.** See `references/canonicalization.md` in the skill. Choose the example that matches the stack in use.

**Acceptance criteria.**

- The example URL shows the expected behaviour: a canonical only between duplicate or near-duplicate pages.
- URLs outside the affected group behave as before.
- The change is recorded with date, author and reason.

**Test procedure.** Compare Google-selected and declared canonicals in URL Inspection.

**Rollback.** Restore the previous version of the changed file or setting, clear caches, and repeat the test procedure.

## TSA-003 Sitemap lists URLs that cannot be indexed

**Requirement.** List only canonical, indexable URLs, or remove the directive if the page should rank.

- **Priority:** Medium. **Effort:** low. **Risk:** low.
- **Component:** Sitemap generator
- **Affected:** 6 of 16 checked URLs. 6 of 6 affected URLs match /boots/{slug}: look for a cause in that template or route.
- **Current behaviour (observed):** declares https://shop.example.com/boots/ as canonical (a hint, not a directive)
- **Expected behaviour:** only canonical, indexable URLs in the sitemap
- **Example:** https://shop.example.com/boots/trail-boot
- **Root cause (hypothesis):** Noindex or canonical rules not applied to the sitemap generator
- **Fix first:** TSA-001 Many different pages share one canonical

**Implementation guidance.** See `references/technical-crawling.md` in the skill. Choose the example that matches the stack in use.

**Acceptance criteria.**

- The example URL shows the expected behaviour: only canonical, indexable URLs in the sitemap.
- URLs outside the affected group behave as before.
- The change is recorded with date, author and reason.

**Test procedure.** Run compare_sitemap_crawl.py.

**Rollback.** Restore the previous version of the changed file or setting, clear caches, and repeat the test procedure.

## TSA-004 Indexable pages share the same title

**Requirement.** First check whether the pages themselves are duplicates. Then add what makes each page different.

- **Priority:** Medium. **Effort:** medium. **Risk:** low.
- **Component:** Template or CMS fields
- **Affected:** 11 of 16 checked URLs. 9 of 11 affected URLs match /boots/: look for a cause in that section.
- **Current behaviour (observed):** 'Boots | Shop' on 9 pages, for example https://shop.example.com/boots/?color=red
- **Expected behaviour:** a distinct title per page
- **Example:** https://shop.example.com/boots/
- **Root cause (hypothesis):** Missing variable in the template; Several URLs for one page; Paginated series
- **Fix first:** TSA-002 Several indexable URLs have identical content; TSA-011 Parameter URLs are indexable

**Implementation guidance.** See `references/search-engine-fundamentals.md` in the skill. Choose the example that matches the stack in use.

**Acceptance criteria.**

- The example URL shows the expected behaviour: a distinct title per page.
- URLs outside the affected group behave as before.
- The change is recorded with date, author and reason.

**Test procedure.** Run find_duplicates.py and confirm that the groups are gone.

**Rollback.** Restore the previous version of the changed file or setting, clear caches, and repeat the test procedure.

## TSA-005 Sitemap lists URLs that do not return 200

**Requirement.** Remove these URLs from the sitemap source, and redirect them where the page moved.

- **Priority:** Medium. **Effort:** low. **Risk:** low.
- **Component:** Sitemap generator
- **Affected:** 2 of 16 checked URLs. The affected URLs share no pattern: check them individually.
- **Current behaviour (observed):** HTTP 301 to https://shop.example.com/boots/
- **Expected behaviour:** HTTP 200
- **Example:** https://shop.example.com/boots/old-boot
- **Root cause (hypothesis):** File not regenerated after URLs changed; Deleted pages still exported

**Implementation guidance.** See `references/technical-crawling.md` in the skill. Choose the example that matches the stack in use.

**Acceptance criteria.**

- The example URL shows the expected behaviour: HTTP 200.
- URLs outside the affected group behave as before.
- The change is recorded with date, author and reason.

**Test procedure.** Run compare_sitemap_crawl.py.

**Rollback.** Restore the previous version of the changed file or setting, clear caches, and repeat the test procedure.

## TSA-006 Structured data values have the wrong format

**Requirement.** Print ISO 8601 dates, plain decimal prices and absolute URLs.

- **Priority:** Medium. **Effort:** low. **Risk:** low.
- **Component:** templates/product.php
- **Affected:** 6 of 22 checked URLs. 6 of 6 affected URLs match /boots/{slug}: look for a cause in that template or route.
- **Current behaviour (observed):** Offer: price must be a plain number with a dot as decimal separator: '129,00'
- **Expected behaviour:** values in the documented format
- **Example:** https://shop.example.com/boots/trail-boot
- **Root cause (confirmed):** The template formats the price for readers (129,00) and prints the same text in the structured data.

**Implementation guidance.** See `references/structured-data.md` in the skill. Choose the example that matches the stack in use.

**Acceptance criteria.**

- The example URL shows the expected behaviour: values in the documented format.
- URLs outside the affected group behave as before.
- The change is recorded with date, author and reason.

**Test procedure.** Run validate_structured_data.py and the Rich Results Test.

**Rollback.** Restore the previous version of the changed file or setting, clear caches, and repeat the test procedure.

## TSA-008 Internal links point to error pages

**Requirement.** Publish the size guide again under the same address, because visitors look for it on every product page.

- **Priority:** Medium. **Effort:** low. **Risk:** low.
- **Component:** templates/footer.php and content
- **Affected:** 1 of 27 checked URLs.
- **Current behaviour (observed):** 404, linked from https://shop.example.com/ and 23 more
- **Expected behaviour:** a link to a URL that returns 200
- **Example:** https://shop.example.com/size-guide
- **Root cause (confirmed):** The footer links to the size guide, which was deleted together with the old help pages.

**Implementation guidance.** See `references/http-status-redirects.md` in the skill. Choose the example that matches the stack in use.

**Acceptance criteria.**

- The example URL shows the expected behaviour: a link to a URL that returns 200.
- URLs outside the affected group behave as before.
- The change is recorded with date, author and reason.

**Test procedure.** Re-crawl and confirm that no internal link returns 4xx or 5xx.

**Rollback.** Restore the previous version of the changed file or setting, clear caches, and repeat the test procedure.

## TSA-010 Pages without an internal link

**Requirement.** Link valuable pages from a relevant hub or category. Remove or redirect the rest.

- **Priority:** Medium. **Effort:** medium. **Risk:** low.
- **Component:** Navigation and templates
- **Affected:** 1 of 16 checked URLs.
- **Current behaviour (observed):** in the sitemap, no internal link found
- **Expected behaviour:** at least one crawlable internal link
- **Example:** https://shop.example.com/guides/leather-types
- **Root cause (hypothesis):** Page left out of menus and listings; Links added only by JavaScript; Crawl stopped early

**Implementation guidance.** See `references/technical-crawling.md` in the skill. Choose the example that matches the stack in use.

**Acceptance criteria.**

- The example URL shows the expected behaviour: at least one crawlable internal link.
- URLs outside the affected group behave as before.
- The change is recorded with date, author and reason.

**Test procedure.** Re-crawl completely and confirm at least one internal link.

**Rollback.** Restore the previous version of the changed file or setting, clear caches, and repeat the test procedure.

## TSA-011 Parameter URLs are indexable

**Requirement.** Decide per parameter: canonicalize, stop linking, or block crawling. detect_parameters.py lists each one.

- **Priority:** Medium. **Effort:** medium. **Risk:** medium.
- **Component:** Router, server rules and templates
- **Affected:** 4 of 16 checked URLs. The affected URLs share no pattern: check them individually.
- **Current behaviour (observed):** sort (sort) on an indexable page
- **Expected behaviour:** a canonical to the clean URL, or no crawlable link to it
- **Example:** https://shop.example.com/boots/?color=red&sort=price
- **Root cause (hypothesis):** No canonical to the clean URL; Filter and sort links are crawlable

**Implementation guidance.** See `references/url-architecture.md` in the skill. Choose the example that matches the stack in use.

**Acceptance criteria.**

- The example URL shows the expected behaviour: a canonical to the clean URL, or no crawlable link to it.
- URLs outside the affected group behave as before.
- The change is recorded with date, author and reason.

**Test procedure.** Re-crawl and confirm that only intended parameters are indexable.

**Rollback.** Restore the previous version of the changed file or setting, clear caches, and repeat the test procedure.

