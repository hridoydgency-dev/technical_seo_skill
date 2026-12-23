# Workflow: ecommerce audit

Read this for online shops, including WooCommerce, Shopify, Magento and custom systems. It adds shop topics to the [full audit](full-audit.md). Background: [ecommerce-seo.md](../references/ecommerce-seo.md).

## Checklist

```
- [ ] 1 Assortment: products, variants, categories, brands, filters in numbers
- [ ] 2 Crawl with limits per parameter pattern
- [ ] 3 Filters, sorting, pagination: crawlable, indexable, intended?
- [ ] 4 Variants: URL, canonical, markup
- [ ] 5 Sold-out and removed products
- [ ] 6 Categories: links, text, products in the raw HTML
- [ ] 7 Product markup against the page and the Merchant Center feed
- [ ] 8 Indexed pages against real products
- [ ] 9 Speed of category, product, cart
- [ ] 10 Findings per template with revenue as importance
```

## Steps

1. **Assortment.** Ask for or count: active products, variants, categories, brands, filter options. Without these numbers nobody can say whether 40,000 indexed URLs are many.

2. **Crawl.** Parameter patterns are limited automatically.

   ```
   scripts/run_audit.py --url https://shop.example.com --out-dir audit --audit-type ecommerce --max-pages 500 --max-per-pattern 30 --important revenue-pages.csv
   scripts/urls/detect_parameters.py --crawl audit
   ```

3. **Filters.** Decide for each filter: landing page (demand and enough products), usable but not indexable, or not crawlable. Decision table in [ecommerce-seo.md](../references/ecommerce-seo.md). Pages with several filters, sorting and view options almost never belong in search.

4. **Lists.** Look at page 2 of a category: own URL, self-referencing canonical, product links in the raw HTML?

   ```
   scripts/rendering/compare_rendered.py --url "https://shop.example.com/collections/boots?page=2"
   scripts/canonical/extract_canonicals.py --url "https://shop.example.com/collections/boots?page=2"
   ```

5. **Products.** Take four special cases: normal, with variants, sold out, removed. Check status, canonical, text, links to alternatives.

   ```
   scripts/redirects/check_status.py --url-file product-cases.txt
   scripts/structured-data/validate_structured_data.py --url-file product-cases.txt
   ```

   Compare price, currency and availability of the markup with the page, and with the feed if available.

6. **Duplicates.** Supplier texts, several category paths, variants.

   ```
   scripts/metadata/find_duplicates.py --crawl audit --field content
   ```

7. **Search Console.** Indexed pages and clicks per template.

   ```
   scripts/gsc/compare_crawl_gsc.py --crawl audit --indexed indexed.csv --performance pages.csv --by directory
   ```

   Look also at "Product snippets" and "Merchant listings", and at Merchant Center for disapproved items.

8. **Speed.** Category, product, cart on mobile.

   ```
   scripts/performance/psi_report.py --url-file shop-templates.txt --out psi.json
   ```

## Platform notes

| Platform | Look at |
|---|---|
| Shopify | `/collections/x/products/y` links, tag pages, app scripts, theme `robots.txt.liquid`, limits for redirects |
| WooCommerce | `?orderby`, `?add-to-cart`, attribute archives, layered navigation, caching of cart pages ([wordpress-seo.md](../references/wordpress-seo.md)) |
| Magento, Shopware | Layered navigation, indexed session or store parameters, category path in product URLs |
| Headless | Status codes for removed products, product data in the raw HTML ([javascript-audit.md](javascript-audit.md)) |

## Pitfalls

- Do not set noindex on sold-out products that come back.
- Do not canonicalize page 2 to page 1.
- Do not redirect removed products to the home page.
- Do not mark up ratings that visitors cannot see.
- Do not recommend filter pages for every combination with search volume. Each one needs products, text and links.

## Answer

Report per template (category, product, filter, list) with share of revenue or clicks. Separate what is lost today from possible growth. Name every number that is an estimate.
