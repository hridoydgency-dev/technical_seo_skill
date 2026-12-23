# Duplicate without user-selected canonical

Issue codes: `canonical_missing`, `canonical_invalid`, `canonical_outside_head`, `canonical_head_risk`, `content_duplicate`, `content_near_duplicate`, `url_variants`. Background: [canonicalization.md](../canonicalization.md).

## Contents

[Definition](#definition) · [Common symptoms](#common-symptoms) · [Potential root causes](#potential-root-causes) · [Data required](#data-required) · [Diagnostic steps](#diagnostic-steps) · [Tools](#tools) · [Evidence to collect](#evidence-to-collect) · [Confirming the root cause](#confirming-the-root-cause) · [Recommended solution](#recommended-solution) · [Developer implementation](#developer-implementation) · [Validation procedure](#validation-procedure) · [Potential risks](#potential-risks) · [Rollback procedure](#rollback-procedure) · [Prevention strategy](#prevention-strategy)

## Definition

Google found that the page duplicates another one, found no valid canonical on it, and chose the other page itself. Google calls this correct handling, not an error. It becomes a problem when the unselected page is the one that should appear.

## Common symptoms

- Parameters, print versions, PDF copies or http and www variants in the report.
- Clicks are recorded for an unexpected URL.
- The number grows with campaigns or filters.

## Potential root causes

| Hypothesis | Typical evidence | Test that decides |
|---|---|---|
| One page at several addresses | Same content with another slash, case, host or parameter | `find_duplicates.py`, host variant check |
| Template prints no canonical | Archives, landing pages, custom templates | Source of one URL per template |
| Canonical is there but unusable | In the body, invalid URL, broken head | `extract_canonicals.py` on the raw HTML |
| Canonical only after JavaScript | Missing in the raw HTML | `compare_rendered.py` |
| Files without HTML | PDF next to an HTML page | Content type |
| Different pages with the same text | Copied descriptions, location pages | Near-duplicate check |

## Data required

Export of this reason, crawl, the Google-selected canonical for a sample (URL Inspection).

## Diagnostic steps

1. Group the export by pattern: parameters, hosts, file types, templates.
2. For five examples per group, note the Google-selected canonical. Is it the page you want?
   ```
   scripts/gsc/inspect_urls.py --site sc-domain:example.com --url-file samples.txt
   ```
   If yes everywhere, the priority is low.
3. Check what the pages declare.
   ```
   scripts/canonical/extract_canonicals.py --url-file samples.txt
   ```
4. Check host and address variants.
   ```
   scripts/redirects/check_host_variants.py --site https://example.com
   scripts/urls/normalize_urls.py --file duplicates.csv --variants
   ```
5. For different pages with equal text, measure the similarity.
   ```
   scripts/metadata/find_duplicates.py --crawl crawl --field content
   ```
6. Find out where the duplicate addresses come from: internal links, sitemap, campaigns, other sites.

## Tools

- `extract_canonicals.py`: what each page declares, in the raw HTML and in the header.
- `find_duplicates.py --field content`: which pages really have the same text.
- `check_host_variants.py`: whether protocol, host and slash variants end at one address.
- URL Inspection: the canonical that Google selected.

## Evidence to collect

Pairs of duplicate and Google-selected URL, status and canonical of both, source of the duplicate address, number per pattern.

## Confirming the root cause

Request the same page with and without the variant and compare the responses. For a missing canonical, show the template that prints none. For a broken head, show the element after which the parser ends the head.

## Recommended solution

| Case | Solution |
|---|---|
| Nobody needs the variant (host, slash, case) | 301 to the preferred URL |
| The variant is needed (tracking, sorting) | Canonical to the clean URL |
| Template without canonical | Self-referencing canonical |
| Canonical in the body or broken head | Repair the head, print the tag on the server |
| PDF copy | `Link` header with canonical, or noindex |
| Different pages, same text | Merge, or write content of its own |

Also correct internal links, or the duplicates keep being found.

## Developer implementation

Canonical in templates: [html-head.md](../implementation/html-head.md). Host and slash rules, `Link` header for files: [server-config.md](../implementation/server-config.md). WordPress archives: [php-wordpress.md](../implementation/php-wordpress.md).

## Validation procedure

1. `check_canonicals.py` reports exactly one valid canonical per page for the template.
2. `?utm_source=test` does not change the canonical.
3. After recrawling, URLs move to "Alternate page with proper canonical tag" or "Page with redirect". Both are the intended final state.

## Potential risks

A canonical that is the same on all pages merges the whole template. A redirect rule for parameters can break filters, logins and payment returns.

## Rollback procedure

Restore the template or rule from version control, purge caches, check five URLs. Google keeps the old grouping for up to two weeks.

## Prevention strategy

One function for the preferred URL. A build test per template: one canonical, absolute, https. No tracking parameters on internal links.
