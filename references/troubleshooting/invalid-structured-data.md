# Invalid structured data

Issue codes: `schema_invalid_json`, `schema_missing_required`, `schema_invalid_value`, `schema_missing_recommended`, `schema_unknown_term`, `schema_conflict`, `schema_policy_risk`, `schema_expired_job`, `regression_schema`. Background: [structured-data.md](../structured-data.md).

## Contents

[Definition](#definition) · [Common symptoms](#common-symptoms) · [Potential root causes](#potential-root-causes) · [Data required](#data-required) · [Diagnostic steps](#diagnostic-steps) · [Tools](#tools) · [Evidence to collect](#evidence-to-collect) · [Confirming the root cause](#confirming-the-root-cause) · [Recommended solution](#recommended-solution) · [Developer implementation](#developer-implementation) · [Validation procedure](#validation-procedure) · [Potential risks](#potential-risks) · [Rollback procedure](#rollback-procedure) · [Prevention strategy](#prevention-strategy)

## Definition

Markup cannot be read, lacks what a feature requires, contradicts the page or breaks Google's guidelines. The page can still rank normally. What is lost is eligibility for rich results, and in the case of deception a manual action may follow.

## Common symptoms

- "Invalid items" in the rich result reports, "Unparsable structured data".
- Stars, price or breadcrumb disappear from results.
- The Rich Results Test finds nothing although markup is in the source.

## Potential root causes

| Hypothesis | Typical evidence | Test that decides |
|---|---|---|
| JSON is broken | Quotes in descriptions, line breaks, trailing comma | Position in the error message |
| Editor or optimiser changed the script | `&quot;`, `<br>` in the JSON | Source against the template |
| Required field is empty | No price when sold out | Data record of the page |
| Format wrong | `1.299,00 €`, date without zone | Value check |
| Name does not exist | `aggregaterating`, `Localbusiness`, `price` on `Product` | The message names the right spelling |
| Several generators | Theme, plugin, tag manager | Number of blocks per type |
| Markup does not match the page | Price or rating differs | Compare by eye |
| Added by JavaScript | Missing in the raw HTML | `compare_rendered.py` |
| Feature no longer exists | FAQ, How-to | [structured-data.md](../structured-data.md) |

## Data required

One URL per template and special case, rich result reports, information about plugins and tag manager.

## Diagnostic steps

1. Validate all templates.
   ```
   scripts/structured-data/validate_structured_data.py --crawl crawl
   ```
2. For an error, look at the block itself.
   ```
   scripts/structured-data/extract_jsonld.py --url https://example.com/products/trail-boot-x2
   ```
3. Confirm with the Rich Results Test. It shows Microdata as well.
4. Compare five values with the visible page.
5. Identify the generator: text around the block, class names, plugin list, tag manager preview.
6. Check special cases: sold out, several variants, no ratings, quotes in the title.

## Tools

`validate_structured_data.py`, `extract_jsonld.py`, Rich Results Test, Schema Markup Validator, rich result reports, Manual actions report.

## Evidence to collect

Error message with position, faulty block, template and number of pages, generator, visible value against marked-up value.

## Confirming the root cause

The fault can be reproduced with a certain data record (a title with quotes, a product without price) and disappears when the generator handles that case.

## Recommended solution

| Cause | Solution |
|---|---|
| Broken JSON | Use an encoder instead of assembling text |
| Changed script | Exclude `application/ld+json` from optimisation and editor filters |
| Required field empty | Supply the value, or leave out the whole entity |
| Format | Numbers with a dot, ISO 8601, full URLs |
| Several generators | Keep one per entity |
| Mismatch with the page | Same data source for page and markup |
| Policy breach | Remove the markup. After a manual action, submit a reconsideration request |

## Developer implementation

A corrected block as specification. The generator reads the faulty markup and the page, and names what is missing:

```
scripts/structured-data/generate_jsonld.py --type Product --url https://example.com/products/trail-boot-x2
```

The template then has to print the same from its data. Workflow: [schema-generation.md](../../workflows/schema-generation.md).

```php
$data = array(
    '@context' => 'https://schema.org',
    '@type'    => 'Product',
    'name'     => $product['name'],
);
if ( null !== $product['price'] ) {
    $data['offers'] = array(
        '@type'         => 'Offer',
        'price'         => number_format( $product['price'], 2, '.', '' ),
        'priceCurrency' => $product['currency'],
        'availability'  => 'https://schema.org/' . ( $product['stock'] > 0 ? 'InStock' : 'OutOfStock' ),
        'url'           => $product['url'],
    );
}
echo '<script type="application/ld+json">'
    . json_encode( $data, JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE | JSON_HEX_TAG )
    . '</script>';
```

Google's product snippet needs offers, a review or a rating. If all three are missing, print no `Product`. All types: [structured-data-examples.md](../implementation/structured-data-examples.md).

## Validation procedure

1. `validate_structured_data.py` without errors for normal and special cases.
2. Rich Results Test: eligible for the live URL.
3. Values equal the visible page.
4. Report in Search Console: start validation, valid items rise.

## Potential risks

Removing a generator can delete markup that worked (breadcrumb, organisation). Compare the list of types before and after.

## Rollback procedure

Reactivate the previous generator, purge caches, validate again. Never let both run in parallel.

## Prevention strategy

Validation in the build with difficult test data: quotes, umlauts, empty fields, zero prices. Check after each plugin or theme update.
