# Duplicate, missing or rewritten titles

Issue codes: `title_duplicate`, `title_missing`, `title_multiple`, `regression_metadata`. Background: [search-engine-fundamentals.md](../search-engine-fundamentals.md).

## Contents

[Definition](#definition) · [Common symptoms](#common-symptoms) · [Potential root causes](#potential-root-causes) · [Data required](#data-required) · [Diagnostic steps](#diagnostic-steps) · [Tools](#tools) · [Evidence to collect](#evidence-to-collect) · [Confirming the root cause](#confirming-the-root-cause) · [Recommended solution](#recommended-solution) · [Developer implementation](#developer-implementation) · [Validation procedure](#validation-procedure) · [Potential risks](#potential-risks) · [Rollback procedure](#rollback-procedure) · [Prevention strategy](#prevention-strategy)

## Definition

Several indexable pages share one title, have none, or Google shows a different one. Duplicate titles are often only the visible sign of duplicate URLs. Then the URLs need the repair, not the titles.

## Common symptoms

- The same title on many URLs in the crawl.
- Search results show the site name, the H1 or anchor text instead of the title.
- Pages compete for the same search and take turns.

## Potential root causes

| Hypothesis | Typical evidence | Test that decides |
|---|---|---|
| Same page at several URLs | Content identical as well | Duplicate check by content |
| Pagination or filters | "Boots" on pages 1 to 20 | URL pattern |
| Template without variable part | "Product \| Shop" | Source, field in the CMS |
| Field empty, fallback used | Only some pages | Data record |
| Two title elements | Theme and plugin | Source |
| Title set by script | Default title in the raw HTML | `compare_rendered.py` |
| Google rewrites | Title is boilerplate, outdated or does not match the page | Compare title, H1 and result |
| Lost in a release | Earlier crawl had titles | `compare_crawls.py` |

## Data required

Crawl. For rewritten titles: a sample of real results. For importance: Performance export.

## Diagnostic steps

1. List duplicates of indexable pages.
   ```
   scripts/metadata/find_duplicates.py --crawl crawl --field title
   ```
2. Do the pages with equal titles have equal content, too?
   ```
   scripts/metadata/find_duplicates.py --crawl crawl --field content
   ```
   If yes, continue with [duplicate-no-user-canonical.md](duplicate-no-user-canonical.md).
3. Group the rest by template. One pattern usually explains most.
4. List missing titles.
   ```
   scripts/metadata/find_missing.py --crawl crawl
   ```
5. For rewritten titles, compare ten pages: title, H1, `og:title`, shown title.
6. Weight by impressions. Titles of pages nobody searches for can wait.

## Tools

- `find_duplicates.py`: groups of equal titles, and whether the content is equal as well.
- `find_missing.py`: pages without a title.
- `extract_metadata.py`: complete export, also as a backup before changes.
- `compare_crawls.py`: titles that a release changed.
- Performance report: impressions and click rate of the affected pages.

## Evidence to collect

Groups with number of URLs and template, share with equal content, source of the title (field, template, script), impressions of the groups.

## Confirming the root cause

The template line or empty field is found, and a filled field changes the output on staging. For Google's rewriting, state the likely reason as a hypothesis: Google does not give one per page.

## Recommended solution

| Cause | Solution |
|---|---|
| Duplicate URLs | Redirect or canonical |
| Pagination | "Hiking boots, page 2". Low priority |
| Template | Pattern with distinguishing data: name, type, place, brand |
| Empty field | Sensible fallback from H1 and category |
| Two elements | Remove one source |
| Rewriting | Specific title that matches the H1, important words first, brand once at the end |

Pattern for products: `{name} {main attribute} | {brand of the shop}`. For services: `{service} in {place}: {concrete benefit or fact} | {company}`. Only facts that are on the page.

## Developer implementation

[html-head.md](../implementation/html-head.md) (template with fallback), [php-wordpress.md](../implementation/php-wordpress.md), [javascript-frameworks.md](../implementation/javascript-frameworks.md) (`generateMetadata`, `useSeoMeta`, `Title` service).

## Validation procedure

1. New crawl: one title per page, no duplicates among indexable pages of the template.
2. Random check of 20 titles by a person: understandable, correct, not cut in the middle of the statement.
3. Compare clicks and click rate per page four weeks before and after, at similar positions.

## Potential risks

Changing well-performing titles can cost clicks. Leave pages with good click rates alone, change in groups.

## Rollback procedure

Export old titles before the change (`extract_metadata.py --out titles-before.csv`). Reimport the group that got worse.

## Prevention strategy

Required field with preview in the CMS, uniqueness check when saving, title check in the release test.
