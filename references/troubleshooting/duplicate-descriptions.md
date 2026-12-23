# Duplicate or missing meta descriptions

Issue codes: `description_duplicate`, `description_missing`. Background: [search-engine-fundamentals.md](../search-engine-fundamentals.md).

## Contents

[Definition](#definition) · [Common symptoms](#common-symptoms) · [Potential root causes](#potential-root-causes) · [Data required](#data-required) · [Diagnostic steps](#diagnostic-steps) · [Tools](#tools) · [Evidence to collect](#evidence-to-collect) · [Confirming the root cause](#confirming-the-root-cause) · [Recommended solution](#recommended-solution) · [Developer implementation](#developer-implementation) · [Validation procedure](#validation-procedure) · [Potential risks](#potential-risks) · [Rollback procedure](#rollback-procedure) · [Prevention strategy](#prevention-strategy)

## Definition

Several indexable pages carry the same meta description, or none. Descriptions are no ranking factor. Google often builds the snippet from the page text anyway. This is therefore a low priority unless important pages lose clicks through poor snippets.

## Common symptoms

- Long lists of "missing descriptions" in tool exports.
- Snippets show menu items, cookie notices or dates.
- The same sentence appears under many results of the site.

## Potential root causes

| Hypothesis | Typical evidence | Test that decides |
|---|---|---|
| Same page at several URLs | Content identical | Duplicate check by content |
| Global default text | The same sentence everywhere | SEO plugin setting, template |
| Field empty | No tag | Data record |
| Automatic excerpt | First words of the page, often navigation | Source |
| Set by script | Missing in the raw HTML | `compare_rendered.py` |

## Data required

Crawl, Performance export with impressions, positions and click rate.

## Diagnostic steps

1. List groups and missing descriptions.
   ```
   scripts/metadata/find_duplicates.py --crawl crawl --field description
   scripts/metadata/find_missing.py --crawl crawl
   ```
2. If the content is identical as well, repair the URLs first: [duplicate-no-user-canonical.md](duplicate-no-user-canonical.md).
3. Select what matters: home page, categories, services, pages with many impressions and a click rate below that of pages at a similar position.
4. Look at the real snippets for the main queries of these pages. If Google already shows a good passage, there is nothing to do.
5. Identify the generator of the default text.

## Tools

- `find_duplicates.py` and `find_missing.py`: groups and gaps.
- `extract_metadata.py`: export as a backup before changes.
- Performance report: pages with many impressions and a weak click rate.

## Evidence to collect

Number per template, impressions of the affected pages, two or three real snippets with query and date.

## Confirming the root cause

Setting or template with the default text found. A filled field replaces it in the output.

## Recommended solution

| Page | Solution |
|---|---|
| Important pages | Written by hand: content, benefit, next step, in one or two sentences |
| Many similar pages | Generated from real data: name, price range, availability, place |
| Unimportant pages | No description. A missing one is better than the same everywhere |
| Global default | Remove it |

## Developer implementation

A generated description with real values, and no output when data is missing:

```php
if ( $product['name'] && $product['price_from'] ) {
    $text = sprintf(
        '%s from %s. %s. Free returns within 30 days.',
        $product['name'],
        $product['price_from'],
        $product['in_stock'] ? 'In stock, ships today' : 'Currently out of stock'
    );
    printf( '<meta name="description" content="%s">', htmlspecialchars( $text, ENT_QUOTES, 'UTF-8' ) );
}
```

Every statement must be true for every product. Otherwise leave it out.

## Validation procedure

1. New crawl: no equal descriptions among important pages, valid characters, no empty tag.
2. After recrawling, compare click rate at similar position over at least four weeks. Snippets change with the query, so an effect may not show.

## Potential risks

Wrong statements about price or delivery mislead visitors. Generated texts can contain HTML remains or half sentences.

## Rollback procedure

Restore the exported old texts, or switch off the generator. No lasting effects.

## Prevention strategy

No global default text. Field with preview in the CMS, required only for page types that matter.
