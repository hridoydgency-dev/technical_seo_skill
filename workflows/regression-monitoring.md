# Workflow: regression monitoring

Read this for "compare the latest crawl with the previous one", for monthly reports, and to set up checks after releases.

## Checklist

```
- [ ] 1  Baseline crawl with fixed limits, stored by date
- [ ] 2  List of key pages with importance
- [ ] 3  New crawl with the same limits
- [ ] 4  Both crawls complete and comparable
- [ ] 5  Comparison run, regressions listed
- [ ] 6  Intended changes separated from unintended ones
- [ ] 7  Cause per regression: release, content, configuration
- [ ] 8  Search Console and field data for the same period
- [ ] 9  Monthly report
- [ ] 10 New baseline stored
```

## Compare two crawls

1. Use the same start URL, limits and user agent. Different limits create false "removed" pages.

   ```
   scripts/run_audit.py --url https://www.example.com --out-dir audits/2026-12 --max-pages 500 --important key-pages.csv
   ```

2. Compare.

   ```
   scripts/reporting/compare_crawls.py --before audits/2026-11 --after audits/2026-12 --changes regression --important key-pages.csv --format json --out regressions.json
   ```

   Reported as regression: status from 200 to error, indexable to not indexable, changed canonical, lost title, lost markup, lost hreflang, sharply less text, lost inlinks, pages that disappeared.

3. Check that both crawls were complete. The output warns if not. A page missing in an incomplete crawl is not evidence of removal: test it directly with `check_status.py`.

4. Ask what was changed on purpose. Release notes, repository history, CMS log. Then mark each regression as intended, unintended or unclear.

5. Find the shared cause. Fifty lost canonicals of one template are *one* change.

## Checks per release

Fast enough for a deployment pipeline. Exit code 1 stops it.

```
scripts/indexability/classify_indexability.py --url-file key-pages.txt --expect-indexable
scripts/robots/parse_robots.py --site https://www.example.com --test-file key-pages.txt --expect-allowed
scripts/redirects/check_host_variants.py --site https://www.example.com --fail-on high
scripts/structured-data/validate_structured_data.py --url-file key-pages.txt --fail-on high
```

| Exit code | Meaning |
|---|---|
| 0 | Nothing at or above the threshold |
| 1 | Threshold reached |
| 2 | Wrong input |
| 3 | Check could not run. Treat it as a failure, never as a pass |

## Rhythm

| Interval | Check |
|---|---|
| Daily | Home page and key pages: status, noindex, canonical. robots.txt unchanged |
| Per release | Checks above, comparison of staging and live |
| Weekly | Broken links, sitemap validation, server errors in logs |
| Monthly | Full crawl comparison, indexed pages per template, field data, report |
| Quarterly | Orphans, redirect chains, parameters, retired markup |

Schedule with the tools of the environment: cron, Windows Task Scheduler, GitHub Actions, or a scheduled task of Claude. Setting up a schedule is a change: propose it, and let the user approve it.

Example for cron, daily at 06:15. Adjust the paths:

```
15 6 * * * cd /srv/seo && python3 technical-seo-architect/scripts/indexability/classify_indexability.py --url-file key-pages.txt --expect-indexable --log-file check.log || mail -s "SEO check failed" seo@example.com < check.log
```

## Monthly report

```
scripts/reporting/compare_crawls.py --before audits/2026-11 --after audits/2026-12 --out changes.csv
scripts/reporting/generate_report.py --findings audits/2026-12/findings.json --previous audits/2026-11/findings.json --type monthly --changes changes.csv --performance-table cwv.csv --out monthly.md
```

Contents: new and solved issues, issues that grew or reached other pages, regressions, crawl and index trend, performance, next actions. Add from Search Console: clicks and impressions against the previous year, indexed pages per template. Separate facts from interpretation: "indexed product pages fell from 1,240 to 1,105 between 3 and 10 December" is a fact, "because of the new filter" is a hypothesis until tested.

## Avoid

- Alarms for everything. Three alarms a day are ignored after a week.
- Comparing a crawl with JavaScript to one without.
- Overwriting the baseline. Keep at least 13 months, for the comparison with the previous year.
