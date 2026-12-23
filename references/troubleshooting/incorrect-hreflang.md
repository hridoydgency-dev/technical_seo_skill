# Incorrect hreflang

Issue codes: `hreflang_no_return`, `hreflang_no_self`, `hreflang_bad_target`, `hreflang_canonical_conflict`, `hreflang_invalid_code`, `hreflang_invalid_url`, `hreflang_conflict`, `hreflang_outside_head`, `regression_hreflang`. Background: [international-seo.md](../international-seo.md).

## Contents

[Definition](#definition) · [Common symptoms](#common-symptoms) · [Potential root causes](#potential-root-causes) · [Data required](#data-required) · [Diagnostic steps](#diagnostic-steps) · [Tools](#tools) · [Evidence to collect](#evidence-to-collect) · [Confirming the root cause](#confirming-the-root-cause) · [Recommended solution](#recommended-solution) · [Developer implementation](#developer-implementation) · [Validation procedure](#validation-procedure) · [Potential risks](#potential-risks) · [Rollback procedure](#rollback-procedure) · [Prevention strategy](#prevention-strategy)

## Definition

The annotations that connect language and country versions are missing, contradictory or point to unsuitable pages. Google ignores the affected pairs and chooses the version itself.

## Common symptoms

- Visitors from one country land on the version for another.
- Regional pages are reported as duplicates.
- Impressions of a country fall on the wrong directory.

## Potential root causes

| Hypothesis | Typical evidence | Test that decides |
|---|---|---|
| Return links missing | Newer language knows the older one, not the reverse | Check both pages |
| Targets redirect or fail | Slash, http, renamed pages | Fetch the targets |
| Canonical to another language | Translation copied SEO fields | Canonicals of the cluster |
| Codes wrong | `en-UK`, `jp`, `se` | Code check |
| Two sources disagree | HTML and sitemap, plugin and theme | Compare both |
| Tags outside the head | Broken head | Raw HTML |
| Systems do not know each other | Separate shops per country | Architecture |
| Annotations are right, pages too similar | Google-selected canonical is another region | URL Inspection |

## Data required

Crawl of all versions (or sitemap with annotations), list of languages and countries with their purpose, Performance data by country.

## Diagnostic steps

1. Check clusters and targets.
   ```
   scripts/hreflang/check_hreflang.py --crawl crawl --fetch-targets 200
   ```
2. Sort by fault type. Correct in this order: position in the head, valid URLs, target status and canonical, codes, return links.
3. Compare the sources if both HTML and sitemap contain annotations.
   ```
   scripts/hreflang/check_hreflang.py --sitemap https://example.com/sitemap.xml --fetch-targets 100
   ```
4. Take one cluster and compare the complete sets of all its pages side by side.
5. Check the effect: Performance report by country and page. Which share of clicks lands on the wrong version?
6. If annotations are right: compare text and Google-selected canonicals of the regional pages.

## Tools

`check_hreflang.py`, `check_canonicals.py`, Performance report by country, URL Inspection.

## Evidence to collect

One complete cluster as a table (page × target), fault types with counts, share of clicks on the wrong version, generator of the annotations.

## Confirming the root cause

The fault follows from the generator: for example, only published translations of the same system are listed, or the slash differs from the canonical. A corrected cluster on staging passes the check.

## Recommended solution

| Cause | Solution |
|---|---|
| Return links | Generate the same set for all pages of the cluster |
| Targets | Insert the final canonical URL |
| Canonical conflict | Self-referencing canonical per version |
| Codes | ISO 639-1 language, optional ISO 3166-1 region |
| Two sources | Keep one |
| Separate systems | Shared table with IDs, output through a sitemap |
| Pages too similar | Real differences, or one page per language without regions |

## Developer implementation

Sitemap variant with complete sets: [robots-and-sitemaps.md](../implementation/robots-and-sitemaps.md). HTML in templates and Next.js: [html-head.md](../implementation/html-head.md), [javascript-frameworks.md](../implementation/javascript-frameworks.md).

## Validation procedure

1. `check_hreflang.py` without findings for the changed templates.
2. Every page of a sample cluster delivers the identical set.
3. After weeks: share of clicks on the right version per country rises. Both sides of a pair must be recrawled first.

## Potential risks

A faulty generator affects every page. Removing annotations during a repair separates clusters for weeks: replace, do not delete.

## Rollback procedure

Restore the previous template or sitemap file. Google needs a new crawl to return to the old state.

## Prevention strategy

Check after each release and each new language. An unpublished version leaves all clusters automatically.
