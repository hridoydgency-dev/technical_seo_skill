# Implementation: HTML head, links and images

Read this to repair titles, descriptions, canonical, robots, hreflang, links or the main image in templates. Examples use plain HTML and PHP. The rules are the same for every template language. WordPress: [php-wordpress.md](php-wordpress.md). React, Next.js, Angular, Vue: [javascript-frameworks.md](javascript-frameworks.md).

## Contents

- [Before any change](#before-any-change)
- [Recipe: an intact head](#recipe-an-intact-head)
- [Recipe: title and description from one template](#recipe-title-and-description-from-one-template)
- [Recipe: canonical from the stored address](#recipe-canonical-from-the-stored-address)
- [Recipe: noindex by rule](#recipe-noindex-by-rule)
- [Recipe: complete hreflang sets](#recipe-complete-hreflang-sets)
- [Recipe: links that crawlers can follow](#recipe-links-that-crawlers-can-follow)
- [Recipe: fast main image and stable layout](#recipe-fast-main-image-and-stable-layout)

## Before any change

1. Find out which component prints the element: theme, plugin, tag manager, framework or CDN. Search the code for `rel="canonical"`, `<title` and `name="robots"`.
2. Save the output of five URLs per template: `extract_metadata.py --url-file sample.txt --out before.csv`.
3. One source per element. If a plugin prints the canonical, the template must not print a second one.
4. Escape every value that comes from the database: `htmlspecialchars( $value, ENT_QUOTES )`.

## Recipe: an intact head

**Problem.** Canonical, robots or hreflang are in the source code, but search engines ignore them. Issue codes: `canonical_outside_head`, `canonical_head_risk`, `hreflang_outside_head`, `lang_missing`, `viewport_missing`.

**Root cause.** The HTML parser closes the head at the first element that does not belong there, such as `<img>`, `<div>` or `<iframe>`. Everything after it counts as body. Typical source: tracking code with `<noscript><img></noscript>` or a consent banner inserted at the top of the head.

**Affected URLs.** All pages with the shared head template.

**Implementation.** Important lines first, third-party code last:

```html
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Trail boot | Example Shop</title>
  <meta name="description" content="Waterproof trail boot with a stitched, replaceable sole.">
  <link rel="canonical" href="https://www.example.com/boots/trail-boot">
  <link rel="alternate" hreflang="en" href="https://www.example.com/boots/trail-boot">
  <link rel="alternate" hreflang="de" href="https://www.example.com/de/stiefel/trail">
  <link rel="alternate" hreflang="x-default" href="https://www.example.com/boots/trail-boot">
  <link rel="stylesheet" href="/css/app.3f9a1c2b.css">
  <script src="/js/app.9b8c7d6e.js" defer></script>
  <!-- third-party scripts here; their noscript images belong into the body -->
</head>
<body>
```

Allowed in the head: `title`, `meta`, `link`, `script`, `style`, `base`, `template`, and `noscript` with only `link`, `style` or `meta` inside.

**CMS notes.** WordPress: `wp_head()` directly before `</head>`, snippets of plugins with a later priority. Shopify: `theme.liquid`, app embeds after the SEO lines. Tag managers insert at run time: put nothing there that matters for indexing.

**Expected result.** All SEO elements are found in the head, in the raw HTML and after rendering.

**Test.** `check_canonicals.py --url https://www.example.com/boots/trail-boot` reports neither of the two head codes. In DevTools the elements are children of `<head>`.

**Rollback.** Restore the template, purge the page cache.

## Recipe: title and description from one template

**Problem.** Missing, identical or cut-off titles. Issue codes: `title_missing`, `title_duplicate`, `title_multiple`, `description_missing`.

**Root cause.** An empty SEO field without a fallback, a variable that is empty for some types, or two components that both print a title.

**Affected URLs.** One template or content type. Check whether the pages themselves are duplicates before writing titles: [duplicate-titles.md](../troubleshooting/duplicate-titles.md).

**Implementation.** A written title wins. Otherwise build one from facts that make the page different:

```php
<?php
function page_title( array $page, string $site ): string {
    $title = trim( $page['seo_title'] ?? '' );
    if ( $title === '' ) {
        $title = trim( ( $page['name'] ?? '' ) . ' ' . ( $page['detail'] ?? '' ) ); // detail: size, city, brand
    }
    if ( ( $page['number'] ?? 1 ) > 1 ) {
        $title .= ' – page ' . (int) $page['number'];
    }
    return $title === '' ? $site : $title . ' | ' . $site;
}
?>
<title><?= htmlspecialchars( page_title( $page, 'Example Shop' ), ENT_QUOTES ) ?></title>
<?php if ( ! empty( $page['summary'] ) ) : ?>
<meta name="description" content="<?= htmlspecialchars( $page['summary'], ENT_QUOTES ) ?>">
<?php endif; ?>
```

No description is better than the same description on every page: Google then chooses a passage from the page.

**CMS notes.** WordPress: theme support `title-tag`, no `<title>` in `header.php`. Shopify: `page_title` and `page_description` in `theme.liquid`; fields under "Search engine listing". Webflow: SEO settings of the collection template with fields of the collection.

**Expected result.** Every indexable page has one title of its own that names the page, not just the site. Google may still show another text.

**Test.**

```
scripts/metadata/find_missing.py --url-file sample.txt
scripts/metadata/find_duplicates.py --crawl crawl-after --field title
```

**Rollback.** Restore the template. Changes to titles of pages with traffic go live in groups, so that their effect can be compared.

## Recipe: canonical from the stored address

**Problem.** Canonical missing, wrong, or pointing to the home page or a category. Issue codes: `canonical_missing`, `canonical_many_to_one`, `canonical_multiple`, `canonical_relative`, `canonical_to_redirect`.

**Root cause.** A fixed value in a layout, the requested URL copied with all parameters, or two components that print the tag.

**Affected URLs.** Usually one template. Compare one page per template.

**Implementation.** Take the address from the record or the route, never from the request:

```php
<?php
function canonical( array $page ): string {
    $url = 'https://www.example.com' . $page['path'];          // stored path, already encoded
    $number = (int) ( $page['number'] ?? 1 );
    return $number > 1 ? $url . '?page=' . $number : $url;      // page 2 is not a copy of page 1
}
?>
<link rel="canonical" href="<?= htmlspecialchars( canonical( $page ), ENT_QUOTES ) ?>">
```

| Page | Canonical |
|---|---|
| Normal page | Itself |
| Same page with tracking or sort parameter | Clean URL |
| Page 2 of a list | Itself |
| Filter without search demand | Unfiltered list |
| Filter that should rank | Itself, with its own title and text |
| Copy of someone else's article | The original, if both sides agree |

**CMS notes.** WordPress: core and SEO plugins print it, so correct it by filter. Shopify: `<link rel="canonical" href="{{ canonical_url }}">`. Webflow: global canonical address in the SEO settings, without a slash at the end. PDF files need a header: [server-config.md](server-config.md).

**Expected result.** Exactly one absolute canonical per page, in the head, to a URL that answers 200 and is indexable. It is a hint: Google may choose another page.

**Test.**

```
scripts/canonical/check_canonicals.py --url-file sample.txt --fetch-targets 50
```

After some weeks compare declared and selected canonical in URL Inspection.

**Rollback.** Restore the template at once if products or categories disappear behind one address. This error costs positions quickly.

## Recipe: noindex by rule

**Problem.** Search results, carts, empty lists or internal pages appear in search, or important pages carry noindex. Issue codes: `noindex_present`, `directive_conflict`.

**Root cause.** Directives set by hand page by page, or a global switch from staging that went live.

**Affected URLs.** Page types, not single pages. Get the decision per type from the owner first.

**Implementation.** One function decides for the whole site:

```php
<?php
function robots_directive( array $page ): string {
    $never = [ 'search', 'cart', 'checkout', 'account' ];
    if ( in_array( $page['type'], $never, true ) ) {
        return 'noindex';
    }
    if ( in_array( $page['type'], [ 'tag', 'filter' ], true ) && $page['items'] < 3 ) {
        return 'noindex';
    }
    return ''; // no tag needed: indexing is the default
}
$robots = robots_directive( $page );
?>
<?php if ( $robots !== '' ) : ?>
<meta name="robots" content="<?= htmlspecialchars( $robots, ENT_QUOTES ) ?>">
<?php endif; ?>
```

The page must stay crawlable. A robots.txt rule would hide the directive. Protect staging with a login, not with noindex that travels with the release.

**CMS notes.** WordPress: filter `wp_robots`, or the SEO plugin's setting per type, not both. Shopify: condition in `theme.liquid` or the metafield `seo.hidden`. Webflow: switch per page. Next.js: `robots` in the metadata.

**Expected result.** Pages of the chosen types leave the index after the next crawl. All others are unchanged.

**Test.** One URL per type, wanted and unwanted:

```
scripts/indexability/classify_indexability.py --url-file key-pages.txt --expect-indexable
```

**Rollback.** Remove the rule. Pages return only after they are crawled again, which takes days to weeks. That is why a wrong noindex costs more than a late one.

## Recipe: complete hreflang sets

**Problem.** Visitors land on the wrong language version, or tools report missing return links. Issue codes: `hreflang_no_return`, `hreflang_invalid_code`, `hreflang_bad_target`, `hreflang_no_self`.

**Root cause.** Each version lists only some of the others, lists untranslated or excluded pages, or uses codes such as `en-UK`.

**Affected URLs.** Groups of translated pages. Pages without a translation need no annotation.

**Implementation.** Store the group once and print the same set on every member:

```php
<?php
// Only versions that are published, answer 200, are indexable and have a canonical to themselves
$versions = [
    'en-gb'     => 'https://www.example.com/uk/boots/',
    'en-us'     => 'https://www.example.com/us/boots/',
    'de'        => 'https://www.example.com/de/stiefel/',
    'x-default' => 'https://www.example.com/boots/',
];
if ( count( $versions ) > 1 ) {
    foreach ( $versions as $code => $url ) {
        printf( '<link rel="alternate" hreflang="%s" href="%s">' . "\n", htmlspecialchars( $code, ENT_QUOTES ), htmlspecialchars( $url, ENT_QUOTES ) );
    }
}
```

Language per ISO 639-1, region per ISO 3166-1 alpha-2, region only together with a language. Great Britain is `gb`. For many languages use the sitemap instead: [robots-and-sitemaps.md](robots-and-sitemaps.md).

**CMS notes.** WPML, Polylang, TranslatePress and Shopify Markets print the set themselves. Never add a second one. Webflow Localization does it for its own locales.

**Expected result.** All members show the identical set including themselves.

**Test.**

```
scripts/hreflang/check_hreflang.py --url-file language-group.txt
```

**Rollback.** Restore the template. A removed set does no lasting harm, a wrong canonical between languages does.

## Recipe: links that crawlers can follow

**Problem.** Pages are found only through the sitemap or not at all. Issue codes: `link_uncrawlable`, `orphan_candidate`, `link_without_text`.

**Root cause.** Navigation, "load more" or product tiles work with click handlers and have no address.

**Affected URLs.** Everything that is reachable only through these elements.

**Implementation.**

```html
<!-- Crawlers cannot follow these -->
<span onclick="go('boots')">Boots</span>
<a href="#" data-url="/boots/">Boots</a>

<!-- Works for crawlers and for keyboards. JavaScript may still catch the click -->
<a href="/boots/">Boots</a>
<a href="/boots/trail-boot"><img src="/images/trail-boot.webp" alt="Trail boot" width="400" height="300"></a>
<a href="/boots/?page=2">Load more boots</a>

<!-- A filter without its own page is a button, not a link -->
<button type="button" data-filter="color=red">Red</button>
```

**CMS notes.** Menus of WordPress, Shopify and Webflow print real links. Page builders and mega menus with "open on click" often do not. Frameworks: use the link component of the router.

**Expected result.** Every page that should rank has at least one real link in the raw HTML, from a page that is about the same topic.

**Test.**

```
scripts/links/extract_links.py --url https://www.example.com/ --uncrawlable
scripts/links/find_orphans.py --crawl crawl-after --site https://www.example.com
```

**Rollback.** Restore the component. Check menus on a phone and with the keyboard before and after.

## Recipe: fast main image and stable layout

**Problem.** The largest element appears late, or content jumps. Issue codes: `cwv_poor`, `cwv_needs_improvement`, `image_dimensions_missing`.

**Root cause.** The main image is loaded lazily, starts only after CSS or JavaScript, is too large, or has no reserved space.

**Affected URLs.** Templates with a large image above the fold.

**Implementation.**

```html
<!-- Main image: in the HTML, not lazy, with priority, in fitting sizes -->
<img src="/images/boot-1200.webp"
     srcset="/images/boot-600.webp 600w, /images/boot-1200.webp 1200w, /images/boot-1800.webp 1800w"
     sizes="(min-width: 1000px) 50vw, 100vw"
     width="1200" height="800" alt="Trail boot on wet rock" fetchpriority="high">

<!-- Everything below the fold -->
<img src="/images/sole-600.webp" width="600" height="400" alt="Stitched sole from the side" loading="lazy">
```

Only if the image cannot be in the HTML, for example as a CSS background:

```html
<link rel="preload" as="image" href="/images/hero-1200.webp" fetchpriority="high"
      imagesrcset="/images/hero-600.webp 600w, /images/hero-1200.webp 1200w" imagesizes="100vw">
```

Reserve space for banners, embeds and ads with `min-height` or `aspect-ratio`.

**CMS notes.** WordPress sets `fetchpriority` and lazy loading itself and may guess wrong with page builders. Plugins for lazy loading need an exception for the first image. Shopify: `image_tag` with `loading: 'eager', fetchpriority: 'high'` for the first image of the section. Next.js: `next/image` with the option for the main image, see [javascript-frameworks.md](javascript-frameworks.md).

**Expected result.** The main image starts among the first requests. Lab LCP falls at once, field data follows over 28 days.

**Test.** `psi_report.py --url https://www.example.com/boots/trail-boot --strategy mobile` before and after, five runs each, because single runs vary. In the DevTools network panel the image has priority "High".

**Rollback.** Restore the template. Too many images with high priority slow each other down, so keep it to one.
