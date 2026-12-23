# WordPress technical SEO

Read this once you have *verified* that a site runs on WordPress. It covers what core, SEO plugins, themes, caches and WooCommerce contribute, and how to find which of them causes a problem.

## Contents

- [Concept](#concept)
- [How it works](#how-it-works): identify the setup, core defaults, SEO plugins, archives, caching
- [SEO implications](#seo-implications)
- [Common problems](#common-problems)
- [Diagnostic method](#diagnostic-method): find the responsible component
- [Tools](#tools)
- [Implementation](#implementation): settings and code
- [Validation](#validation)
- [Troubleshooting](#troubleshooting)
- [Prevention](#prevention)

## Concept

The HTML of a WordPress page is written by many authors: core, theme, SEO plugin, cache, translation plugin, page builder, server. Most WordPress SEO faults are two authors writing the same thing, or none. Work therefore starts with the question *who prints this line?*, not with a list of plugins to install.

**Investigate without assumptions.** Do not name a plugin as the cause because it is often one. Show the line it prints, or the difference with the plugin switched off on staging.

## How it works

### Identify the setup from outside

| Evidence | Tells you |
|---|---|
| `/wp-content/`, `/wp-includes/` in resources, `Link: <…/wp-json/>; rel="https://api.w.org/"` | WordPress |
| `/wp-content/themes/NAME/`, `/wp-content/plugins/NAME/` | Theme and plugins that load files |
| HTML comment or attributes near title and canonical | SEO plugin |
| `/wp-sitemap.xml` answers | Core sitemap, no SEO plugin replaces it |
| `/sitemap_index.xml` answers | Yoast SEO or Rank Math |
| Response headers `X-Cache`, `CF-Cache-Status`, `X-LiteSpeed-Cache` | Cache layers |
| `/?rest_route=/` or `/wp-json/` lists routes | Namespaces of active plugins |

Plugins without front-end files stay invisible. Ask for the plugin list instead of guessing, if access is possible (`wp plugin list`).

### What core does without a plugin

| Topic | Default behaviour | Consequence |
|---|---|---|
| Sitemap | `/wp-sitemap.xml`, 2,000 URLs per file, includes users and taxonomies | Off when the site discourages indexing |
| Canonical | Only on single posts and pages | None on archives and the blog list |
| "Discourage search engines" | Prints noindex. No longer a `Disallow` | The classic leftover after a launch |
| robots.txt | Virtual: blocks `/wp-admin/`, allows `admin-ajax.php`, names the sitemap | A real file in the web root replaces it completely |
| Redirects | Corrects slash, protocol, host and guesses similar addresses | Can send a wrong URL to an unexpected post |
| Attachment pages | Off for sites created with 6.4 or later, on for older ones | One thin page per image |
| Lazy loading, `fetchpriority` | Set automatically, first images excluded | Themes and optimisation plugins interfere |
| Pagination | `/page/2/`, paginated posts `/2/` | Self-canonical through SEO plugins |

### SEO plugins

Yoast SEO, Rank Math, All in One SEO and SEOPress do the same jobs: titles, descriptions, robots, canonicals, sitemaps, markup, partly redirects. **Exactly one may be active.** Before a change, know how titles, noindex settings and redirects move to the new plugin, because they are stored in different database fields.

Which archives a plugin sets to noindex by default depends on version and settings. Inspect the output, do not quote defaults.

| Task | Yoast SEO | Rank Math | AIOSEO, SEOPress |
|---|---|---|---|
| Per post | Panel below the editor or sidebar | Sidebar | Panel below the editor |
| Archives | Settings, per content type and taxonomy | Titles & Meta | Search appearance, or Titles & Metas |
| Sitemap | `/sitemap_index.xml` | `/sitemap_index.xml` | `/sitemap.xml`, `/sitemaps.xml` |
| Code | `wpseo_canonical`, `wpseo_robots` filters | `rank_math/frontend/…` filters | Own filters, see their documentation |

Menu names change between versions. Check them in the installation.

### Archives

| Archive | Keep in the index when | Otherwise |
|---|---|---|
| Categories | They work as topic pages with several posts | Merge |
| Tags | Same condition, and no overlap with categories | Remove tags with one or two posts |
| Author | Several authors, with real profiles | One author: redirect or noindex, it copies the blog |
| Date | Almost never | noindex or switch off |
| Attachment pages | Never on normal sites | Switch off, they then redirect to the media file |
| Search `/?s=` | Never | noindex. Blocked only after removal from the index |
| Post formats, custom types | If they carry content | Check `public` and `has_archive` in the registration |

### Performance and stability

- **Page cache** decides server time. Without it, every visit starts PHP and dozens of queries. Check that anonymous visits get a `HIT`.
- **Object cache** (Redis, Memcached) helps logged-in visitors, shops and uncached pages.
- **Autoloaded options** are read on every request. Site Health warns above 800 KB (WordPress 6.6 or later).
- **PHP errors** show up as 500, as a page cut off in the middle, or as text before the document starts, which also breaks the head.
- **`admin-ajax.php`** and heart-beat requests load PHP on pages that would otherwise be cached.

## SEO implications

- One checkbox, "Discourage search engines", takes the site out of search. Check it first after each launch.
- Tags, authors, dates and attachments can multiply the number of URLs without new content.
- Two components with different canonicals or two product descriptions lead to unclear signals that no single tool reports as an error.

## Common problems

| Problem | How it shows | Root causes to test |
|---|---|---|
| Whole site noindex | `noindex_present` on all pages | Reading setting, plugin, header from a staging configuration |
| Two canonicals or titles | `canonical_multiple`, `title_multiple` | Theme prints its own, two SEO plugins |
| Sitemap 404 or outdated | `sitemap_missing`, `sitemap_invalid` | Rewrite rules, cache, text before the XML declaration |
| Thin archives indexed | `content_thin`, index bloat | Archive settings |
| Attachment pages | Many URLs with one image | Upgraded site |
| Redirect loop | `redirect_loop` | Site address http behind a proxy, two layers with slash rules |
| Slow first byte | `slow_response` | No page cache, slow queries, external requests in PHP |
| Hacked pages | Foreign titles in search | Outdated plugin. See [security-seo.md](security-seo.md) |
| Language versions unconnected | `hreflang_no_return` | Translations not linked in the plugin, separate multisites |

## Diagnostic method

1. **Verify WordPress and list the layers** as described above.
2. **Collect the output**, not the settings: title, robots, canonical, markup and headers of one URL per type (post, page, category, tag, author, attachment, search, product).
   ```
   scripts/metadata/extract_metadata.py --url-file one-per-type.txt --out output.csv
   ```
3. **Bypass the caches.** Request once more with a random parameter, for example `?nocache=123`, and compare the headers. Old HTML in a cache explains many "the fix does not work" cases.
4. **Locate the author of a line.** Search theme and plugins for a unique part of it.
   ```
   grep -rn "og:locale" wp-content/themes wp-content/plugins --include=*.php
   ```
5. **Isolate on staging.** Switch off half of the plugins, test, halve again. Then the theme. Never on the live site.
6. **Read the error log** for the time of the fault: PHP, web server, and `wp-content/debug.log` on staging.
7. **Check the database side** for slow sites: Query Monitor on staging shows queries, HTTP calls and hooks per page.
8. **Name the component, the setting or the line of code** as the root cause.

## Tools

| Tool | Use | Caution |
|---|---|---|
| WP-CLI | `wp option get blog_public`, `wp plugin list`, `wp rewrite list`, `wp post list` | Reading is harmless. Every `update`, `set` or `delete` needs approval and a backup |
| Query Monitor | Slow queries, hooks, HTTP calls | Staging, or live only for administrators |
| Site Health | Versions, autoloaded options, REST and loopback problems | |
| Health Check & Troubleshooting plugin | Switch off plugins for your own session only | Still test on staging first |
| `run_audit.py --audit-type wordpress` | Outside view | |

## Implementation

Prefer settings to code, and a small site plugin to the theme's `functions.php`, which a theme change removes.

**Read before you change:**

```bash
wp option get blog_public                     # 0 = search engines discouraged
wp option get home && wp option get siteurl   # both https and the preferred host?
wp option get wp_attachment_pages_enabled     # 1 = attachment pages active
```

**noindex for selected archives without an SEO plugin:**

```php
add_filter( 'wp_robots', function ( array $robots ) {
    if ( is_date() || is_search() || ( is_tag() && $GLOBALS['wp_query']->found_posts < 3 ) ) {
        $robots['noindex'] = true;
        $robots['follow']  = true;
    }
    return $robots;
} );
```

**Users and unused taxonomies out of the core sitemap:**

```php
add_filter( 'wp_sitemaps_add_provider', function ( $provider, $name ) {
    return 'users' === $name ? false : $provider;
}, 10, 2 );
```

**HTTPS behind a proxy,** in `wp-config.php` above the line "That's all, stop editing". Only if the proxy is the only way to the server, because the header can be forged:

```php
if ( ( $_SERVER['HTTP_X_FORWARDED_PROTO'] ?? '' ) === 'https' ) {
    $_SERVER['HTTPS'] = 'on';
}
```

Each recipe with test, expected result and rollback: [implementation/php-wordpress.md](implementation/php-wordpress.md).

**Before any approved change:** database and file backup that has been restored once, staging copy, note of the old value, maintenance window for risky steps. Permalink structure, site address and SEO plugin changes count as risky.

**Redirects:** a plugin is fine for some dozens. Hundreds belong into the server configuration, because each plugin redirect starts PHP.

**Multilingual plugins:** WPML, Polylang and TranslatePress print hreflang themselves. Do not add it elsewhere. For multisite networks a connector plugin is needed, since separate sites do not know each other.

## Validation

- Purge every cache layer first: plugin, server, CDN. Then compare the output of the same URLs as in step 2 of the diagnosis.
- Check a logged-out and a mobile request.
- After rewrite or permalink changes: old URLs redirect in one hop, `/sitemap_index.xml` and `/robots.txt` answer 200.
- WooCommerce: complete a test order in test mode after changes to caching or scripts.

## Troubleshooting

| Observation | Likely cause | Check |
|---|---|---|
| Setting changed, output did not | Cache, or another component prints the line | Random parameter, search the code |
| Sitemap shows a blank page or an XML error | Spaces or PHP notices before `<?xml` | First bytes with `curl -s URL` |
| robots.txt differs from the setting | Real file in the web root, or a CDN rule | File system, response headers |
| 404 on all posts, pages work | Rewrite rules missing | Save permalinks once, with approval |
| Unknown URL redirects to an unrelated post | WordPress looks for a post whose slug starts the same way | Compare the slugs. The filter `do_redirect_guess_404_permalink` switches it off |
| Canonical shows the staging domain | Search and replace missed serialized data | `wp search-replace --dry-run` |
| Everything slow at certain times | Cron jobs, backups, bots without cache | Access log per minute |

## Prevention

- Updates go through staging and are followed by the same output comparison: save the table from step 2 as a baseline.
- One person decides on plugins. Every plugin has an owner and a reason.
- Monitor `blog_public`, robots.txt and the noindex state of the home page every day.

Sources: [sources.md](sources.md), section "CMS and frameworks".
