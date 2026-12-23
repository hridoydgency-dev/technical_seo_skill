# Security and SEO

Read this for HTTPS, mixed content, security headers, firewalls and bot rules that affect crawlers, hacked sites, cloaking and unexpected redirects.

## Contents

- [Concept](#concept)
- [How it works](#how-it-works): HTTPS, headers, access control, bot management, hacking patterns
- [SEO implications](#seo-implications)
- [Common problems](#common-problems)
- [Diagnostic method](#diagnostic-method)
- [Tools](#tools)
- [Implementation](#implementation)
- [Validation](#validation)
- [Troubleshooting](#troubleshooting)
- [Prevention](#prevention)

## Concept

Security and crawling meet at two points: protection that also stops search engines, and attacks that use the site's search visibility.

**Never recommend weakening essential protection to make crawling easier.** Do not switch off the firewall, do not allow requests because of a user agent, do not open an administration area. The right answer is a precise exception for *verified* crawlers on *public* pages.

## How it works

### HTTPS

- HTTPS is preferred as canonical, unless the certificate is invalid, the page loads insecure resources, or it redirects or canonicalizes to http.
- **Mixed content:** a secure page loads `http://` files. Browsers block scripts and styles and upgrade or block images. The page can look broken for visitors and for the renderer.
- **HSTS** (`Strict-Transport-Security`) tells browsers to use https at once. It saves the redirect on later visits. It is not a ranking factor, and it cannot be withdrawn quickly.

### Security headers

`Content-Security-Policy`, `X-Content-Type-Options`, `Referrer-Policy` and `X-Frame-Options` protect visitors. They have no direct effect on rankings. Two side effects matter: a strict CSP can block the site's own scripts and thereby content, and `Referrer-Policy: no-referrer` on *other* sites hides where visitors come from.

### Access control

| Means | For crawlers | Suitable for |
|---|---|---|
| Login, HTTP authentication | 401, no content | Private areas, staging |
| IP allowlist | 403 | Staging, administration |
| robots.txt | Request not to crawl, public list of paths | Never for protection |
| noindex | Page readable by anyone | Not for confidential content |
| Secret URL | Found sooner or later | Never |

### Bot management

Firewalls and CDNs answer suspicious requests with 403, 429, or a JavaScript or CAPTCHA challenge. A crawler cannot solve a challenge. If it is delivered with status 200, Google may even index the challenge text.

Large CDNs know verified search crawlers and let them pass by default. Problems arise from own rules: country blocks (Googlebot comes mostly from the US), rate limits per IP, rules against "bots" in the user agent, protection of API paths that rendering needs.

### How hacked sites appear in search

| Pattern | Evidence |
|---|---|
| Injected pages | Thousands of new URLs, foreign language, pharmaceutical or gambling terms in Search Console queries |
| Cloaking | Spam only for Googlebot, normal page for visitors |
| Conditional redirects | Only from search results, only on phones, only on the first visit |
| Injected links or scripts | Hidden links in the footer, unknown script hosts |
| Hijacked canonical | `rel=canonical` or `Link` header to a foreign domain |
| New Search Console owner | Unknown verification file or user |
| Open redirect abuse | `/redirect?url=https://spam.example` in logs and in the index |

## SEO implications

- A blocked crawler looks like a slow decline: nothing changes on the page, but Google stops updating.
- A hacked site can get a warning in results or a manual action. After cleaning, a review request is needed.
- Cloaking is a spam violation if content differs to manipulate rankings. Paywalled content, tabs and accordions are not cloaking. For mandatory age gates, Google itself recommends letting *verified* Googlebot requests through.
- Different HTML for bots due to an A/B test or cache is usually harmless, but needs an explanation.

## Common problems

| Problem | Code | Root causes to test |
|---|---|---|
| Pages without HTTPS | `http_page` | Old hosts, missing redirect |
| Mixed content | `mixed_content` | Hard-coded `http://` in posts, CSS or embeds |
| No HSTS header | `hsts_missing` | Low priority. Introduce in steps |
| Answers differ per user agent | `user_agent_difference` | Bot rule, cache variant, cloaking after a hack |
| Crawler receives a challenge | 403 or 429 in logs, "Couldn't fetch" | Own firewall rule |
| Spam URLs in the index | Search Console | Hack, open redirect, internal search with foreign text |

## Diagnostic method

### Is a crawler being blocked?

1. **Google's evidence first:** live test in URL Inspection, and Crawl Stats by response.
2. **Your own evidence:** verified crawler requests with 403 or 429 in the log or in the firewall's event list.
3. **Compare user agents**, and interpret with care.
   ```
   scripts/rendering/compare_user_agents.py --url https://example.com/
   ```
   A *pretend* Googlebot from your computer may be blocked on purpose. That is good protection, not a fault. Only blocked *verified* requests prove a problem.
4. **Find the rule:** event list of the CDN or firewall with time and path. Name the rule in the finding.

### Is the site hacked?

1. Security issues and Manual actions in Search Console. Users and verification methods.
2. `site:example.com` together with typical spam words, and unknown queries in the Performance report.
3. Compare the page as a visitor, with a search referrer, on a phone, and as rendered in URL Inspection.
4. New files, changed `.htaccess`, unknown administrators, scheduled tasks. That is work for a security specialist with server access.
5. **Do not visit or download suspicious files yourself.** Collect URLs and headers only.

If the suspicion holds, stop the SEO work, inform the owner, and recommend a professional clean-up. Deleting visible spam pages without closing the entry point brings them back.

## Tools

| Tool | Use |
|---|---|
| `check_host_variants.py` | HTTPS redirect, certificate, HSTS |
| `run_audit.py` | Mixed content, http pages, HSTS |
| `compare_user_agents.py` | Differences between browser and crawler names |
| `verify_bots.py`, `analyze_logs.py` | Verified crawlers and their status codes |
| Search Console: Security issues, Manual actions | Google's findings |
| Firewall and CDN event lists | The rule that blocked a request |

## Implementation

**Exception for search crawlers.** Use the "verified bots" function of the CDN or firewall. Without one, maintain an allowlist from the published IP ranges, updated automatically, limited to public paths and `GET`/`HEAD`. Never a rule that says "user agent contains Googlebot".

**Introduce HSTS in steps**, after all hosts work with https:

```nginx
# Week 1: five minutes. Then a day, a month, a year. Raise only if nothing breaks.
add_header Strict-Transport-Security "max-age=300" always;
```

Add `includeSubDomains` only when every subdomain, internal ones too, has a valid certificate. `preload` is practically permanent. Do not recommend it for SEO.

**Find mixed content** and correct the source. As a safety net, browsers can upgrade the requests:

```http
Content-Security-Policy: upgrade-insecure-requests
```

**Close an open redirect:** accept only relative targets or a fixed list of hosts, and return 400 for everything else. Until then, robots.txt can stop the crawling of the pattern. That does not close the hole.

**After a hack:** clean and close first, then return 404 or 410 for the injected URLs, submit the review request, check owners in Search Console, change credentials.

## Validation

- Live test shows the page, Crawl Stats show no 403 or 429 for the section, verified requests return 200.
- An unverified "Googlebot" is still treated like any other visitor.
- `check_host_variants.py` without failed checks, browser console without mixed content warnings.
- After a hack: security report empty, injected URLs return 404, no new ones appear for four weeks.

## Troubleshooting

| Observation | Likely cause | Check |
|---|---|---|
| Live test fails, browser works | Bot rule, country block | Firewall event list at the time of the test |
| Works sometimes | Rate limit by IP or time | Log by minute |
| Script reports 403, Google is fine | Firewall blocks unknown programs | Nothing to repair for Google. Ask for access for the audit |
| "Not secure" in spite of a certificate | Mixed content or incomplete chain | Browser console, `curl -v` |
| Redirect loop after activating HTTPS | Protocol lost at the proxy | [troubleshooting/redirect-loops.md](troubleshooting/redirect-loops.md) |

## Prevention

- Include "verified crawlers get 200 on public pages" in the test plan for firewall changes.
- Certificate expiry, unknown Search Console owners and new spam queries belong into monitoring.
- Updates, few plugins, two-factor login and tested backups prevent most hacks.

Sources: [sources.md](sources.md), section "Security and spam".
