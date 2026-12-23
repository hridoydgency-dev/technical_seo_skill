# Traffic loss after a website migration

Issue codes: `redirect_map_failure`, `redirect_to_home`. Background: [migrations.md](../migrations.md).

## Contents

[Definition](#definition) · [Common symptoms](#common-symptoms) · [Potential root causes](#potential-root-causes) · [Data required](#data-required) · [Diagnostic steps](#diagnostic-steps) · [Tools](#tools) · [Evidence to collect](#evidence-to-collect) · [Confirming the root cause](#confirming-the-root-cause) · [Recommended solution](#recommended-solution) · [Developer implementation](#developer-implementation) · [Validation procedure](#validation-procedure) · [Potential risks](#potential-risks) · [Rollback procedure](#rollback-procedure) · [Prevention strategy](#prevention-strategy)

## Definition

After a change of domain, URLs, CMS or design, organic clicks fall more or longer than the normal fluctuation of a few weeks. Compare old and new property *together*. A single one always shows a loss.

## Common symptoms

- A sharp fall on the launch day, or a slope afterwards.
- Old URLs stay in results, or disappear without a replacement.
- Individual templates lose almost everything, others nothing.

## Potential root causes

| Hypothesis | Typical evidence | Test that decides |
|---|---|---|
| Redirects missing or wrong | Old URLs with clicks return 404, home page or chains | Map test |
| New site blocked | robots.txt, noindex, password, firewall | Audit of the new site |
| Canonical, links, hreflang point to old or staging host | Addresses in the source | Crawl |
| Content missing | Shorter texts, removed pages | Crawl comparison |
| Internal links missing | New navigation, depth | Crawl comparison |
| Content only after JavaScript | New framework | Raw against rendered |
| Slow or unstable | Crawl Stats, field data | Response times |
| Tracking | Search Console stable | Compare sources |
| Coincidence | Update, season, competitor | Untouched sites or sections |
| Normal processing | Few weeks, moving steadily | Indexed pages of both properties |

## Data required

Redirect map, old crawl or list of old URLs with clicks, access to both properties, new crawl, launch time, list of all changes made at the same time.

## Diagnostic steps

1. Add the clicks of both properties per day, and separate brand from other queries.
2. Test the old URLs with the most clicks.
   ```
   scripts/redirects/validate_redirect_map.py --map redirect-map.csv --fail-on high
   scripts/redirects/trace_redirects.py --url-file old-urls-with-clicks.csv
   ```
3. Audit the new site.
   ```
   scripts/run_audit.py --url https://www.new-example.com --out-dir audit-new --audit-type migration
   ```
4. Compare old and new, joined through the map.
   ```
   scripts/reporting/compare_crawls.py --before crawl-old --after audit-new --map redirect-map.csv
   ```
5. Calculate the loss per template. Where is it concentrated?
6. For the largest loser: compare old and new page (text, title, links, markup, speed), then the queries that disappeared.
7. Check Change of Address, sitemaps of both sides, Crawl Stats.

## Tools

`validate_redirect_map.py`, `trace_redirects.py`, `run_audit.py`, `compare_crawls.py`, Search Console (both properties).

## Evidence to collect

Clicks per template before and after, share of old URLs with correct redirects weighted by clicks, list of removed content, technical faults of the new site, timeline.

## Confirming the root cause

The affected group carries the fault, comparable groups without it do not lose. After several simultaneous changes this is often impossible to separate. Then name the most probable causes as strongly supported, not as confirmed.

## Recommended solution

| Cause | Solution, in this order |
|---|---|
| Block | Remove at once |
| Redirects | Close gaps by clicks and links, one hop, right target |
| Wrong addresses | Correct canonical, links, hreflang, sitemap |
| Content | Restore texts and pages from the backup |
| Links | Bring back important paths |
| JavaScript | Server rendering for affected templates |
| Speed | See [poor-core-web-vitals.md](poor-core-web-vitals.md) |
| Normal processing | Wait, monitor weekly, no further moves |

## Developer implementation

Rules for host, map and exceptions: [server-config.md](../implementation/server-config.md). Procedure with all checks: [migration-audit.md](../../workflows/migration-audit.md).

## Validation procedure

1. All old URLs with clicks reach an equivalent page in one hop.
2. New audit without critical and high findings.
3. Clicks of both properties per template weekly, for at least eight weeks.

## Potential risks

Another large change during processing extends the uncertainty. Returning to the old site weeks later is a second migration.

## Rollback procedure

Sensible only in the first days, with a complete backup of the old site and unchanged DNS access. Afterwards repair forwards.

## Prevention strategy

Baseline, complete map from several sources, test with real data on staging, one change at a time: [migration-checklist.md](../../templates/migration-checklist.md).
