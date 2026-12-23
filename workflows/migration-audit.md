# Workflow: site migration

Read this to plan, check or repair a change of domain, URLs, CMS, design, hosting or protocol. Background and risks per type: [migrations.md](../references/migrations.md).

## Contents

- [Checklist](#checklist)
- [Decide which phase you are in](#decide-which-phase-you-are-in)
- [Phase A: Baseline](#phase-a-baseline)
- [Phase B: Mapping and rules](#phase-b-mapping-and-rules)
- [Phase C: Test on staging](#phase-c-test-on-staging)
- [Phase D: Launch](#phase-d-launch)
- [Phase E: Monitoring](#phase-e-monitoring)
- [Deliverables](#deliverables)

## Checklist

```
- [ ] 1  Scope: what changes, what stays, who decides, date
- [ ] 2  Old URLs from crawl, sitemaps, Search Console, analytics, logs, backlinks
- [ ] 3  Baseline saved: crawl, clicks per page, rankings, field data
- [ ] 4  Every valuable old URL mapped to its closest equivalent
- [ ] 5  Map validated offline
- [ ] 6  Redirect rules implemented on staging
- [ ] 7  New site audited on staging and compared with the old one
- [ ] 8  Metadata, canonical, hreflang, structured data and internal links checked
- [ ] 9  robots.txt and noindex of the new site ready for launch
- [ ] 10 Go or no-go decision, rollback plan
- [ ] 11 Launch checks within the first hour
- [ ] 12 Monitoring for at least 8 weeks
```

## Decide which phase you are in

| Situation | Start |
|---|---|
| Planning, more than two weeks ahead | Phase A |
| Staging exists, launch is near | Phase C, and check whether baseline and map exist |
| Launched today | Phase D |
| Launched, traffic falls | [migration-traffic-loss.md](../references/troubleshooting/migration-traffic-loss.md) |

If old site and baseline are gone: old URLs can still be recovered from Search Console (16 months of Performance data), old sitemaps, backlink tools, server logs and the Internet Archive.

## Phase A: Baseline

1. Write down type and scope. Several changes at once are riskier: recommend separating domain, structure and design if the schedule allows it.
2. Save the old state. Do this *before* anything changes.

   ```
   scripts/run_audit.py --url https://www.example.com --out-dir baseline --audit-type migration --max-pages 1000 --performance pages.csv
   scripts/sitemap/extract_sitemap.py --site https://www.example.com --out old-sitemap-urls.csv
   ```
3. Collect more old URLs: Performance pages, landing pages from analytics, linked URLs from the Links report, URLs from logs.

   ```
   scripts/logs/analyze_logs.py access.log --site https://www.example.com --view urls --out logged-urls.csv
   ```
4. Create the list of important pages with `url` and `importance` from clicks and conversions.
5. Export settings that disappear with the old system: redirects, disavow file, robots.txt, structured data, tags, titles.

## Phase B: Mapping and rules

1. Create the map from [redirect-mapping.csv](../templates/redirect-mapping.csv). One line per old URL, closest equivalent in content, empty target for "ends with 404 or 410".
2. Derive rules where the pattern is regular, keep individual lines for the rest.
3. Validate without requests: duplicates, chains, loops, mass redirects to the home page.

   ```
   scripts/redirects/validate_redirect_map.py --map redirect-map.csv --offline
   ```
4. Check completeness: which old URLs with clicks are missing in the map?
5. Existing redirects of earlier moves must point straight to the final target.

Rules for servers: [server-config.md](../references/implementation/server-config.md).

## Phase C: Test on staging

Staging needs a password, not only noindex. The script reads the login from an environment variable.

```
scripts/crawler/crawl_site.py --url https://staging.example.com --out-dir staging --basic-auth-env STAGING_LOGIN --max-pages 1000
scripts/redirects/validate_redirect_map.py --map redirect-map.csv --staging-host staging.example.com --basic-auth-env STAGING_LOGIN
scripts/reporting/compare_crawls.py --before baseline --after staging --map redirect-map.csv --fail-on high
```

Check besides: templates with JavaScript (`compare_rendered.py`), structured data (`validate_structured_data.py`), hreflang (`check_hreflang.py`), field for noindex and robots.txt *as they will be live*, forms and tracking.

**Go or no-go.** Recommend postponing if one of these is true: important old URLs without a target, new site blocks crawling after launch, main content needs JavaScript and did not before, no rollback plan, launch before the strongest season or a weekend without staff.

## Phase D: Launch

In this order, by the people responsible. Claude checks and does not switch anything itself without approval.

1. Redirects active, old host still answers with a valid certificate.
2. robots.txt and noindex of the new site open.
3. Test within the first hour:

   ```
   scripts/redirects/validate_redirect_map.py --map redirect-map.csv --fail-on high
   scripts/redirects/check_host_variants.py --site https://www.new-example.com
   scripts/indexability/classify_indexability.py --url-file key-pages.txt --expect-indexable
   ```
4. Submit new sitemaps, keep the old one available for some weeks.
5. Domain change: Change of Address in Search Console, after the redirects work.
6. Update links under your control: profiles, ads, newsletters, partners.

## Phase E: Monitoring

| When | What |
|---|---|
| Daily, week 1 | Errors in logs, map test for the top URLs, host status |
| Weekly, to week 8 | Clicks of old *and* new property together, per template. Indexed pages of both. Crawl comparison |
| After week 8 | Validation report, remaining 404 with clicks or links |
| At least 1 year | Redirects stay, old domain stays registered. Better permanently |

A fluctuation of a few weeks is normal, larger sites take longer. Intervene when a template loses clearly more than others.

## Deliverables

- Migration plan with risks, responsibilities and dates: [migration-checklist.md](../templates/migration-checklist.md)
- Validated redirect map
- Comparison old against new (`compare_crawls.py`)
- Go or no-go recommendation with evidence
- Launch protocol and validation report
