# Soft 404

Issue codes: `soft_404`, `missing_page_not_404`. Background: [http-status-redirects.md](../http-status-redirects.md).

## Contents

[Definition](#definition) · [Common symptoms](#common-symptoms) · [Potential root causes](#potential-root-causes) · [Data required](#data-required) · [Diagnostic steps](#diagnostic-steps) · [Tools](#tools) · [Evidence to collect](#evidence-to-collect) · [Confirming the root cause](#confirming-the-root-cause) · [Recommended solution](#recommended-solution) · [Developer implementation](#developer-implementation) · [Validation procedure](#validation-procedure) · [Potential risks](#potential-risks) · [Rollback procedure](#rollback-procedure) · [Prevention strategy](#prevention-strategy)

## Definition

The server answers with 200, but the page tells visitors that nothing is there, or is almost empty. Google treats it like a missing page and does not index it. The reverse case also exists: a real page that Google mistakes for an error.

## Common symptoms

- "Soft 404" in the page indexing report.
- `/any-nonsense` returns 200 with the home page or a "not found" text.
- Empty categories, expired offers and search results without hits are affected.

## Potential root causes

| Hypothesis | Typical evidence | Test that decides |
|---|---|---|
| Error template with status 200 | Unknown address answers 200 | Request an invented URL |
| Single-page app without server routes | Every path returns the same shell | Compare two invented paths |
| Empty listing | "0 products" | Page content, stock |
| Expired or sold-out item with little text | "No longer available" | Content |
| Redirect of many old URLs to the home page | Redirect map | Trace the old URLs |
| Good page, but empty when rendered | Script or API failed | Rendered HTML in URL Inspection |
| Message in a normal page misleads | "Not available" for a variant, comment form "not found" | Text at the top of the page |

## Data required

Export of this reason, crawl, one invented URL per URL pattern.

## Diagnostic steps

1. Test how the site answers unknown addresses.
   ```
   scripts/redirects/check_host_variants.py --site https://example.com
   scripts/redirects/check_status.py --url https://example.com/products/does-not-exist-4711
   ```
2. Group the affected URLs by template.
3. Open examples as a visitor. Is there content of value?
4. If yes, look at what Google rendered: screenshot and HTML of the live test.
   ```
   scripts/rendering/compare_rendered.py --url https://example.com/products/trail-boot-x2
   ```
5. If no: is the page gone for good, empty for a while, or was it never real?

## Tools

- `check_status.py` and `check_host_variants.py`: status of invented and real URLs.
- `compare_rendered.py`: whether content arrives only through scripts.
- URL Inspection live test: screenshot and HTML as Google sees them.

## Evidence to collect

Status and visible text of examples, status of the invented URL per pattern, Google's screenshot, number per template.

## Confirming the root cause

The invented URL returns 200: confirmed for the error handling. For a good page: the rendered HTML lacks the main content, and the failing request is named.

## Recommended solution

| Case | Solution |
|---|---|
| Page does not exist | 404 or 410 with a helpful error page |
| Content has moved | 301 to the equivalent |
| Empty for a while | noindex or alternatives on the page, keep 200 |
| Empty filter combination | 404, no links to it |
| Sold out, returns | Full product information, notification, alternatives |
| Good page misread | Deliver content in the HTML, reword the misleading message |

## Developer implementation

PHP, before any output:

```php
if ( ! $product ) {
    http_response_code( 404 );
    require __DIR__ . '/templates/404.php';
    exit;
}
```

Frameworks ([javascript-frameworks.md](../implementation/javascript-frameworks.md)): Next.js `notFound()` before streaming starts, Nuxt `throw createError({ status: 404 })`, Angular a route with `status: 404`. A single-page app without a server needs real 404 rules at the host.

## Validation procedure

1. Invented URLs return 404 in every pattern: products, categories, articles, languages.
2. Existing pages still return 200.
3. After recrawling, the URLs move to "Not found (404)" or are indexed.

## Potential risks

A strict 404 rule can hit valid routes, for example when the database is briefly unavailable. That case must answer 503, not 404.

## Rollback procedure

Restore the previous error handling. Check status of ten valid URLs and three invented ones afterwards.

## Prevention strategy

Automatic test after each release: one valid and one invented URL per route. Separate "does not exist" (404) from "cannot be loaded" (503) in the code.
