# Unexpected Googlebot crawling behavior

Issue codes: `robots_unreachable`, `gsc_reason_outdated`, `user_agent_difference`. Background: [log-file-analysis.md](../log-file-analysis.md), [search-engine-fundamentals.md](../search-engine-fundamentals.md).

## Contents

[Definition](#definition) · [Common symptoms](#common-symptoms) · [Potential root causes](#potential-root-causes) · [Data required](#data-required) · [Diagnostic steps](#diagnostic-steps) · [Tools](#tools) · [Evidence to collect](#evidence-to-collect) · [Confirming the root cause](#confirming-the-root-cause) · [Recommended solution](#recommended-solution) · [Developer implementation](#developer-implementation) · [Validation procedure](#validation-procedure) · [Potential risks](#potential-risks) · [Rollback procedure](#rollback-procedure) · [Prevention strategy](#prevention-strategy)

## Definition

Googlebot crawls much more, much less, or other URLs than expected, or Search Console shows a state that does not match the live page. Before any interpretation it must be proved that the requests come from Google.

## Common symptoms

- Crawl requests per day double or collapse.
- "Googlebot" requests odd addresses or many URLs per second.
- URL Inspection shows an old status or old content.
- Google ignores a new rule in robots.txt.

## Potential root causes

| Observation | Hypotheses | Test that decides |
|---|---|---|
| Many requests | Fake Googlebot, new URLs, trap, move, opened robots.txt | IP verification, URL types |
| Few requests | Slow or failing host, robots.txt unreachable, fewer URLs, blocked by firewall | Crawl Stats, host status |
| Zero requests | robots.txt 5xx, DNS, block by IP | robots.txt report |
| Unknown URLs | External links, old addresses, JavaScript strings, forms with GET | Referring page in URL Inspection |
| Old state in the report | No crawl since the change | Last crawl date |
| Rule not effective | Cache of up to 24 hours, other group, other host | robots.txt report, parser |
| Different content for Googlebot | Bot rule, cache variant, test, hack | Comparison of user agents, live test |
| Many script and API requests | Rendering | File types |

## Data required

Access or CDN logs of at least 14 days, Crawl Stats, robots.txt history, firewall events, release calendar.

## Diagnostic steps

1. Verify the requests.
   ```
   scripts/logs/analyze_logs.py access.log --site https://example.com --dns --view crawlers
   ```
   Unverified requests are a matter for security, not for SEO.
2. Check robots.txt from outside, several times.
   ```
   scripts/robots/parse_robots.py --site https://example.com
   ```
3. Read Crawl Stats: requests, response time, host status, purpose (discovery or refresh), Googlebot type.
4. Break down verified requests by URL type and day, and set releases beside them.
   ```
   scripts/logs/analyze_logs.py access.log --site https://example.com --fetch-ranges --view days
   ```
5. For outdated states: last crawl date against the date of the change.
   ```
   scripts/gsc/compare_crawl_gsc.py --crawl crawl --not-indexed "Not found (404)=404.csv" --inspection inspection.json
   ```
6. For different content: compare agents, then the live test. A blocked imitation proves nothing.
   ```
   scripts/rendering/compare_user_agents.py --url https://example.com/
   ```

## Tools

`analyze_logs.py`, `verify_bots.py`, `parse_robots.py`, `compare_user_agents.py`, Crawl Stats, robots.txt report, URL Inspection.

## Evidence to collect

Share of verified requests, curve per day, breakdown by type, response times, status of robots.txt over time, last crawl dates.

## Confirming the root cause

Date of an event matches the change in the *verified* requests, and the mechanism is documented by Google (host health, robots.txt, new URLs). Otherwise write: "cause unknown, observed facts are…". Do not invent reasons for Googlebot's behaviour.

## Recommended solution

| Cause | Solution |
|---|---|
| Fake Googlebot | Rate limit or block by verified identity in the firewall |
| Trap or many new URLs | [crawl-traps.md](crawl-traps.md) |
| Host problems | [server-errors-5xx.md](server-errors-5xx.md) |
| robots.txt unreachable | Serve it statically, exclude it from maintenance mode and firewall |
| Too much load from genuine Googlebot | 503 or 429 for hours, then capacity or fewer URLs |
| Outdated state | Request indexing for a few URLs, otherwise wait |
| Bot rule | Exception for verified crawlers |

## Developer implementation

Serve robots.txt as a static file, independent of application and database:

```nginx
location = /robots.txt {
    root /var/www/static;
    default_type text/plain;
    access_log off;
}
```

First save the current content of robots.txt in that folder, or crawlers get a 404 and every rule is gone. Leave `access_log` on while you investigate.

## Validation procedure

1. robots.txt answers 200 at any time, also during deployments.
2. Verified requests per day return to the usual level within one to three weeks.
3. Host status in Crawl Stats without problems.

## Potential risks

Blocking by user agent also hits genuine crawlers. 429 or 503 over days removes pages from the index.

## Rollback procedure

Take back firewall and limit rules at once if verified requests fail. Document each rule with date and owner.

## Prevention strategy

Weekly summary from verified logs. Alerts for robots.txt that is not 200, for 5xx, and for a change of verified requests by more than half.
