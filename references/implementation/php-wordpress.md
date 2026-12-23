# Implementation: WordPress, WooCommerce and PHP

Read this to write a correction for WordPress or an own PHP application. Background and diagnosis: [wordpress-seo.md](../wordpress-seo.md). Publishing content, changing plugins and editing files on a live site need explicit approval.

## Contents

- [Where the code belongs](#where-the-code-belongs)
- [Recipe: noindex for thin archives and filter views](#recipe-noindex-for-thin-archives-and-filter-views)
- [Recipe: correct a wrong or double canonical](#recipe-correct-a-wrong-or-double-canonical)
- [Recipe: switch off attachment pages](#recipe-switch-off-attachment-pages)
- [Recipe: titles from data](#recipe-titles-from-data)
- [Recipe: core sitemap without excluded content](#recipe-core-sitemap-without-excluded-content)
- [Recipe: site address behind a proxy](#recipe-site-address-behind-a-proxy)
- [Recipe: 410 for content that is gone](#recipe-410-for-content-that-is-gone)
- [Recipe: one product markup in WooCommerce](#recipe-one-product-markup-in-woocommerce)
- [Recipe: report of pages nobody links to in the text](#recipe-report-of-pages-nobody-links-to-in-the-text)
- [Recipe: honest status codes in PHP applications](#recipe-honest-status-codes-in-php-applications)

## Where the code belongs

1. **Setting before code.** If the SEO plugin has a switch for it, use the switch.
2. **Small site plugin, not the theme.** A theme update or change removes code from `functions.php`. Never edit core, plugins or a parent theme.
3. **One function per ticket,** with the ticket number in a comment.
4. **Order:** staging copy, backup of files and database, change, cache purge, test, approval, live, test again.

`wp-content/plugins/example-site-seo/example-site-seo.php`. The snippets below go into this file:

```php
<?php
/**
 * Plugin Name: Example site SEO rules
 * Description: Reviewed corrections. One function per ticket.
 * Version: 1.0.0
 */
defined( 'ABSPATH' ) || exit;
```

Undo for all of them: `wp plugin deactivate example-site-seo`, then purge every cache. That is the main advantage of this file.

First find out which component prints the element. The hook differs:

| Element | WordPress core | Yoast SEO | Rank Math |
|---|---|---|---|
| Robots | `wp_robots` (array) | `wpseo_robots` (text). Yoast overrides the core value | `rank_math/frontend/robots` (array) |
| Canonical | `get_canonical_url` | `wpseo_canonical` | `rank_math/frontend/canonical` |
| Title | `document_title_parts` | `wpseo_title` | `rank_math/frontend/title` |
| Sitemap | `wp_sitemaps_…` | Settings and `wpseo_sitemap_…` | Settings and own filters |

## Recipe: noindex for thin archives and filter views

**Problem.** Tag archives with one post, date archives, search results and sorted product lists are in the index or are "Crawled - currently not indexed". Issue codes: `content_thin`, `url_parameters_indexable`, `content_duplicate`.

**Root cause.** WordPress creates an archive for every tag, date and author, and WooCommerce a view for every filter.

**Affected URLs.** Archive types below a minimum of items, URLs with filter parameters. List them before the change, with clicks from Search Console. Pages with clicks deserve content instead.

**Implementation.** One rule for all, then the hook that fits:

```php
function example_exclude_from_search(): bool {
    if ( is_search() || is_date() ) {
        return true;
    }
    if ( ( is_tag() || is_tax( 'product_tag' ) ) && $GLOBALS['wp_query']->found_posts < 3 ) {
        return true;
    }
    foreach ( array_keys( $_GET ) as $name ) {
        if ( in_array( $name, array( 'orderby', 'min_price', 'max_price', 'rating_filter' ), true ) || 0 === strpos( (string) $name, 'filter_' ) ) {
            return true;
        }
    }
    return false;
}

// Without an SEO plugin
add_filter( 'wp_robots', function ( array $robots ) {
    if ( example_exclude_from_search() ) {
        $robots['noindex'] = true;
    }
    return $robots;
} );

// With Yoast SEO, instead of the filter above
add_filter( 'wpseo_robots', function ( $robots ) {
    return example_exclude_from_search() ? 'noindex, follow' : $robots;
} );
```

Rank Math passes an array. Its vendor documents the filter, not the keys, so write the value to the log once and check the output after the change:

```php
add_filter( 'rank_math/frontend/robots', function ( $robots ) {
    if ( example_exclude_from_search() ) {
        $robots['index'] = 'noindex';
    }
    return $robots;
} );
```

**CMS notes.** Do not block the same URLs in robots.txt at the same time: crawlers must see the noindex. Block later, when the pages have left the index. Page caches must distinguish the parameters.

**Expected result.** The chosen views carry noindex. Tags with three or more posts, categories and products do not. A tag returns to the index by itself when it has grown.

**Test.**

```
scripts/indexability/classify_indexability.py --url "https://www.example.com/tag/rare/" --url "https://www.example.com/shop/?orderby=price" --url "https://www.example.com/shop/"
```

**Rollback.** Deactivate the plugin, purge caches. Pages come back after the next crawl.

## Recipe: correct a wrong or double canonical

**Problem.** The canonical names another page, another host, or appears twice. Issue codes: `canonical_multiple`, `canonical_cross_domain`, `canonical_to_redirect`.

**Root cause.** Theme and plugin both print it, an old value is stored in the field of the plugin, or a search and replace missed the staging domain.

**Affected URLs.** All pages if the theme prints it. Single pages if the field holds an old value.

**Implementation.** Double tag: remove `<link rel="canonical"` from the theme's `header.php`, in the child theme. Yoast SEO removes the tag of the core by itself. Wrong values: correct the field "Canonical URL" of the page. Many wrong values with one pattern:

```php
add_filter( 'wpseo_canonical', function ( $canonical ) {
    return is_string( $canonical ) ? str_replace( 'https://staging.example.com', 'https://www.example.com', $canonical ) : $canonical;
} );
```

This is a bridge. The clean repair is in the database, dry run first:

```bash
wp search-replace 'https://staging.example.com' 'https://www.example.com' --all-tables-with-prefix --dry-run
```

Run it without `--dry-run` only after a backup and with approval.

**CMS notes.** Without an SEO plugin the core prints a canonical only on single posts and pages, not on archives. Yoast SEO leaves it out on pages with noindex, which is correct.

**Expected result.** One canonical per page, on the live host, to the address itself.

**Test.** `check_canonicals.py --url-file sample.txt --fetch-targets 50`

**Rollback.** Restore the child theme file or the database backup, or deactivate the plugin.

## Recipe: switch off attachment pages

**Problem.** Hundreds of pages that show only an image are crawled or indexed. Issue code: `content_thin`.

**Root cause.** Sites installed before WordPress 6.4 keep a page for each uploaded file.

**Affected URLs.** All media files with an own page. Check for pages with clicks first.

**Implementation.**

```bash
wp option get wp_attachment_pages_enabled      # 1 = active
wp option update wp_attachment_pages_enabled 0
```

The addresses then redirect to the file itself.

**CMS notes.** Yoast SEO and Rank Math have their own switch for this. Use one of the two. Galleries that link to attachment pages must link to the file or to nothing.

**Expected result.** Attachment addresses answer with a redirect and leave the index. The attachment sitemap of an SEO plugin disappears.

**Test.** `trace_redirects.py --url https://www.example.com/sample-image/`

**Rollback.** Set the option back to 1.

## Recipe: titles from data

**Problem.** Many pages of a post type have the same or an unclear title. Issue codes: `title_duplicate`, `title_multiple`, `title_missing`.

**Root cause.** The template has a fixed `<title>`, or the title lacks what makes the pages different.

**Affected URLs.** One post type or archive type.

**Implementation.** Without an SEO plugin. Delete `<title>` from `header.php` first:

```php
add_action( 'after_setup_theme', function () {
    add_theme_support( 'title-tag' );
} );

add_filter( 'document_title_parts', function ( array $parts ) {
    if ( is_singular( 'event' ) ) {
        $city = get_post_meta( get_the_ID(), 'city', true );
        $date = get_post_meta( get_the_ID(), 'start_date', true );
        $parts['title'] = trim( implode( ' ', array_filter( array( $parts['title'], $city, $date ) ) ) );
    }
    return $parts;
} );
```

**CMS notes.** With an SEO plugin use its templates with variables, for example title, category, site name. Do not add this filter as well. WooCommerce: attributes that customers search for, such as size or colour, belong into the product name if every variant has its own page.

**Expected result.** Each page of the type has one distinct title.

**Test.** `find_duplicates.py --crawl crawl-after --field title`

**Rollback.** Deactivate the plugin or restore the template of the SEO plugin. Note the old template text before the change.

## Recipe: core sitemap without excluded content

**Problem.** The sitemap lists users, tags or pages that carry noindex. Issue codes: `sitemap_not_indexable`, `sitemap_non_200`.

**Root cause.** The core sitemap does not know the exclusion rules of the site.

**Affected URLs.** `/wp-sitemap.xml` and its parts. With an SEO plugin the core sitemap is off, and its settings count.

**Implementation.** The same rule as for noindex, here a field that editors set:

```php
add_filter( 'wp_sitemaps_add_provider', function ( $provider, $name ) {
    return 'users' === $name ? false : $provider;
}, 10, 2 );

add_filter( 'wp_sitemaps_taxonomies', function ( array $taxonomies ) {
    unset( $taxonomies['post_tag'], $taxonomies['product_tag'] );
    return $taxonomies;
} );

add_filter( 'wp_sitemaps_posts_query_args', function ( array $args, string $post_type ) {
    $args['meta_query'][] = array( 'key' => '_example_noindex', 'compare' => 'NOT EXISTS' );
    return $args;
}, 10, 2 );
```

**CMS notes.** The name `_example_noindex` stands for the field that your noindex rule reads. After changes to taxonomies save the permalinks once if the sitemap answers 404.

**Expected result.** Only canonical, indexable addresses in the sitemap.

**Test.** `compare_sitemap_crawl.py --crawl crawl-after --site https://www.example.com`

**Rollback.** Deactivate the plugin. The sitemap is generated anew with each request.

## Recipe: site address behind a proxy

**Problem.** Redirect loop at the login or on all pages, or http addresses in canonical and images. Issue codes: `redirect_loop`, `canonical_to_http`, `security_mixed_content`.

**Root cause.** TLS ends at a proxy or CDN. WordPress sees http and redirects to https without end, or builds http addresses.

**Affected URLs.** The whole site.

**Implementation.** In `wp-config.php`, above the line "That's all, stop editing". Only if visitors can reach the server through the proxy alone, because the header can be forged:

```php
if ( ( $_SERVER['HTTP_X_FORWARDED_PROTO'] ?? '' ) === 'https' ) {
    $_SERVER['HTTPS'] = 'on';
}
define( 'WP_HOME', 'https://www.example.com' );
define( 'WP_SITEURL', 'https://www.example.com' );
```

`WP_SITEURL` names the folder with the WordPress files and can differ from `WP_HOME`. Read both current values first: `wp option get home`, `wp option get siteurl`.

**CMS notes.** Remove plugins that repair mixed content once addresses are correct. They cost time on every request. Cloudflare: "Full (strict)" for the connection to the server.

**Expected result.** Login works, one hop from http to https, only https in the source code.

**Test.** `check_host_variants.py --site https://www.example.com`, a login, and `run_audit.py --url https://www.example.com --out-dir audit-after --max-pages 50`

**Rollback.** Copy the saved `wp-config.php` back. Keep access by SFTP or SSH open during the change, because the admin area may be out of reach.

## Recipe: 410 for content that is gone

**Problem.** Deleted pages redirect to a similar post nobody asked for, or stay in reports for a long time. Issue codes: `client_error`, `redirect_to_home`.

**Root cause.** WordPress guesses a target when a post with a similar slug exists. Plugins often send all 404 pages to the home page.

**Affected URLs.** A list of addresses removed on purpose and without a successor.

**Implementation.**

```php
add_action( 'template_redirect', function () {
    if ( ! is_404() ) {
        return;
    }
    $gone = array( '/press/2014/', '/sale-2019/' );
    $path = wp_parse_url( $_SERVER['REQUEST_URI'] ?? '', PHP_URL_PATH );
    if ( in_array( $path, $gone, true ) ) {
        remove_action( 'template_redirect', 'redirect_canonical' );
        status_header( 410 );
    }
}, 5 );
```

To switch off the guessing for the whole site:

```php
add_filter( 'do_redirect_guess_404_permalink', '__return_false' );
```

**CMS notes.** 404 is just as correct as 410, and Google treats both nearly alike. Use 410 when it helps your own overview. Switch off "redirect all 404 pages to the home page" in redirect plugins.

**Expected result.** The addresses answer 410 with the normal error page. All other unknown addresses answer 404.

**Test.** `check_status.py --url https://www.example.com/press/2014/ --url https://www.example.com/no-such-page/`

**Rollback.** Take the address out of the list.

## Recipe: one product markup in WooCommerce

**Problem.** Two different `Product` items on a page, or facts such as the brand are missing. Issue codes: `schema_conflict`, `schema_missing_recommended`.

**Root cause.** WooCommerce prints markup, and theme, SEO plugin or review plugin print it again with other values.

**Affected URLs.** All products.

**Implementation.** Decide on one source and switch off the others. If WooCommerce should stop, because the other source is complete:

```php
add_filter( 'woocommerce_structured_data_product', '__return_empty_array' );
```

If WooCommerce stays, add only facts that the page shows:

```php
add_filter( 'woocommerce_structured_data_product', function ( $markup, $product ) {
    $brand = $product->get_attribute( 'pa_brand' );
    if ( '' !== $brand && empty( $markup['brand'] ) ) {
        $markup['brand'] = array( '@type' => 'Brand', 'name' => $brand );
    }
    return $markup;
}, 10, 2 );
```

**CMS notes.** Newer WooCommerce versions have own fields for brand and GTIN. Look at the output first, and use them instead of code. SEO plugins with a WooCommerce add-on replace the markup of WooCommerce.

**Expected result.** One `Product` per product page, with the price that visitors see, in every currency and variant.

**Test.** `validate_structured_data.py --url https://www.example.com/product/trail-boot/`, then the Rich Results Test. Check a variable product and one that is out of stock as well.

**Rollback.** Deactivate the plugin.

## Recipe: report of pages nobody links to in the text

**Problem.** Useful pages can only be reached through archives or not at all. Issue code: `orphan_candidate`.

**Root cause.** New content is published without links from existing pages.

**Affected URLs.** Published posts, pages and products.

**Implementation.** Read-only report. Save as `pages-without-links.php` outside the web root:

```php
<?php
// wp eval-file pages-without-links.php > pages-without-links.csv
global $wpdb;
$own    = wp_parse_url( home_url(), PHP_URL_HOST );
$linked = array();
foreach ( $wpdb->get_results( "SELECT ID, post_content FROM {$wpdb->posts} WHERE post_status = 'publish' AND post_content LIKE '%href=%'" ) as $post ) {
    preg_match_all( '/href=["\']([^"\'#?]+)/i', $post->post_content, $found );
    foreach ( $found[1] as $url ) {
        $host = wp_parse_url( $url, PHP_URL_HOST );
        $path = wp_parse_url( $url, PHP_URL_PATH );
        if ( $path && ( ! $host || $host === $own ) ) {
            $linked[ untrailingslashit( $path ) ][ $post->ID ] = true;
        }
    }
}
$query = array( 'post_type' => array_values( get_post_types( array( 'public' => true ) ) ), 'post_status' => 'publish', 'numberposts' => -1, 'fields' => 'ids' );
echo "type,url\n";
foreach ( get_posts( $query ) as $id ) {
    $path = untrailingslashit( (string) wp_parse_url( get_permalink( $id ), PHP_URL_PATH ) );
    if ( ! array_diff( array_keys( $linked[ $path ] ?? array() ), array( $id ) ) ) {
        echo get_post_type( $id ) . ',' . get_permalink( $id ) . "\n";
    }
}
```

**CMS notes.** The report sees links in the content field, not those in menus, page builder data, widgets or related-post blocks. On large sites run it on a copy, because it reads all content into memory.

**Expected result.** A list for editors: link from a fitting page, merge, or remove.

**Test.** Compare with the crawl, which sees all links: `find_orphans.py --crawl crawl --site https://www.example.com`

**Rollback.** Nothing was changed. Delete the file after use.

## Recipe: honest status codes in PHP applications

**Problem.** Missing products show "not found" with status 200, and outages show an empty page. Issue codes: `soft_404`, `missing_page_not_404`, `server_error`.

**Root cause.** The application prints an error text without setting the status, or catches errors and carries on.

**Affected URLs.** All dynamic routes.

**Implementation.** Decide before the first output:

```php
<?php
ob_start(); // keeps headers changeable until the page is complete

set_exception_handler( function ( Throwable $error ) {
    error_log( (string) $error );
    while ( ob_get_level() > 0 ) {
        ob_end_clean();
    }
    http_response_code( 503 );
    header( 'Retry-After: 600' );
    require __DIR__ . '/templates/error.php';
} );

$product = find_product( $slug ); // throws when the database is unreachable, null when unknown
if ( $product === null ) {
    http_response_code( 404 );
    require __DIR__ . '/templates/404.php';
    exit;
}
require __DIR__ . '/templates/product.php';
```

A category that is empty for a short time can stay at 200 with noindex. A deleted one answers 404.

**CMS notes.** Laravel: `abort( 404 )` or `findOrFail()`. Symfony: `createNotFoundException()`. WordPress: `$wp_query->set_404(); status_header( 404 );` in own templates.

**Expected result.** Unknown address 404, temporary fault 503, everything else 200 or a redirect.

**Test.** `check_status.py --url https://www.example.com/products/no-such-product`. On staging stop the database and request a product.

**Rollback.** Previous release. Watch the error rate in the log afterwards: faults that used to be hidden become visible, which is the purpose.
