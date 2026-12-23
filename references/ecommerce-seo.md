# Ecommerce technical SEO

Read this for shops: products, variants, categories, facets, availability, product markup and feeds, with WooCommerce and Shopify specifics.

## Contents

- [Concept](#concept)
- [How it works](#how-it-works): page types, products, variants, categories, facets, availability, feeds
- [SEO implications](#seo-implications)
- [Common problems](#common-problems)
- [Diagnostic method](#diagnostic-method)
- [Tools](#tools)
- [Implementation](#implementation): WooCommerce, Shopify
- [Validation](#validation)
- [Troubleshooting](#troubleshooting)
- [Prevention](#prevention)

## Concept

A shop is a database that produces URLs. A catalogue of 2,000 products easily answers at 200,000 addresses. Technical work for shops therefore means three things: decide which addresses should exist for search, keep every product reachable through links, and keep price, stock and markup consistent across page, structured data and feed.

## How it works

### Page types and their job

| Page type | Searches it answers | Index? |
|---|---|---|
| Category, subcategory | "waterproof hiking boots" | Yes. Often the most valuable pages |
| Product | "Trail Boot X2 size 43" | Yes |
| Brand page | "Brand hiking boots" | Yes, with its own selection and text |
| Filter with demand | "brown leather hiking boots" | Yes, as a curated page |
| Other filters, sort orders | None | No |
| Internal search | None | No |
| Cart, checkout, account | None | No |
| Guides | "how to choose hiking boots" | Yes, linked to categories |

### Products

- **One product, one URL**, independent of the path a visitor took. `/collections/sale/products/boot` and `/products/boot` are duplicates.
- Manufacturer texts are the same in every shop. They cause no penalty, but they give Google little reason to choose this shop. Start with the products that bring revenue.
- Images as `<img>` with a real `src`. Several views, descriptive `alt` text.

### Variants

| Situation | Structure |
|---|---|
| Differences without search demand (size) | One page, no own URL, or a parameter with canonical to the product |
| Differences with demand and own images (colour) | Own URL per variant, self-canonical, connected through `ProductGroup` |
| Different products in one listing | Separate products |

If variants have URLs, the page must load with that variant selected, in the HTML, with its price and image. The URL without parameter is the canonical in the first case.

### Categories and pagination

- Every product must be reachable through crawlable links. Paginated lists with links do that, "load more" alone does not.
- Depth: with 48 products per page and links to pages 1, 2, 3 and last, product 700 is far away. Subcategories solve this better than longer pagination bars.
- A category without products: 404 if it is gone for good, noindex while it is empty for a season.
- Text helps when it helps customers choose. 600 words below the products for search engines help nobody.

### Facets

See [url-architecture.md](url-architecture.md) for the mechanics. For shops: collect filter combinations from search data and internal search, build landing pages for those with demand, block the rest.

### Availability

| State | Page | Markup | Feed |
|---|---|---|---|
| Temporarily out of stock | 200, date or notification, alternatives | `OutOfStock` or `BackOrder` | `out_of_stock` or `backorder` |
| Preorder | 200 with date | `PreOrder` | `preorder` |
| Seasonal | 200 all year, keeps its links | `OutOfStock` | Pause it |
| Discontinued, direct successor | 301 to the successor | | Remove |
| Discontinued, similar products | 200 while visitors come, with alternatives, else 404 or 410 | `Discontinued` | Remove |
| Discontinued, no interest | 404 or 410, remove links | | Remove |

Do not redirect discontinued products to the home page. Google may treat that as a soft 404, and visitors are lost.

### Feeds and Merchant Center

Google compares feed, page and markup. Differences in price or availability lead to disapproved products. The usual cause is a cache: the feed updates hourly, the page cache daily. Markup must be in the HTML response, not added by a script.

## SEO implications

- Facets are the most frequent reason for crawl waste and index bloat on shops.
- A category that lists products only through JavaScript passes no links to them.
- Product rich results depend on correct markup *and* on Google's choice. Announce eligibility, not stars.
- Deleting products with many inbound links without a redirect loses their value. Check links before you delete.

## Common problems

| Problem | Signal | Root causes to test |
|---|---|---|
| Thousands of filter URLs crawled or indexed | `url_parameters_indexable`, `log_crawl_waste` | Filter links as `<a href>`, no rule in robots.txt |
| Same product at several URLs | `content_duplicate` | Category path in the product URL, tracking parameters |
| Products without internal links | `orphan_candidate` | Not assigned to a category, sold-out products removed from lists |
| Empty categories | `soft_404`, `content_thin` | Automatic categories |
| Markup without price | `schema_missing_required` | Sold out, variable product, price on request |
| Two Product entities | `schema_conflict` | Shop system plus SEO or review plugin |
| Product pages only after JavaScript | `content_requires_js` | Headless shop without server rendering |
| Sudden 404 on many products | `regression_missing` | Import deleted and recreated products with new URLs |

## Diagnostic method

1. **Count the addresses per type:** catalogue, sitemap, crawl, indexed, Googlebot requests. The type with the largest gap comes first.
   ```
   scripts/indexability/classify_indexability.py --crawl crawl --by-directory
   scripts/urls/detect_parameters.py --crawl crawl
   ```
2. **Follow one product** from the home page to the product using links only, with JavaScript disabled.
3. **Test the special cases:** variable product, sold out, on sale, no reviews, empty category, last page of a list, page beyond the last.
4. **Compare values** of one product in page, markup and feed, at the same minute.
   ```
   scripts/structured-data/validate_structured_data.py --url https://example.com/products/trail-boot-x2
   ```
5. **Read the logs by pattern.** What share of Googlebot's requests goes to filters and sort orders?
   ```
   scripts/logs/analyze_logs.py access.log --site https://example.com --view kinds
   ```
6. **Ask for the business view:** which categories earn the margin? Priority follows that, not the number of URLs.

## Tools

Toolkit scripts as above. Merchant Center diagnostics for feed differences. Search Console reports "Merchant listings" and "Product snippets". Screaming Frog custom extraction for prices, if a licence exists.

## Implementation

### WooCommerce

- **Permalinks:** default bases are `product` and `product-category`. Product permalinks that contain the category create several addresses when a product is in several categories. Changing them later requires your own redirects.
- **Filters:** layered navigation prints links such as `?filter_color=brown&min_price=50&orderby=price`. Block `filter_`, `min_price`, `max_price`, `orderby` and `rating_filter`, after checking that none of them carries traffic. For `add-to-cart=`, WooCommerce adds rules to the virtual robots.txt itself. A real file in the web root does not have them.
- **Attribute archives:** switch them on only for attributes that deserve landing pages.
- **Markup:** WooCommerce prints `Product` itself. If an SEO plugin does as well, disable one of them:

```php
// Functions of a small site plugin. Test on staging first.
// Removes WooCommerce's own Product markup, because the SEO plugin prints it.
add_filter( 'woocommerce_structured_data_product', '__return_empty_array' );
```

- **Order and account pages** come with noindex through most SEO plugins. Verify the output.
- More: [wordpress-seo.md](wordpress-seo.md), [implementation/php-wordpress.md](implementation/php-wordpress.md).

### Shopify

- **Product URLs:** the `within` filter in the theme creates `/collections/sale/products/boot`. Remove it from the product card, so that links go straight to `/products/boot`:

```liquid
<a href="{{ product.url }}">{{ product.title }}</a>
```

- **robots.txt:** the default already blocks cart, checkout, account, sorting and combined filters. Changes go into `templates/robots.txt.liquid`. Shopify calls this an unsupported customization, so keep the default groups and only add rules.
- **Tags as filters:** a tag page such as `/collections/boots/brown` is a separate URL. Check its title, canonical and robots output, then decide per tag.
- **Redirects** work only when the old URL returns 404. A page that still exists is not redirected.
- **Hiding a page:** metafield `seo.hidden` with value 1 removes it from search and sitemap.
- **Fixed parts:** the folders `/products/`, `/collections/`, `/pages/` and `/blogs/` cannot be removed. Do not recommend it.

## Validation

- A new crawl shows one indexable URL per product and no indexable sort or filter URL outside the decided list.
- Every product has at least one internal link from an indexable category.
- Markup of the special cases is valid, and values match page and feed.
- Logs show the share of parameters in Googlebot's requests falling.

## Troubleshooting

| Observation | Likely cause | Check |
|---|---|---|
| Products vanish from the index when sold out | noindex or 404 set automatically | Stock setting of theme or plugin |
| Category ranks with a filter URL | Filter page has more suitable content | Build the landing page, then canonicalize |
| Merchant Center reports a price mismatch | Page cache, currency by IP, tax display | Fetch the page without cookies from the target country |
| New products take weeks to appear | Only reachable through deep pagination | "New in" list, sitemap with correct `lastmod` |
| Rich result shows the lowest variant price | `AggregateOffer` or first variant | Markup per variant with `ProductGroup` |

## Prevention

- Agree on a rule for each new filter before it goes live: landing page or blocked.
- Imports must keep the URL when a product is updated.
- Weekly check of the special cases with `validate_structured_data.py --url-file special-cases.txt --fail-on high`.

Sources: [sources.md](sources.md), sections "Sitemaps, URLs, links and facets", "Structured data" and "CMS and frameworks".
