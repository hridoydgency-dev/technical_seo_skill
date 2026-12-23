# Command line, headers, DNS, logs and CDN dashboards

Read this for quick checks of single URLs, for proving what a server answered, or when access logs and CDN data are available.

## Contents

- [curl](#curl)
- [wget](#wget)
- [HTTP header inspection](#http-header-inspection)
- [DNS utilities](#dns-utilities)
- [Server access logs](#server-access-logs)
- [CDN dashboards](#cdn-dashboards)

All commands only read. On Windows write `curl.exe`, because `curl` is a different command in older PowerShell versions, and `-o NUL` instead of `-o /dev/null`.

## curl

**Purpose.** Shows exactly what a server answers, without a browser in between.

**Best for.** Status, redirects, headers, differences between user agents, testing a new server before the DNS change.

**Key features.** Any header and method, redirect tracing, timing, `--resolve` for another server, saving the answer.

**Data.** Status line, headers, raw HTML, timings.

**Limits.** No JavaScript. One location. Some firewalls treat curl differently from a browser, so test with a browser user agent as well.

**Access.** Installed on macOS, Linux and Windows 10 or later.

**Workflow.**

```bash
# Headers of every hop
curl -sSIL https://example.com/old-page

# Status, target and time to first byte. GET, because some servers answer HEAD differently
curl -sS -o /dev/null -w '%{http_code} %{redirect_url} %{time_starttransfer}s\n' https://example.com/old-page

# The answer for a smartphone crawler name (this imitates the name only, not Google's address)
curl -sSL -A "Mozilla/5.0 (Linux; Android 6.0.1; Nexus 5X Build/MMB29P) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)" https://example.com/ -o page.html

# Canonical and robots in the raw HTML
curl -sSL https://example.com/ | grep -Eio '<link[^>]+canonical[^>]*>|<meta[^>]+robots[^>]*>'

# New server before the DNS change
curl -sSI --resolve www.example.com:443:203.0.113.10 https://www.example.com/

# Does the server support conditional requests? 304 is right
curl -sS -o /dev/null -w '%{http_code}\n' -H 'If-Modified-Since: Tue, 01 Dec 2026 00:00:00 GMT' https://example.com/
```

**Export.** Redirect the output to a file, with date and command as evidence.

**Automation.** Shell loops for a few URLs. For lists use `scripts/redirects/check_status.py` and `scripts/redirects/trace_redirects.py`, which detect loops, wait between requests and report failures.

## wget

**Purpose.** Downloads pages and whole directories.

**Best for.** Saving a state before a change, checking many links without own scripts.

**Key features.** Recursive download, `--spider` (checks without saving), respects robots.txt in recursive mode, waits between requests.

**Data.** Files, headers with `--server-response`, a log with broken links.

**Limits.** No JavaScript. A recursive download can load a server heavily and fill a disk: always set level, wait time and domain.

**Access.** Included in most Linux systems, installable elsewhere.

**Workflow.**

```bash
# Broken links on one level, two seconds between requests
wget --spider --recursive --level=2 --wait=2 --no-verbose --output-file=links.log https://example.com/

# Copy of one page with everything it needs, as evidence before a release
wget --page-requisites --convert-links --no-parent --directory-prefix=snapshot https://example.com/important-page
```

**Export.** Files and log.

**Automation.** Cron. For audits prefer `crawl_site.py`: it records canonical, robots, links and indexability in one step.

## HTTP header inspection

**Purpose.** Finds instructions that are not visible in the HTML.

**Best for.** Unexplained noindex, canonical for PDF files, caching problems, wrong content types, security headers.

**Key features.** The headers in this table decide about crawling, indexing and speed:

| Header | Check |
|---|---|
| `x-robots-tag` | `noindex` set by the server, the CDN or a staging rule that went live |
| `link` | `rel="canonical"` or hreflang in the header, possibly against the HTML |
| `location` | Target of the redirect, one hop, absolute, https |
| `retry-after` | Present with 503 and 429 |
| `cache-control`, `age`, `etag`, `last-modified` | Are pages cached, and does a conditional request return 304? |
| `vary` | `User-Agent` if the server sends different HTML per device |
| `content-type` | `text/html; charset=utf-8`, sitemap as XML |
| `content-encoding` | `br` or `gzip` |
| `strict-transport-security` | HTTPS enforced |

**Data.** Headers per hop. The kept headers of every crawled page are in `pages.jsonl`.

**Limits.** Headers can differ by user agent, cookie, location and cache state. Test two or three times, also without cache.

**Access.** None.

**Workflow.**
1. `curl -sSIL URL`, then the same with GET, because HEAD can be answered differently.
2. Compare with another user agent: `scripts/rendering/compare_user_agents.py --url https://example.com/`
3. Unexpected header: find out who sets it. Ask the origin directly (`--resolve`) and compare it with the answer through the CDN.

**Export.** Text; `crawl_site.py` stores headers for the whole crawl.

**Automation.** `classify_indexability.py --expect-indexable` stops a release when a key page gets a noindex, in HTML or header.

## DNS utilities

**Purpose.** Show where a name points and who answers.

**Best for.** Migrations, unreachable hosts, verifying crawlers, forgotten subdomains.

**Key features.** `nslookup` (everywhere), `dig` (Linux, macOS), `Resolve-DnsName` (PowerShell).

**Data.** Addresses, aliases, name servers, time to live, names for addresses.

**Limits.** Answers come from a cache: ask the responsible name server directly. Different locations can get different answers.

**Access.** None for reading. Changes only by the domain's administrator, after approval.

**Workflow.**

```bash
dig +short www.example.com A
dig +noall +answer www.example.com        # with time to live: lower it a week before a move
dig @ns1.example.com www.example.com A    # ask the responsible server
nslookup 66.249.66.1                      # name of an address: crawl-….googlebot.com
nslookup crawl-66-249-66-1.googlebot.com  # must lead back to the same address
```

A crawler is verified only if both directions match. `verify_bots.py --ip 66.249.66.1 --dns` does both steps, for lists as well.

**Export.** Text.

**Automation.** `verify_bots.py --csv`, and `check_host_variants.py` for protocol and www variants.

## Server access logs

**Purpose.** The only complete record of which crawler requested which URL.

**Best for.** Crawl budget, pages Googlebot never visits, errors only bots get, false bots, checks after a migration.

**Key features.** Every request with time, address, URL, status, size and user agent.

**Data.** See [log-file-analysis.md](../references/log-file-analysis.md) for formats, minimum periods and interpretation.

**Limits.** Requests answered by a CDN cache are missing in the origin's logs. IP addresses are personal data in many countries: shorten or delete them when they are no longer needed. User agents are claims until verified.

**Access.** Hosting panel, server or CDN log delivery. Ask for two to four weeks, as `.gz` files.

**Workflow.**

```
scripts/logs/analyze_logs.py access.log access.log.1.gz --site https://example.com --fetch-ranges
scripts/logs/analyze_logs.py access.log --site https://example.com --view errors --fetch-ranges
```

**Export.** CSV or JSON from the script.

**Automation.** Rotate and process daily; store totals instead of raw lines.

## CDN dashboards

**Purpose.** Show and control traffic before it reaches the server: Cloudflare, Fastly, Akamai, CloudFront and others.

**Best for.** Blocked crawlers, cache hit rate, sudden 5xx, redirect rules nobody remembers.

**Key features.** Traffic by status, country and bot; firewall events; cache state; redirect and header rules; bot management. Cloudflare's AI Crawl Control lists visits of AI services and their compliance with robots.txt.

**Data.** Aggregated, often sampled, for days to weeks depending on the plan. Complete logs usually need a paid plan.

**Limits.** "Bot" categories are the vendor's. A challenge page answers with 403 or 503 and can hit real crawlers. Rules at the CDN work before robots.txt, redirects and headers of the origin.

**Access.** Ask for a read-only role. Never ask for the password.

**Workflow.**
1. Firewall events: filter for verified bots with action block or challenge.
2. List all rules for redirects, headers and caching. Compare them with the rules of the origin: two places, one owner.
3. Cache hit rate for HTML and static files. HTML with `cache-control: private` is not cached.
4. Status 5xx: does the CDN or the origin create them?

**Export.** CSV or log delivery to storage, depending on the plan.

**Automation.** API and log delivery; `analyze_logs.py` reads Cloudflare JSON lines and CloudFront logs.

**Never** recommend switching off a firewall to make crawling easier. Allow *verified* crawlers by the vendor's verified-bot category, published address ranges or DNS, never by user agent alone.
