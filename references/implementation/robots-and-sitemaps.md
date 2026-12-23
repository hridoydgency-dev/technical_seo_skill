# Implementation: robots.txt and sitemaps

Read this to change crawling rules or to build sitemaps. robots.txt and sitemap configuration are never changed without explicit approval: one wrong line can stop crawling of the whole site.

## Contents

- [Where the files come from](#where-the-files-come-from)
- [Recipe: a robots.txt with a reason for each line](#recipe-a-robotstxt-with-a-reason-for-each-line)
- [Recipe: stop crawling of filter and sort parameters](#recipe-stop-crawling-of-filter-and-sort-parameters)
- [Recipe: unblock CSS and JavaScript](#recipe-unblock-css-and-javascript)
- [Recipe: sitemap from the same rule as the page](#recipe-sitemap-from-the-same-rule-as-the-page)
- [Recipe: hreflang sitemap with complete sets](#recipe-hreflang-sitemap-with-complete-sets)
- [Recipe: image and video sitemaps](#recipe-image-and-video-sitemaps)
- [Recipe: tell Bing and others about changes](#recipe-tell-bing-and-others-about-changes)

## Where the files come from

| Platform | robots.txt | Sitemap |
|---|---|---|
| WordPress | Generated, unless a real file lies in the web root. Filter `robots_txt` or the editor of the SEO plugin | `/wp-sitemap.xml`, or that of the SEO plugin. Only one may be active |
| Shopify | Template `robots.txt.liquid` replaces the generated one | Generated, not editable |
| Webflow | Site settings, SEO | Generated, or an own file in the settings |
| Next.js | `app/robots.ts` or `public/robots.txt`, not both | `app/sitemap.ts` or a file |
| React, Vue, Angular, Gatsby, Nuxt | Static file in the public folder, or a module | Build step or module |
| Own PHP or other systems | File in the web root | Generator, see below |

Each host needs its own robots.txt: `www.example.com`, `shop.example.com` and `example.com` count separately. A CDN can add or replace lines, so always compare the public address with the source.

## Recipe: a robots.txt with a reason for each line

**Problem.** The file is missing, holds copied rules nobody understands, or blocks too much. Issue codes: `robots_syntax`, `robots_blocks_site`, `sitemap_undeclared`.

**Root cause.** Rules from templates of other sites, a staging file that went live, or crawl rules used to keep pages out of search.

**Affected URLs.** Everything a pattern matches. Test this instead of reading it.

**Implementation.** Start from "everything allowed" and add only lines with a reason:

```robots
User-agent: *
# Internal search creates endless pages
Disallow: /search
# Cart and account: nothing to index, no content for search
Disallow: /cart
Disallow: /account

Sitemap: https://www.example.com/sitemap.xml
```

Rules to remember:

- A crawler uses only the group that names it best. With a group for `Googlebot`, the rules under `*` do not apply to Googlebot.
- The longest matching rule wins. With equal length, `Allow` wins.
- Blocking stops crawling, not indexing. To remove a page, allow crawling and send noindex.
- robots.txt is public and no protection. Private areas need a login.

**CMS notes.** WordPress, in a small site plugin:

```php
add_filter( 'robots_txt', function ( $output, $public ) {
    if ( ! $public ) {
        return $output; // the site is hidden on purpose
    }
    return str_replace( "Disallow: /wp-admin/\n", "Disallow: /wp-admin/\nDisallow: /?s=\nDisallow: /search/\n", $output );
}, 20, 2 );
```

Shopify, `templates/robots.txt.liquid`. The loop keeps the maintained default rules and adds to them. Shopify gives no support for changes to this file:

```liquid
{% for group in robots.default_groups %}
  {{- group.user_agent }}
  {%- for rule in group.rules -%}
    {{ rule }}
  {%- endfor -%}
  {%- if group.user_agent.value == '*' -%}
    {{ 'Disallow: /*?*view=*' }}
  {%- endif -%}
  {%- if group.sitemap != blank -%}
    {{ group.sitemap }}
  {%- endif -%}
{% endfor %}
```

Next.js, `app/robots.ts`:

```ts
import type { MetadataRoute } from 'next'

export default function robots(): MetadataRoute.Robots {
  return {
    rules: { userAgent: '*', disallow: ['/search', '/cart', '/account'] },
    sitemap: 'https://www.example.com/sitemap.xml',
  }
}
```

**Expected result.** Important pages, CSS, JavaScript and images are allowed. The listed areas are blocked. Google uses the new file within about a day.

**Test.** Before the release against the live site's URLs, afterwards against the live file:

```
scripts/robots/parse_robots.py --site https://www.example.com --proposed new-robots.txt --test-file key-pages.txt
scripts/robots/parse_robots.py --site https://www.example.com --test-file key-pages.txt --expect-allowed
```

**Rollback.** Put the previous file back and purge the CDN. In Search Console a recrawl of robots.txt can be requested in the robots.txt report.

## Recipe: stop crawling of filter and sort parameters

**Problem.** Crawlers spend their time on combinations of filters, sorting and views. Issue codes: `url_crawl_trap`, `url_parameters_indexable`, `log_crawl_waste`.

**Root cause.** Every filter is a link, and every combination is a new address.

**Affected URLs.** Counted, not guessed: `detect_parameters.py --crawl crawl` and the access logs.

**Implementation.** The order decides. A blocked page cannot be read, so its noindex or canonical has no effect any more.

1. Decide per parameter: does anyone search for this selection? If yes, build a proper page with its own address.
2. Look for blocked-to-be URLs with clicks or external links. Give them a canonical or redirect first and wait until they have left the index.
3. Turn filters without a page into buttons, see [html-head.md](html-head.md).
4. Then block:

```robots
User-agent: *
Disallow: /*?sort=
Disallow: /*&sort=
Disallow: /*?view=
Disallow: /*&view=
Disallow: /*?price=
Disallow: /*&price=
```

Two lines per parameter are precise. One line such as `/*?*sort=` also catches `?resort=`.

**CMS notes.** WooCommerce: `orderby`, `min_price`, `max_price`, `filter_…`, `rating_filter`. Shopify blocks sorting and combined tags by default, but not every filter parameter of the theme. Magento, Shopware and others: check the parameters of the layered navigation.

**Expected result.** Requests for these patterns by verified crawlers fall within days to weeks. Requests for products and categories do not. More crawling of important pages is possible, not guaranteed.

**Test.** `parse_robots.py --file new-robots.txt --base-url https://www.example.com --test /boots/ --test "/boots/?sort=price" --test "/boots/?page=2"`. Page 2 must stay allowed. Later compare logs with `analyze_logs.py`.

**Rollback.** Remove the lines. Crawling resumes on its own.

## Recipe: unblock CSS and JavaScript

**Problem.** Google renders pages without layout or content. Issue code: `robots_blocks_resources`.

**Root cause.** Old rules such as `Disallow: /wp-includes/`, `/assets/` or `/*.js$`, or an API path that delivers the content.

**Affected URLs.** Resources that indexable pages load, found with `run_audit.py` or in the live test of URL Inspection.

**Implementation.** Delete the rule. If the directory also holds something that should stay blocked, allow the needed part, because the longer rule wins:

```robots
User-agent: *
Disallow: /app/
Allow: /app/assets/
Allow: /app/api/products
```

**CMS notes.** WordPress: only `/wp-admin/` is blocked by default, with `admin-ajax.php` allowed. Security plugins sometimes add more. Resources on other hosts follow the robots.txt of that host.

**Expected result.** The rendered page looks complete in the live test.

**Test.** `parse_robots.py --site https://www.example.com --test /app/assets/app.js --test /app/api/products --expect-allowed`

**Rollback.** Restore the file. There is hardly a reason to, because these resources need no protection from crawlers.

## Recipe: sitemap from the same rule as the page

**Problem.** The sitemap lists redirects, errors, noindex pages or old addresses, or lacks new pages. Issue codes: `sitemap_non_200`, `sitemap_not_indexable`, `sitemap_missing_pages`, `sitemap_defect`, `sitemap_missing`.

**Root cause.** The generator uses its own rule, is a file that someone exported once, or takes the wrong date.

**Affected URLs.** One sitemap file, usually one content type.

**Implementation.** The list contains a page if it is public, answers 200, has no noindex and names itself as canonical. `lastmod` is the date of the last real change of the content, not the build date. `priority` and `changefreq` are ignored by Google.

A generator that works with any database, writes files of at most 50,000 URLs and an index:

```python
"""Write sitemap files from rows of (absolute canonical URL, last content change as datetime with time zone)."""
from pathlib import Path
from xml.sax.saxutils import escape

LIMIT = 50_000  # per file; the second limit is 50 MB uncompressed
HEAD = '<?xml version="1.0" encoding="UTF-8"?>\n'
SPACE = 'xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"'


def entry(tag, url, changed):
    date = f"<lastmod>{changed.isoformat(timespec='seconds')}</lastmod>" if changed else ""
    return f"<{tag}><loc>{escape(url)}</loc>{date}</{tag}>\n"


def write_sitemaps(rows, folder, base):
    """Return the address of the index file. ``rows`` come from the query that also decides about noindex."""
    rows, folder, files = sorted(rows, key=lambda row: row[0]), Path(folder), []
    folder.mkdir(parents=True, exist_ok=True)
    for start in range(0, len(rows), LIMIT):
        part = rows[start:start + LIMIT]
        name = f"pages-{len(files) + 1}.xml"
        body = "".join(entry("url", url, changed) for url, changed in part)
        temporary = folder / f"{name}.tmp"
        temporary.write_text(f"{HEAD}<urlset {SPACE}>\n{body}</urlset>\n", encoding="utf-8")
        temporary.replace(folder / name)  # crawlers never see half a file
        files.append((f"{base}/{name}", max((changed for _, changed in part if changed), default=None)))
    index = "".join(entry("sitemap", url, changed) for url, changed in files)
    (folder / "index.xml").write_text(f"{HEAD}<sitemapindex {SPACE}>\n{index}</sitemapindex>\n", encoding="utf-8")
    return f"{base}/index.xml"
```

Next.js, `app/sitemap.ts`:

```ts
import type { MetadataRoute } from 'next'
import { getIndexableProducts } from '@/lib/products'

export default async function sitemap(): Promise<MetadataRoute.Sitemap> {
  const products = await getIndexableProducts() // same condition as the page's robots rule
  return products.map((product) => ({
    url: `https://www.example.com${product.path}`,
    lastModified: product.contentChangedAt,
  }))
}
```

**CMS notes.** WordPress: code to remove content types or single posts from the core sitemap is in [php-wordpress.md](php-wordpress.md). Shopify lists all published products. To take one out, unpublish it or set `seo.hidden`. Webflow: the switch per page or collection.

**Expected result.** Every listed URL is final, indexable and canonical. New pages appear within the agreed time. A sitemap helps discovery, it does not guarantee indexing.

**Test.**

```
scripts/sitemap/validate_sitemap.py --sitemap https://www.example.com/sitemaps/index.xml --check-urls
scripts/sitemap/compare_sitemap_crawl.py --crawl crawl-after --site https://www.example.com
```

**Rollback.** Put the old files back. While an address changes, keep the old one as a redirect and submit the new one in Search Console.

## Recipe: hreflang sitemap with complete sets

**Problem.** Many languages make the HTML heavy, or templates print incomplete sets. Issue codes: `hreflang_no_return`, `hreflang_no_self`, `hreflang_conflict`.

**Root cause.** Several places maintain the relations between versions.

**Affected URLs.** All pages with translations.

**Implementation.** Each version has its own `url` element, and each repeats the complete set:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">
  <url>
    <loc>https://www.example.com/uk/boots/</loc>
    <xhtml:link rel="alternate" hreflang="en-gb" href="https://www.example.com/uk/boots/"/>
    <xhtml:link rel="alternate" hreflang="de" href="https://www.example.com/de/stiefel/"/>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://www.example.com/boots/"/>
  </url>
  <url>
    <loc>https://www.example.com/de/stiefel/</loc>
    <xhtml:link rel="alternate" hreflang="en-gb" href="https://www.example.com/uk/boots/"/>
    <xhtml:link rel="alternate" hreflang="de" href="https://www.example.com/de/stiefel/"/>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://www.example.com/boots/"/>
  </url>
  <url>
    <loc>https://www.example.com/boots/</loc>
    <xhtml:link rel="alternate" hreflang="en-gb" href="https://www.example.com/uk/boots/"/>
    <xhtml:link rel="alternate" hreflang="de" href="https://www.example.com/de/stiefel/"/>
    <xhtml:link rel="alternate" hreflang="x-default" href="https://www.example.com/boots/"/>
  </url>
</urlset>
```

Remove the annotations from HTML and headers in the same release. Two sources contradict each other sooner or later.

**CMS notes.** WPML and Polylang write HTML, some SEO plugins write the sitemap: choose one. Next.js: `alternates.languages` in `app/sitemap.ts`. Shopify Markets prints HTML by itself.

**Expected result.** The complete set is found on every member, also across domains, if all of them are verified in Search Console.

**Test.** `check_hreflang.py --sitemap https://www.example.com/sitemaps/languages.xml --fetch-targets 100`

**Rollback.** Restore HTML annotations and the old sitemap together.

## Recipe: image and video sitemaps

**Problem.** Images or videos that matter for the business are not found, because scripts load them.

**Root cause.** No `<img>` or `<video>` with an address in the HTML. Repair this first. The sitemap is a second way, not a replacement.

**Affected URLs.** Pages with important images or videos, not decoration.

**Implementation.** For images only `image:loc` counts. Google ignores the former tags for title, caption, place and licence:

```xml
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:image="http://www.google.com/schemas/sitemap-image/1.1">
  <url>
    <loc>https://www.example.com/boots/trail-boot</loc>
    <image:image><image:loc>https://cdn.example.com/images/trail-boot-front.webp</image:loc></image:image>
    <image:image><image:loc>https://cdn.example.com/images/trail-boot-sole.webp</image:loc></image:image>
  </url>
</urlset>
```

A video needs thumbnail, title, description and either the file or the player:

```xml
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:video="http://www.google.com/schemas/sitemap-video/1.1">
  <url>
    <loc>https://www.example.com/guides/boot-care</loc>
    <video:video>
      <video:thumbnail_loc>https://www.example.com/video/boot-care.jpg</video:thumbnail_loc>
      <video:title>How to wax leather boots</video:title>
      <video:description>Cleaning, waxing and polishing in four minutes.</video:description>
      <video:content_loc>https://www.example.com/video/boot-care.mp4</video:content_loc>
      <video:duration>240</video:duration>
    </video:video>
  </url>
</urlset>
```

**CMS notes.** SEO plugins for WordPress and Shopify's own sitemap list product images already. Images on a CDN: verify that host in Search Console as well.

**Expected result.** The files can be fetched, are not blocked and appear on the page itself. Video results additionally need a page whose main purpose is the video.

**Test.** `validate_sitemap.py --sitemap https://www.example.com/sitemaps/images.xml`, then the live test of one page.

**Rollback.** Remove the file from robots.txt and Search Console. Nothing else depends on it.

## Recipe: tell Bing and others about changes

**Problem.** New, changed or deleted pages reach Bing and its partners late.

**Root cause.** These engines wait for their next crawl. IndexNow tells them. Google does not take part.

**Affected URLs.** Only URLs whose content changed, including deleted ones.

**Implementation.** This sends the URLs to an outside service, so it needs approval once. Create a key of 8 to 128 characters, publish it as a text file on the host, and send changes in batches:

```python
import json
import urllib.request

HOST, KEY = "www.example.com", "the-key-from-the-text-file"


def announce(urls):
    """Send at most 10,000 changed URLs. 200 and 202 mean received, not indexed."""
    body = json.dumps({"host": HOST, "key": KEY, "keyLocation": f"https://{HOST}/{KEY}.txt", "urlList": urls[:10_000]}).encode()
    request = urllib.request.Request("https://api.indexnow.org/indexnow", body, {"Content-Type": "application/json; charset=utf-8"})
    with urllib.request.urlopen(request, timeout=20) as response:
        return response.status
```

**CMS notes.** Many SEO plugins, Cloudflare and some hosted platforms offer it as a switch. Use one sender only.

**Expected result.** Status 200 or 202. Bing Webmaster Tools lists the submitted URLs.

**Test.** One changed URL first. 403 means that the key file was not found, 422 that a URL belongs to another host, 429 that too many requests were sent.

**Rollback.** Stop sending and delete the key file. Submitted URLs cannot be called back.
