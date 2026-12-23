# HTTP status codes and redirects

Read this for any status code question, redirect chains and loops, host consolidation, soft 404s, maintenance windows and broken links.

## Contents

- [Concept](#concept)
- [How it works](#how-it-works): status codes, redirects
- [SEO implications](#seo-implications)
- [Common problems](#common-problems)
- [Diagnostic method](#diagnostic-method): general, 4xx, 5xx, redirects, TLS and network
- [Tools](#tools)
- [Implementation](#implementation): which response for which situation
- [Validation](#validation)
- [Troubleshooting](#troubleshooting)
- [Prevention](#prevention)

## Concept

The status code tells a crawler what to do with a URL before it reads a word of the page. Google ignores the body of 3xx, 4xx and 5xx responses. A friendly error page with status 200 is a page to index, and an article served with status 500 does not exist.

## How it works

### Status codes and what Google does

| Code | Meaning | Google's handling | Use it, or fix it |
|---|---|---|---|
| 200 | OK | Content goes to indexing, no guarantee. Looks empty or like an error: soft 404 | Every page that should be indexed |
| 201, 202 | Created, Accepted | Waits a limited time for content, then processes what arrived | Not for pages. Return 200 |
| 204 | No Content | Nothing to process | Not for pages |
| 301 | Moved Permanently | Followed. Strong signal for the target | Permanent moves |
| 302 | Found | Followed. Weak signal for the target | Genuinely temporary moves |
| 303 | See Other | Handled like 302 | After form submissions |
| 304 | Not Modified | Content unchanged since the last crawl | Correct answer to a conditional request |
| 307 | Temporary Redirect | Like 302, keeps the request method | Temporary moves of forms and APIs |
| 308 | Permanent Redirect | Like 301, keeps the request method | Permanent moves. Framework default in Next.js |
| 400 | Bad Request | Content does not exist | Malformed URLs. For normal URLs, look at proxies and header limits |
| 401 | Unauthorized | Content does not exist | Staging and private areas |
| 403 | Forbidden | Content does not exist | Private areas. On public pages usually a firewall fault |
| 404 | Not Found | Removed from the index, crawled less and less | Unknown or removed URLs |
| 410 | Gone | Same as 404 | Deliberate, permanent removal |
| 429 | Too Many Requests | Treated as server overload: crawling slows | Short emergencies only |
| 500 | Internal Server Error | Crawling slows. URLs that keep failing are dropped | Always a fault |
| 502 | Bad Gateway | Same as 500 | Upstream application crashed or restarts |
| 503 | Service Unavailable | Same as 500, `Retry-After` states when to return | Planned downtime of up to one or two days |
| 504 | Gateway Timeout | Same as 500 | Upstream too slow |
| none | DNS failure, timeout, reset, TLS fault | Treated like 5xx. Indexed URLs disappear within days | Critical when it hits the whole host |

- Google treats all 4xx except 429 alike. The choice between 404 and 410 is for people and other clients. Practitioners report slightly faster removal with 410, which Google does not document.
- 401 and 403 do not slow crawling. To slow it, use 503 or 429 for hours, not days.
- Google's inspection tools do not follow redirects, so inspect the target URL itself.

### Redirects

- Googlebot follows up to **10 hops**. For site moves Google advises going straight to the final URL, ideally 3 hops or fewer.
- Permanent redirects pass ranking signals without a PageRank loss.
- Signals move only when Google has crawled the *old* URL again. Old URLs therefore need to stay crawlable and redirect for at least a year, longer if links still send visitors.
- The target must match. A mass redirect of unrelated URLs to the home page may be treated as a soft 404.
- An instant meta refresh counts as permanent, a delayed one as temporary. A JavaScript redirect works only if the page is rendered. Use both only where no server rule is possible.
- Redirects depend on one or more layers: CDN, load balancer, web server, application, CMS plugin, JavaScript. Most loops are two layers that disagree.

## SEO implications

- 5xx on a share of requests lowers the crawl rate of the whole host, not only of the failing URLs.
- A 404 on a page that lost its purpose is correct. "404 errors" in Search Console are not a penalty and need no mass redirects.
- Each internal link to a redirect or error costs a request and blurs the message about the preferred URL.
- A site that answers at several host variants lets Google choose the canonical host.

## Common problems

| Problem | Signal | Root causes to test |
|---|---|---|
| Chain | `redirect_chain` | Old rules were never updated after later moves |
| Loop | `redirect_loop` | CDN and application force opposite protocols, slash rules in two layers, cookie or geo rule |
| Redirect from https to http | `redirect_https_to_http` | Application behind a proxy does not know the visitor used https |
| Temporary code for a permanent move | `redirect_temporary` | Framework or plugin default |
| Several hosts answer | `host_not_consolidated` | Missing rule for one variant, second server |
| Missing pages answer 200 | `missing_page_not_404` | Single-page app, catch-all route, wrong error template |
| Soft 404 | `soft_404` | Empty category, sold-out page without content, script failure |
| Mass redirect to home | `redirect_to_home` | Catch-all rule, "404 to homepage" plugin |
| Redirect through a meta refresh | `redirect_meta_refresh` | Static hosting or page builder without server rules |
| Internal links go through redirects | `link_to_redirect` | Menu, templates and content still use the old address. Clean-up work, rarely urgent |
| Errors on linked or listed pages | `server_error`, `client_error`, `broken_internal_link`, `redirect_to_error`, `network_error` | See the 4xx and 5xx sections below |
| 403 only for crawlers | Logs, Crawl Stats | Bot protection. See [security-seo.md](security-seo.md) |

## Diagnostic method

### General

1. Request the URL without following redirects. The first answer is the one that counts.
   ```
   scripts/redirects/check_status.py --url https://example.com/page
   curl -sI https://example.com/page
   ```
   Some servers answer HEAD differently from GET. If a result looks odd, use `curl -s -o NUL -D - URL` (Windows) or `-o /dev/null` elsewhere.
2. Repeat it several times and from another network. Intermittent errors need a rate, not an example.
3. Find the layer. Headers such as `Server`, `Via`, `CF-Ray`, `X-Cache` or `X-Redirect-By` name it. If in doubt, ask the origin directly.
   ```
   curl -sI --resolve example.com:443:203.0.113.10 https://example.com/page
   ```
4. Compare with the log for the same minute.

### 4xx

Group the URLs by pattern and ask where they come from: internal links, sitemaps, external links, or nobody. Then decide per group.

| Origin and content | Decision |
|---|---|
| Moved, equivalent exists | 301 to it, update internal links |
| Removed, no equivalent | Keep 404 or 410, remove links |
| Linked from other sites, content gone | 301 to the closest page that satisfies the visitor, else 404 |
| Never existed (typing error in a template) | Fix the link |
| Never existed (scanner noise in logs) | Ignore |

### 5xx and no response

1. Is it the whole host, one template, or one time of day? Group by all three.
   ```
   scripts/logs/analyze_logs.py access.log --site https://example.com --view errors
   ```
2. Match the time with deployments, backups, cron jobs, traffic peaks and crawl peaks.
3. Read the application's error log for the same request. The status code names the symptom only.
4. Check capacity: worker limits, database connections, upstream timeouts.
5. For DNS and TLS, check the records, the certificate chain and its expiry from outside. When a script reports `tls_unverified`, your own computer may lack the root certificate: compare with another network before you blame the site.

### Redirects

1. Trace every hop, with two user agents if the device may matter.
   ```
   scripts/redirects/trace_redirects.py --url http://example.com/old --compare-agents browser-mobile
   ```
2. Name the layer that sends each hop.
3. For host rules, test all variants at once.
   ```
   scripts/redirects/check_host_variants.py --site https://example.com --sample https://example.com/services/
   ```
4. For a loop, remove cookies first. Then switch off layers one by one, on staging.

## Tools

| Tool | Use | Note |
|---|---|---|
| `curl -sI`, `curl -svo` | Single URL, headers, TLS details | On every system, `curl.exe` on Windows |
| `check_status.py`, `trace_redirects.py`, `check_host_variants.py` | Lists, chains, host variants | Free, read-only |
| `validate_redirect_map.py` | Complete redirect maps before and after launch | See [migrations.md](migrations.md) |
| Browser DevTools, Network tab with "Preserve log" | Redirects that need cookies or JavaScript | |
| Crawl Stats | Google's view of status codes and host health | Search Console |

## Implementation

| Situation | Response | Also do |
|---|---|---|
| Page moved for good | 301 or 308 to the equivalent | Update links, canonical, sitemap, hreflang |
| Page moved for a week | 302 or 307 | Set a reminder to remove it |
| Page removed, no substitute | 410 or 404 | Remove links and sitemap entry |
| Product out of stock, returns | 200 | Say so on the page, keep it linked |
| Product gone, successor exists | 301 to the successor | Only if it answers the same need |
| Empty category or filter result | 404, or noindex while it is temporary | |
| Planned maintenance, under two days | 503 with `Retry-After` for pages, 200 for robots.txt | Never 503 for robots.txt |
| Overload by crawlers | 503 or 429 for hours | Then fix capacity |
| Staging | 401 | Never rely on robots.txt |

One rule that sends every variant to one address in a single hop, for Nginx:

```nginx
server {
    listen 80;
    listen 443 ssl;
    server_name example.com;
    # ssl_certificate and ssl_certificate_key must cover example.com as well
    return 301 https://www.example.com$request_uri;
}
server {
    listen 80;
    server_name www.example.com;
    return 301 https://www.example.com$request_uri;
}
```

An application behind a proxy that keeps redirecting to http needs the original protocol:

```nginx
proxy_set_header Host $host;
proxy_set_header X-Forwarded-Proto $scheme;
```

The application must also be configured to trust that header. Complete recipes for Apache, Nginx, PHP, WordPress and Next.js, each with test and rollback: [implementation/server-config.md](implementation/server-config.md).

## Validation

- `trace_redirects.py` shows "single redirect" for each old URL and "no redirect" for each target.
- The target returns 200, is indexable and has a self-referencing canonical.
- URLs outside the rule behave as before. Test at least one neighbour per rule, because broad patterns are the usual accident.
- The next crawl shows no internal link to a 3xx, 4xx or 5xx.

## Troubleshooting

| Observation | Likely cause | Check |
|---|---|---|
| Browser shows a redirect that curl does not | Cached 301, HSTS, or JavaScript | Private window, `curl`, DevTools with cache off |
| curl shows 200, Search Console says redirect error | Rule by user agent, country or cookie | `--compare-agents`, verified log entries, URL Inspection |
| "Too many redirects" only when logged out | Language or cookie rule | Request without cookies |
| 301 works, old URL stays in the index | Old URL blocked by robots.txt, or not yet crawled | `parse_robots.py --test`, last crawl date |
| Page is fine, report says soft 404 | Google renders less than you see | `compare_rendered.py`, live test screenshot |
| Status differs between HEAD and GET | Application handles HEAD badly | Compare both, trust GET |

## Prevention

- Keep redirects in one layer, in version control, with a date and a reason per rule.
- When adding a redirect, update all rules that point to the old target. This keeps chains from forming.
- Test the four host variants and one random URL after each server or CDN change.
- Alert on the share of 5xx per minute, not on single errors.

Sources: [sources.md](sources.md), sections "Canonicalization, redirects and status codes" and "Migrations and downtime".
