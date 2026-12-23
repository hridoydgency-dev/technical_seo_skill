# Log file analysis

Read this when access logs or CDN logs are available, when crawl budget is in question, or when a claim about Googlebot needs proof.

## Contents

- [Concept](#concept)
- [How it works](#how-it-works): what a log holds, verifying crawlers, measures
- [SEO implications](#seo-implications)
- [Common problems](#common-problems)
- [Diagnostic method](#diagnostic-method): combine logs, crawl and Search Console
- [Tools](#tools)
- [Implementation](#implementation): obtaining usable logs
- [Validation](#validation)
- [Troubleshooting](#troubleshooting)
- [Prevention](#prevention)

## Concept

A crawl shows what *could* be visited. Search Console shows what Google *reports*. Only the log shows what *was* requested, when, by whom and with which answer. It is the only source that can prove statements such as "Googlebot does not visit this section" or "Googlebot gets 503 at night".

**Never call a request "Googlebot" because of its user agent.** Anyone can send that name, and many scrapers do. Requests count as Googlebot only after the IP has been verified. Until then, write "claims to be Googlebot".

## How it works

### What a log line holds

```
66.249.66.1 - - [18/Dec/2026:06:25:14 +0000] "GET /boots/hiking/?page=2 HTTP/1.1" 200 18342 "-" "Mozilla/5.0 (Linux; Android 6.0.1; Nexus 5X Build/MMB29P) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/W.X.Y.Z Mobile Safari/537.36 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"
```

Needed fields: time with zone, IP of the *visitor*, method, path with parameters, status, user agent. Useful: host, protocol, response time, bytes, cache status.

**Behind a CDN or load balancer** the IP column holds the proxy unless the server restores the original address. Then no crawler can be verified. And requests that the CDN answers from its cache never reach the server log. In that case CDN logs are the complete source.

### Verifying a crawler

| Method | How | When |
|---|---|---|
| Published IP ranges | Compare with the JSON files of the operator | Large logs, fast |
| Reverse and forward DNS | IP → host name → check the domain → back to the same IP | Few addresses, or operators without a list |

| Operator | Reverse DNS domain | IP list |
|---|---|---|
| Google, common crawlers | `googlebot.com` (`crawl-…`, `geo-crawl-….geo.googlebot.com`) | `common-crawlers.json` |
| Google, special cases (AdsBot) | `google.com` (`rate-limited-proxy-…`) | `special-crawlers.json` |
| Google, fetches started by users | `google.com` (`google-proxy-…`), `gae.googleusercontent.com` | `user-triggered-*.json` |
| Bing | `search.msn.com` | |
| Apple | `applebot.apple.com` | Yes |
| OpenAI, Anthropic, Perplexity | None documented | Yes |

Both DNS directions are required. Anyone can give their own IP a host name that contains `googlebot.com`. Only the way back proves it.

```
scripts/logs/verify_bots.py --ip 66.249.66.1 --agent "Mozilla/5.0 (compatible; Googlebot/2.1)"
```

### Measures

| Measure | Question | Comparison |
|---|---|---|
| Requests per day | Does Google visit more or less? | Previous weeks, releases |
| Requests per kind (page, parameter, image, script) | Where does the effort go? | Share of pages that matter |
| Unique URLs | How much new ground is covered? | Number of indexable pages |
| Interval between visits | How current is Google's copy? | How often the page changes |
| Status codes | What does Google get? | Own crawl at the same time |
| Response time | How well does the server cope? | Peaks, crawl rate |
| Never requested | Which important pages are missing? | List of important pages |

Rendering causes requests for scripts, styles and API endpoints. They are part of the work and not waste.

## SEO implications

- On small sites, a few hundred requests per day are normal and logs seldom change a decision. Their value grows with size and frequency of change.
- A low crawl frequency for a page that never changes is not a problem.
- "Crawl waste" matters when important pages wait at the same time. Show both, not only the share.
- More crawling does not produce better rankings.

## Common problems

| Problem | Code | Root causes to test |
|---|---|---|
| Verified crawler receives 5xx or 429 | `log_server_errors` | Capacity, deployments, rate limits, one slow template |
| Large share of requests for parameters | `log_crawl_waste` | Facets, tracking links, calendar |
| Important pages without a visit | `log_important_not_crawled` | No links, depth, new pages, blocked |
| Many redirects | High share of 3xx | Old links in templates and sitemaps |
| Many 404 | High share of 4xx | Broken links, or noise from old addresses |
| Fake crawlers | Claims fail verification | Scrapers. Handle at the firewall, not with robots.txt |

## Diagnostic method

1. **Check the data.** Which period, which hosts, sampled or complete, real visitor IPs, time zone? At least 14 days, better 30. A short period supports only provisional statements.
2. **Parse and verify.**
   ```
   scripts/logs/analyze_logs.py access.log.1.gz access.log --site https://example.com --dns
   scripts/logs/analyze_logs.py access.log --site https://example.com --fetch-ranges
   ```
3. **Overview:** requests per crawler, per day, per status. Look for steps, not for noise.
4. **Segment** by directory, template and parameter kind.
   ```
   scripts/logs/analyze_logs.py access.log --site https://example.com --view directories
   scripts/logs/analyze_logs.py access.log --site https://example.com --view kinds
   ```
5. **Combine with the crawl.**
   ```
   scripts/logs/analyze_logs.py access.log --site https://example.com --crawl crawl --important important.csv
   ```

   | Crawl | Verified Googlebot | Reading |
   |---|---|---|
   | Linked, indexable | Visited | Normal |
   | Linked, indexable | Not visited | Low priority: check depth, links and the period of the log |
   | Not found | Visited | Orphan, old URL or parameter from outside |
   | Redirect or error | Visited often | Old links, sitemap |
   | noindex or canonicalized | Visited very often | Many links to pages without a purpose in search |

6. **Combine with Search Console.** Crawl Stats must show the same trend as the log. If Google reports errors that the log does not contain, the request ended earlier, at the CDN or firewall.
7. **Combine with events:** releases, sitemap changes, outages, campaigns.
8. **Conclude only what the data carries.** State period, number of verified requests and share of unverified ones in each finding.

## Tools

| Tool | Use |
|---|---|
| `analyze_logs.py` | Apache, Nginx, IIS, CloudFront, JSON lines (Cloudflare, Google Cloud), compressed files |
| `verify_bots.py` | Single addresses or lists |
| Crawl Stats | Google's view, without IPs, 90 days |
| CDN analytics | Trends and blocked requests, often sampled |
| Screaming Frog Log File Analyser, JetOctopus, Oncrawl | Paid alternatives with an interface |

Log files contain IP addresses of visitors, which are personal data in many countries. Filter for crawlers before you pass files on, keep them only as long as needed, and do not upload them to outside services without permission.

## Implementation

Nginx with real visitor IP behind a CDN and response times:

```nginx
# Trust the header only from the CDN's own addresses (see the CDN's list)
set_real_ip_from 203.0.113.0/24;
real_ip_header   X-Forwarded-For;

log_format seo '$remote_addr - - [$time_local] "$request" $status $body_bytes_sent '
               '"$http_referer" "$http_user_agent" "$host" $request_time';
access_log /var/log/nginx/access.log seo;
```

Request to a hosting provider or developer, ready to send:

> Please provide the raw access logs for www.example.com for the last 30 days, uncompressed or .gz. Needed fields: time with time zone, visitor IP (not the load balancer), method, host, full path with parameters, status code, user agent, response time. If a CDN is in front of the server, please send the CDN logs, because the server does not see requests answered from the cache. A file that contains only lines with "bot" in the user agent is sufficient and avoids personal data.

## Validation

- After a fix, compare periods of the same length and the same weekdays.
- Blocked patterns: requests drop within one to two days, since robots.txt is read again within 24 hours.
- Capacity fixes: share of 5xx for verified crawlers near zero, then a slowly rising number of requests.
- New links to important pages: first visits within days to weeks.

## Troubleshooting

| Observation | Likely cause | Check |
|---|---|---|
| No verified Googlebot at all | IP column shows the proxy, or the CDN answers | Number of different IPs, CDN logs |
| Verification fails for all | DNS blocked in your network | `--fetch-ranges` instead of `--dns` |
| Half of the lines cannot be read | Own log format | Rejected lines in the report, adapt the format or export JSON |
| Paths without host mix several sites | Common log for several hosts | `--host`, or add the host to the format |
| Log and Crawl Stats disagree | Time zone, other hosts of the domain, resources | Same period, same host, include resources |

## Prevention

- Rotate logs so that at least 30 days remain, within the limits of data protection.
- Automate a weekly summary: verified requests per day, share of 5xx, share of parameters, important pages without a visit.
- Alert when verified Googlebot requests get more than one percent 5xx on a day.

Sources: [sources.md](sources.md), sections "Crawling, Googlebot and crawl budget" and "AI search and AI crawlers".
