# 5xx errors and failed connections

Issue codes: `server_error`, `network_error`, `log_server_errors`. Background: [http-status-redirects.md](../http-status-redirects.md), [log-file-analysis.md](../log-file-analysis.md).

## Contents

[Definition](#definition) · [Common symptoms](#common-symptoms) · [Potential root causes](#potential-root-causes) · [Data required](#data-required) · [Diagnostic steps](#diagnostic-steps) · [Tools](#tools) · [Evidence to collect](#evidence-to-collect) · [Confirming the root cause](#confirming-the-root-cause) · [Recommended solution](#recommended-solution) · [Developer implementation](#developer-implementation) · [Validation procedure](#validation-procedure) · [Potential risks](#potential-risks) · [Rollback procedure](#rollback-procedure) · [Prevention strategy](#prevention-strategy)

## Definition

The server, a gateway or the network fails to deliver a page. Google slows down crawling of the whole host, keeps indexed URLs for a while, and drops those that keep failing. DNS errors, timeouts and connection failures count the same.

## Common symptoms

- "Server error (5xx)" in the page indexing report, red host status in Crawl Stats.
- Crawl requests per day fall sharply.
- Errors at certain hours, on certain templates, or only under load.

## Potential root causes

| Hypothesis | Typical evidence | Test that decides |
|---|---|---|
| Application fault on one template | Always the same pages | Error log for the request |
| Overload | Rising response time before the errors, peaks | Load curve, worker limits |
| Backup, import, cron job | Same time every day | Timetable against log |
| Deployment | Short window per release | Release log |
| Crawlers cause the load | Many requests on uncached URLs | Log by agent, verified |
| Firewall or rate limit answers 429 or 503 | Only crawlers, only many requests | Event list |
| Upstream timeout (502, 504) | Slow API or database | Upstream time in the log |
| DNS or certificate | No status code at all | DNS records, expiry date |

## Data required

Access log or CDN log, error log of the application, Crawl Stats, timetable of jobs and releases.

## Diagnostic steps

1. Repeat the request several times at different hours.
   ```
   scripts/redirects/check_status.py --url-file failing.txt --retries 0
   ```
2. Measure the rate and pattern in the log: per day, hour, template, agent.
   ```
   scripts/logs/analyze_logs.py access.log --site https://example.com --view errors
   scripts/logs/analyze_logs.py access.log --site https://example.com --view days --fetch-ranges
   ```
3. Read the error log for the same minute and URL.
4. Compare the times with jobs, releases and traffic.
5. Determine the layer: does the origin answer correctly when the CDN does not?
6. Check limits: PHP workers, database connections, memory, timeouts of each layer.

## Tools

`analyze_logs.py`, `check_status.py`, Crawl Stats, monitoring of the host, APM tools if present.

## Evidence to collect

Error rate per hour and template, share of verified crawlers affected, error message for one request, response time before the errors, start of the problem.

## Confirming the root cause

The error log names exception or limit for the same request, or the errors stop when the suspected job is paused. "The server is weak" is not a root cause. "Twelve PHP workers are busy with uncached filter pages from 02:00" is one.

## Recommended solution

| Cause | Solution |
|---|---|
| Application fault | Repair the code, handle missing data |
| Overload | Page cache, faster queries, then more capacity |
| Jobs | Move, throttle, use a replica |
| Deployment | Release without interruption |
| Uncached crawler requests | Reduce the URLs, cache, block patterns by robots.txt |
| Rate limit hits verified crawlers | Exception for verified crawlers |
| Planned downtime | 503 with `Retry-After` for hours, robots.txt keeps answering 200 |

## Developer implementation

Maintenance switch for Nginx that leaves robots.txt alone. It belongs in the `server` block:

```nginx
error_page 503 @maintenance;
location = /robots.txt { try_files $uri =404; }
location / {
    if (-f /etc/nginx/maintenance.on) { return 503; }
    try_files $uri $uri/ /index.php?$args;
}
location @maintenance {
    add_header Retry-After 3600 always;
    root /var/www/maintenance;
    rewrite ^ /503.html break;
}
```

If PHP files are handled by their own `location`, the switch is needed there, too. The rule for robots.txt needs a real file: a CMS that generates robots.txt, such as WordPress, needs a saved copy first, or crawlers get a 404. Caching: [server-config.md](../implementation/server-config.md).

## Validation procedure

1. Error rate for visitors and verified crawlers near zero for at least two weeks, including the critical hours.
2. Host status in Crawl Stats turns green, requests per day recover slowly.
3. Load test on staging with the critical URLs, agreed with the host.

## Potential risks

Aggressive caching can show carts or prices of other visitors. Blocking crawlers to save load removes pages from search.

## Rollback procedure

Switch off the new cache or limit by configuration, not by deleting it. Keep the previous release ready.

## Prevention strategy

Alert on error rate and response time, not on single errors. Test jobs under load. Expiry alerts for certificate and domain.
