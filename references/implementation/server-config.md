# Implementation: web server, proxy and redirects

Read this to write a change for Apache, Nginx, PHP or the layer in front of them. These are proposals to adapt, not files to paste. Every change to a server, a redirect or a header needs explicit approval first.

## Contents

- [Before any change](#before-any-change)
- [Recipe: one address for every page](#recipe-one-address-for-every-page)
- [Recipe: redirect loop behind a proxy or CDN](#recipe-redirect-loop-behind-a-proxy-or-cdn)
- [Recipe: many individual redirects from one map](#recipe-many-individual-redirects-from-one-map)
- [Recipe: move a whole domain](#recipe-move-a-whole-domain)
- [Recipe: merged, moved and deleted groups of pages](#recipe-merged-moved-and-deleted-groups-of-pages)
- [Recipe: capital letters in URLs](#recipe-capital-letters-in-urls)
- [Recipe: canonical and noindex for files](#recipe-canonical-and-noindex-for-files)
- [Recipe: caching, compression and conditional requests](#recipe-caching-compression-and-conditional-requests)
- [Recipe: maintenance without losing pages](#recipe-maintenance-without-losing-pages)
- [Recipe: HSTS in safe steps](#recipe-hsts-in-safe-steps)

## Before any change

1. **Find the layer that answers.** CDN, load balancer, web server, application and plugins can all redirect or add headers. `curl -sI` shows traces: `server`, `via`, `cf-ray`, `x-redirect-by`. Change the layer where the rule lives. Do not add a second one that corrects the first.
2. **Read the existing files completely.** Rules run in order, and an earlier one may already catch the request.
3. **Back up, check, reload, test.**

| | Apache | Nginx |
|---|---|---|
| Place | `VirtualHost`, or `.htaccess` where `AllowOverride` permits it | `server` block and included files |
| Syntax check | `apachectl configtest` | `nginx -t` |
| Activate | `systemctl reload apache2` (`httpd` on Red Hat); `.htaccess` works at once | `systemctl reload nginx` |
| Undo | Copy the backup back, check, reload | Same |

4. **Order of redirects:** exceptions, single URLs, patterns, host and protocol last. Every target already has the final protocol, host and slash. This keeps each redirect to one hop.
5. **Browsers remember a 301,** often until the cache is cleared. Test new rules with 302, switch to 301 when the result is right.

## Recipe: one address for every page

**Problem.** The site answers under http and https, with and without `www`, with and without a slash at the end, or it takes several hops to the final address. Issue codes: `host_not_consolidated`, `redirect_chain`, `url_variants`.

**Root cause.** No rule, or one rule per variant that each add a hop.

**Affected URLs.** Every URL. `check_host_variants.py` tests the combinations.

**Implementation.** The slash part is only for sites that use slashes. Leave it out otherwise.

Nginx. A `map` works out the final path, so slash, host and protocol change in the same hop:

```nginx
# http context
map $request_uri $final_uri {
    default                                       $request_uri;
    ~^/\.well-known/                              $request_uri;
    "~^(?<path>[^?]*/[^/.?]+)(?<query>\?.*)?$"    $path/$query;
}

server {
    listen 80;
    server_name example.com www.example.com;
    return 301 https://www.example.com$final_uri;
}
server {
    listen 443 ssl;
    server_name example.com;
    # certificate lines here must cover example.com as well
    return 301 https://www.example.com$final_uri;
}
server {
    listen 443 ssl;
    server_name www.example.com;
    # existing settings stay
    if ($final_uri != $request_uri) { return 301 https://www.example.com$final_uri; }
}
```

Use `$request_uri` in `return`, not `$uri`. `$uri` is decoded, and an encoded line break in it would let an attacker add response headers.

Apache, in the `VirtualHost` for both ports or in `.htaccess` above other rules:

```apache
RewriteEngine On

# Missing slash, corrected together with host and protocol
RewriteCond %{REQUEST_METHOD} ^(GET|HEAD)$
RewriteCond %{REQUEST_URI} !^/\.well-known/
RewriteCond %{REQUEST_URI} !(/|\.[^/.]+)$
RewriteCond %{DOCUMENT_ROOT}%{REQUEST_URI} !-f
RewriteRule ^ https://www.example.com%{REQUEST_URI}/ [R=301,L]

# Everything else that is not on the final host and protocol
RewriteCond %{HTTPS} !=on [OR]
RewriteCond %{HTTP_HOST} !^www\.example\.com$ [NC]
RewriteRule ^ https://www.example.com%{REQUEST_URI} [R=301,L]
```

PHP, only if the server cannot be changed. First lines of the front controller, before any output:

```php
<?php
$host   = 'www.example.com';
$secure = ( $_SERVER['HTTPS'] ?? '' ) === 'on';
if ( ! $secure || strcasecmp( $_SERVER['HTTP_HOST'] ?? '', $host ) !== 0 ) {
    header( 'Location: https://' . $host . $_SERVER['REQUEST_URI'], true, 301 );
    exit;
}
```

**CMS notes.** WordPress: `home` and `siteurl` must both show the final address, otherwise WordPress redirects back. Put own rules above `# BEGIN WordPress`, because it rewrites the block between its markers. Next.js: `trailingSlash` in `next.config.js` decides about the slash, the hosting platform about the host. Shopify, Webflow: choose the primary domain in the settings. CDN: if it already redirects, do it only there. If TLS ends at a proxy, read the next recipe first.

**Expected result.** Each variant answers 301 with the final URL in the first `Location`. The final URL answers 200.

| Request | First answer |
|---|---|
| `http://example.com/boots?x=1` | 301 to `https://www.example.com/boots/?x=1` |
| `https://www.example.com/boots/` | 200 |
| `https://www.example.com/files/list.pdf` | 200 |

**Test.**

```
scripts/redirects/check_host_variants.py --site https://www.example.com
scripts/redirects/trace_redirects.py --url http://example.com/boots
```

Also test a form, a certificate renewal, a payment callback and one deep URL with parameters.

**Rollback.** Copy the saved file back, check, reload, purge the CDN. Visitors with a cached 301 keep it for a while. That is the reason for the test phase with 302.

## Recipe: redirect loop behind a proxy or CDN

**Problem.** "Too many redirects", sometimes only for part of the visitors. Issue code: `redirect_loop`.

**Root cause.** TLS ends at the proxy, which asks the server over http. The server redirects to https although the visitor already uses it. The original protocol is only in `X-Forwarded-Proto`.

**Affected URLs.** Every URL that reaches the server through the proxy.

**Implementation.** Best: encrypt the way to the server as well (Cloudflare: "Full (strict)" instead of "Flexible") and keep the normal rules. If the proxy must use http, decide by the header. Trust it only if the server cannot be reached except through the proxy.

```nginx
# http context
map $http_x_forwarded_proto $visitor_used_http {
    default 0;
    http    1;
}
map $http_x_forwarded_proto $visitor_https {
    default "";
    https   on;
}
# server block for the site
if ($visitor_used_http) { return 301 https://www.example.com$request_uri; }
# location that hands over to PHP: tells the application that the visitor uses https
fastcgi_param HTTPS $visitor_https if_not_empty;
```

```apache
RewriteEngine On
RewriteCond %{HTTP:X-Forwarded-Proto} =http
RewriteRule ^ https://www.example.com%{REQUEST_URI} [R=301,L]
# Tells applications that the visitor uses https
SetEnvIf X-Forwarded-Proto "^https$" HTTPS=on
```

**CMS notes.** WordPress: code for `wp-config.php` in [php-wordpress.md](php-wordpress.md). Frameworks have a setting for trusted proxies: `trust proxy` in Express, `TrustProxies` in Laravel, `trusted_proxies` in Symfony, `SECURE_PROXY_SSL_HEADER` in Django.

**Expected result.** http is redirected once, https answers 200 directly.

**Test.** `trace_redirects.py --url http://www.example.com/ --url https://www.example.com/`, then the login page and a page with a form. Compare a request through the proxy with a direct one, if the server allows it.

**Rollback.** Restore file and proxy setting together. If only one of them goes back, the loop returns.

## Recipe: many individual redirects from one map

**Problem.** Old addresses return 404 or lead to the home page after a restructuring. Issue codes: `client_error`, `redirect_to_error`, `redirect_map_failure`.

**Root cause.** Redirects were forgotten, or were added one by one in several places.

**Affected URLs.** Old URLs with visitors, external links or indexed copies. Sources: Search Console, analytics, logs, backlink export, old sitemap.

**Implementation.** One approved CSV is the source ([template](../../templates/redirect-mapping.csv)). Check it, convert it, include it.

```
scripts/redirects/validate_redirect_map.py --map redirects.csv --offline
```

```python
import csv
from urllib.parse import unquote, urlsplit

with open("redirects.csv", encoding="utf-8-sig", newline="") as source, \
        open("nginx-redirects.map", "w", encoding="utf-8", newline="\n") as nginx, \
        open("apache-redirects.txt", "w", encoding="utf-8", newline="\n") as apache:
    for row in csv.DictReader(source):
        old, new = unquote(urlsplit(row["old_url"]).path), row["new_url"].strip()
        if not new:
            continue  # answered with 410 or 404 on purpose
        if set(old + new) & set(' "\\;${}') or urlsplit(row["old_url"]).query:
            print("Write this rule by hand:", row["old_url"])
            continue
        nginx.write(f'"{old}" "{new}";\n')
        apache.write(f"{old} {new}\n")
```

Nginx compares the decoded path without query string:

```nginx
# http context
map_hash_max_size    16384;
map_hash_bucket_size 256;
map $uri $redirect_target {
    include /etc/nginx/nginx-redirects.map;
}
# server block, before the other redirects
if ($redirect_target) { return 301 $redirect_target$is_args$args; }
```

Apache allows `RewriteMap` only in the server configuration, not in `.htaccess`:

```apache
# VirtualHost
RewriteEngine On
RewriteMap redirects "txt:/etc/apache2/apache-redirects.txt"
RewriteCond ${redirects:%{REQUEST_URI}} ^(.+)$
RewriteRule ^ %1 [R=301,NE,L]
```

`NE` keeps encoded characters in the target as they are. In `.htaccess`, write one anchored rule per URL instead:

```apache
RewriteRule ^shoes/boots\.html$ https://www.example.com/boots/ [R=301,L]
```

**CMS notes.** WordPress: a redirect plugin is fine for some dozens, more belong into the server. Shopify: Online Store, Navigation, URL Redirects, with CSV import. The old path must not exist any more. Webflow: 301 redirects in the site settings. Next.js: `redirects()`, see [javascript-frameworks.md](javascript-frameworks.md). CDN: bulk redirect lists. All platforms limit the number, so check the plan.

**Expected result.** Each old URL answers with one 301 to its equivalent, which answers 200 and is indexable.

**Test.**

```
scripts/redirects/validate_redirect_map.py --map redirects.csv
```

Test neighbours as well: a URL that merely begins like an old one must behave as before.

**Rollback.** Take out the `include` or `RewriteMap` line, or restore the previous version of the map. Keep maps in version control.

## Recipe: move a whole domain

**Problem.** The site gets a new domain, and old addresses must lead to their new equivalents.

**Root cause.** Planned change. The usual faults: everything goes to the home page, the map runs after the general rule, the old certificate expires.

**Affected URLs.** Every URL of the old host, including images, PDF files and feeds.

**Implementation.** Map first, then the general rule. The complete procedure is in [migration-audit.md](../../workflows/migration-audit.md).

```nginx
server {
    listen 80;
    listen 443 ssl;
    server_name old.example.com;
    # certificate for old.example.com stays valid as long as the redirects
    if ($redirect_target) { return 301 $redirect_target; }
    location = /robots.txt { root /var/www/old-domain; }
    location / { return 301 https://www.example.com$request_uri; }
}
```

```apache
# VirtualHost of the old host, ports 80 and 443
RewriteEngine On
RewriteMap redirects "txt:/etc/apache2/apache-redirects.txt"
RewriteCond ${redirects:%{REQUEST_URI}} ^(.+)$
RewriteRule ^ %1 [R=301,NE,L]
RewriteRule ^/?robots\.txt$ - [L]
RewriteRule ^ https://www.example.com%{REQUEST_URI} [R=301,L]
```

The old host keeps its own robots.txt that blocks nothing. If it redirects to the new file and that one blocks a path, crawlers cannot see the redirects under this path.

**CMS notes.** Hosted shops: connect the old domain to the new shop and use its redirect list. WordPress: change the site address with `wp search-replace` on a copy first. Keep the DNS records and the registration of the old domain.

**Expected result.** One hop from every old URL. The new URL has a canonical to itself, and internal links, sitemap and hreflang show only new URLs.

**Test.**

```
scripts/redirects/validate_redirect_map.py --map redirects.csv
scripts/reporting/compare_crawls.py --before crawl-old --after crawl-new --map redirects.csv --out changes.csv
```

**Rollback.** Possible for a few hours or days: remove the redirects, publish the old site again. After Google has processed the move, going back is a second move. Keep the redirects for at least a year, better for as long as anyone uses the old links.

## Recipe: merged, moved and deleted groups of pages

**Problem.** Several weak pages become one, a directory changes its name, or products disappear.

**Root cause.** Planned clean-up, for example after [index bloat](../troubleshooting/index-bloat.md) or [crawled pages that are not indexed](../troubleshooting/crawled-not-indexed.md).

**Affected URLs.** The list from the content decision, never a guess by pattern alone.

**Implementation.** Decide per URL:

| Situation | Answer |
|---|---|
| Another page serves the same need | 301 to exactly that page |
| Nothing serves the need | 410 or 404 |
| Product comes back | 200 with a note on the page |
| "Everything to the home page" | No. Google treats it like a missing page, and visitors are lost |

```nginx
# Quotes are needed because of the braces
rewrite "^/blog/\d{4}/\d{2}/(.+)$" https://www.example.com/blog/$1 permanent;
location ^~ /press/2014/ { return 410; }
```

```apache
RewriteRule ^/?blog/\d{4}/\d{2}/(.+)$ https://www.example.com/blog/$1 [R=301,L]
RewriteRule ^/?press/2014/ - [G]
```

**CMS notes.** WordPress sends deleted posts to the trash, and their address returns 404. For 410 use the server rule or a redirect plugin. Shopify returns 404 for deleted products and has no 410: add a redirect only where a successor exists. Update internal links and the sitemap in the same release.

**Expected result.** Merged pages lead to the page with their content. Deleted pages answer 410 or 404 with a helpful error page.

**Test.** `check_status.py --url-file old-urls.txt`, and two neighbours of each pattern that must not match.

**Rollback.** Remove the rule and publish the pages again from the backup of their content. Make this backup before deleting.

## Recipe: capital letters in URLs

**Problem.** `/Boots/` and `/boots/` both answer 200. Issue code: `url_variants`.

**Root cause.** The file system or the application ignores case, and links were written both ways.

**Affected URLs.** URLs with capital letters that have a twin in small letters. Exclude paths where case matters: files, tokens, API paths.

**Implementation.** Correct the links first. Then redirect.

```apache
# VirtualHost: RewriteMap is not allowed in .htaccess
RewriteEngine On
RewriteMap lower int:tolower
RewriteCond %{REQUEST_URI} [A-Z]
RewriteCond %{REQUEST_URI} !^/(files|api|media)/
RewriteRule ^ https://www.example.com${lower:%{REQUEST_URI}} [R=301,L]
```

Nginx has no function for small letters without an extra module. List the known variants in the redirect map above, or let the application compare the requested path with the stored one and redirect:

```php
<?php
$path = parse_url( $_SERVER['REQUEST_URI'], PHP_URL_PATH );
if ( $path !== $product['path'] ) {
    header( 'Location: https://www.example.com' . $product['path'], true, 301 );
    exit;
}
```

**CMS notes.** WordPress and Shopify store addresses in small letters. If capitals appear, look at hand-written links and at campaign URLs. IIS ignores case: use the rule "Enforce lowercase URLs" of the URL Rewrite module.

**Expected result.** The variant answers 301, the stored address 200. No internal link needs the redirect.

**Test.** `trace_redirects.py --url https://www.example.com/Boots/`, then a file with a capital letter in its name.

**Rollback.** Remove the rule. The canonical tag still names the stored address in the meantime.

## Recipe: canonical and noindex for files

**Problem.** A PDF file ranks instead of the page with the same content, or exports and feeds appear in search. Files have no HTML head.

**Root cause.** Instructions for such files must be sent as HTTP headers, and nobody configured them.

**Affected URLs.** PDF files with an HTML twin, CSV and XLSX exports, print versions. Find them with `site:example.com filetype:pdf` as a first impression and with the Page indexing report as evidence.

**Implementation.**

```nginx
location = /files/boot-care.pdf {
    add_header Link '<https://www.example.com/guides/boot-care>; rel="canonical"' always;
}
location ~* \.(csv|xlsx)$ {
    add_header X-Robots-Tag "noindex" always;
}
```

A `location` with its own `add_header` no longer inherits those of the level above, for example HSTS. Repeat them there, or use `add_header_inherit merge` from Nginx 1.29.3 on.

```apache
# Needs mod_headers
<Files "boot-care.pdf">
    Header set Link "<https://www.example.com/guides/boot-care>; rel=\"canonical\""
</Files>
<FilesMatch "\.(csv|xlsx)$">
    Header set X-Robots-Tag "noindex"
</FilesMatch>
```

**CMS notes.** WordPress serves files directly from `wp-content/uploads`, so plugins do not see the request and the server needs the rule. Shopify and Webflow offer no headers of your own for files: link the HTML page instead of the file, or remove the file.

**Expected result.** The header is there on GET and HEAD. Google shows the HTML page after some weeks. The canonical stays a hint, `noindex` is binding.

**Test.** `curl -sI https://www.example.com/files/boot-care.pdf`, and `parse_robots.py --site https://www.example.com --test /files/boot-care.pdf`, because a blocked file hides its header.

**Rollback.** Remove the lines and reload. Pages come back after the next crawl.

## Recipe: caching, compression and conditional requests

**Problem.** Slow answers, repeated downloads of unchanged pages, crawling limited by the server. Issue codes: `slow_response`, `lab_performance`.

**Root cause.** Every request runs the application, files are sent without compression or lifetime, and unchanged pages are sent again in full.

**Affected URLs.** Static files by type. Pages without personal content by template.

**Implementation.**

```nginx
gzip on;
gzip_vary on;
gzip_proxied any;
gzip_types text/css application/javascript application/json application/xml image/svg+xml;

# Only for files with a fingerprint in the name, such as app.3f9a1c2b.js
location ~* "\.[0-9a-f]{8,}\.(css|js|woff2|webp|avif|jpe?g|png|svg)$" {
    add_header Cache-Control "public, max-age=31536000, immutable";
}
```

```apache
<IfModule mod_deflate.c>
    AddOutputFilterByType DEFLATE text/html text/css application/javascript application/json application/xml image/svg+xml
</IfModule>
<FilesMatch "\.[0-9a-f]{8,}\.(css|js|woff2|webp|avif|jpe?g|png|svg)$">
    Header set Cache-Control "public, max-age=31536000, immutable"
</FilesMatch>
```

A page whose output depends on one record can answer "not modified". This saves crawl time on large sites:

```php
<?php
$changed = max( $product['updated_at'], TEMPLATE_UPDATED_AT ); // Unix time
$since   = strtotime( $_SERVER['HTTP_IF_MODIFIED_SINCE'] ?? '' );
header( 'Last-Modified: ' . gmdate( 'D, d M Y H:i:s', $changed ) . ' GMT' );
header( 'Cache-Control: no-cache' );
if ( $since !== false && $since >= $changed ) {
    http_response_code( 304 );
    exit;
}
```

Never cache pages with a cart, an account or a login in a shared cache.

**CMS notes.** WordPress: page cache by the host or one plugin, plus an object cache. Two page caches at once cause stale pages. WooCommerce: exclude cart, checkout and account. Shopify and Webflow manage caching themselves. Next.js: lifetimes per route, see [javascript-frameworks.md](javascript-frameworks.md).

**Expected result.** Repeated requests for files come from the browser cache. Unchanged pages answer 304 without a body. Response time of cached pages falls clearly below 0.8 s at the 75th percentile.

**Test.** `curl -sI -H "Accept-Encoding: gzip, br" URL` shows `content-encoding` and `cache-control`. `curl -s -o NUL -w "%{http_code}" -H "If-Modified-Since: <date>" URL` shows 304 (`/dev/null` instead of `NUL` outside Windows). Then change a price and check that the new one appears.

**Rollback.** Switch the cache off by configuration and purge it. Files marked `immutable` stay in browsers: give the corrected file a new name.

## Recipe: maintenance without losing pages

**Problem.** During maintenance the site shows an error page with status 200, or a 404. Issue codes: `server_error`, `soft_404`.

**Root cause.** The maintenance page is a normal page or replaces the application.

**Affected URLs.** All pages. robots.txt must keep answering 200: if it returns 503, Google stops crawling the whole site for hours.

**Implementation.** Apache. The switch is a file that is created and removed:

```apache
ErrorDocument 503 /maintenance.html
RewriteEngine On
RewriteCond %{DOCUMENT_ROOT}/maintenance.on -f
RewriteCond %{REQUEST_URI} !^/(maintenance\.html|robots\.txt)$
RewriteRule ^ - [R=503,L]
Header always set Retry-After "3600" "expr=%{REQUEST_STATUS} == 503"
```

Nginx: see [server-errors-5xx.md](../troubleshooting/server-errors-5xx.md).

**CMS notes.** WordPress answers 503 during its own updates. Maintenance plugins differ, so check the status code. Shopify: the password page of the store is not a maintenance mode, search engines lose the pages behind it. For a shop that pauses, limit its functions instead of closing the site.

**Expected result.** Pages answer 503 with `Retry-After`, robots.txt answers 200. Use it for hours, at most for one or two days. After longer periods pages drop out of the index.

**Test.** `check_status.py --url https://www.example.com/ --url https://www.example.com/robots.txt` while the switch is on, and again afterwards. Set a reminder for switching it off.

**Rollback.** Delete `maintenance.on`. Purge the CDN, because some store error pages.

## Recipe: HSTS in safe steps

**Problem.** The first request of returning visitors still goes over http. Issue code: `hsts_missing`.

**Root cause.** The header is not configured.

**Affected URLs.** The host, and all subdomains if `includeSubDomains` is set.

**Implementation.** This is a security measure and saves one redirect. It is not a ranking factor. Start short, raise when nothing breaks: five minutes, one week, one year.

```nginx
add_header Strict-Transport-Security "max-age=300" always;
```

```apache
Header always set Strict-Transport-Security "max-age=300"
```

Add `includeSubDomains` only after every subdomain works over https, including internal ones. `preload` puts the domain into browsers. Leaving that list takes months, so it is a separate decision of the owner.

**CMS notes.** Shopify and most hosted platforms set it themselves. With a CDN, set it in one place only.

**Expected result.** Browsers use https without asking first. curl and crawlers still see the 301 from http.

**Test.** `check_host_variants.py --site https://www.example.com`, and a visit to each subdomain in use.

**Rollback.** Send `max-age=0` over https and keep it for as long as the old value ran. Deleting the header is not enough, because browsers remember it.
