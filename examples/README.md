# Examples

Everything here concerns an invented shop on `shop.example.com`. Values are made up, formats are real. Do not quote these numbers as measurements.

## Contents

- [Worked example: an audit from start to finish](#worked-example-an-audit-from-start-to-finish)
- [What the example teaches](#what-the-example-teaches)
- [Try it without a network](#try-it-without-a-network)
- [Sample data for single scripts](#sample-data-for-single-scripts)

## Worked example: an audit from start to finish

[sample-audit/](sample-audit/) was produced by the scripts of this package, not written by hand. `tests/make_samples.py` holds the shop and rebuilds the folder. A test compares both, so the example cannot drift from the code.

| Step | File | Produced by |
|---|---|---|
| 1. Crawl and checks, 1 December | `before/` (crawl, inventory, findings) | `run_audit.py` |
| 2. Investigation: what causes the issues? | [causes.json](sample-audit/causes.json) | The analyst, after looking at templates and staging |
| 3. Findings with confirmed causes | `final.json`, [issue-register.csv](sample-audit/issue-register.csv) | `score_issues.py` |
| 4. Reports | [executive-summary.md](sample-audit/executive-summary.md), [report.md](sample-audit/report.md), [developer-tickets.md](sample-audit/developer-tickets.md) | `generate_report.py` |
| 5. Crawl after the release, 22 December | `after/` | `run_audit.py` |
| 6. Comparison | [changes.csv](sample-audit/changes.csv) | `compare_crawls.py` |
| 7. Did it work? | [validation.md](sample-audit/validation.md), [monthly.md](sample-audit/monthly.md) | `generate_report.py` |

The commands, in this order:

```
scripts/run_audit.py --url https://shop.example.com --out-dir before --important important-pages.csv --performance gsc-performance-pages.csv
scripts/reporting/score_issues.py --findings before/findings.json --update causes.json --save final.json --register issue-register.csv
scripts/reporting/generate_report.py --findings final.json --type executive --out executive-summary.md
scripts/reporting/generate_report.py --findings final.json --type developer --min-priority medium --out developer-tickets.md
scripts/run_audit.py --url https://shop.example.com --out-dir after --important important-pages.csv --performance gsc-performance-pages.csv
scripts/reporting/compare_crawls.py --before before --after after --out changes.csv
scripts/reporting/generate_report.py --findings after/findings.json --previous final.json --type validation --changes changes.csv --out validation.md
```

## What the example teaches

1. **Seventeen issue types, far fewer causes.** The shared canonical, the differing content behind it and the sitemap conflict all come from one line in the product template.
2. **The cause is proven, not guessed.** `causes.json` states how it was confirmed. Until then the report says "hypotheses to test".
3. **Priority is not a list of warnings.** Eleven pages without a description end up last. Six products that hand their place in search to a category page come first.
4. **A release can repair one thing and break another.** The canonicals are fixed. The same release put `noindex` on all three guides, and the comparison reports it as a regression.
5. **A vanished warning is not always a success.** One guide had no internal link. That warning is gone only because the guide is now excluded from search. The report says so instead of calling it passed.
6. **Limits are part of the result.** Without Search Console, field data and logs the report does not say how many pages Google has indexed.

## Try it without a network

These commands read the crawl data in the example:

```
scripts/indexability/classify_indexability.py --crawl examples/sample-audit/before --by-directory
scripts/canonical/check_canonicals.py --crawl examples/sample-audit/before
scripts/metadata/find_duplicates.py --crawl examples/sample-audit/before --field content
scripts/urls/detect_parameters.py --crawl examples/sample-audit/before
scripts/reporting/compare_crawls.py --before examples/sample-audit/before --after examples/sample-audit/after --changes regression
```

## Sample data for single scripts

The files in [data/](data/) show the formats the scripts read. The automated tests use them too.

| File | Format | Read by |
|---|---|---|
| `access.log` | Web server log, combined format | `logs/analyze_logs.py` |
| `googlebot-ranges.json` | Published IP ranges | `logs/analyze_logs.py --ranges`, `logs/verify_bots.py --ranges` |
| `app-raw.html`, `app-rendered.html` | Same page before and after JavaScript | `rendering/compare_rendered.py --raw-file --rendered-file` |
| `product.html` | Product page with faulty markup | `structured-data/validate_structured_data.py --html` |
| `psi-response.json` | PageSpeed Insights API | `performance/psi_report.py --input` |
| `crux-response.json`, `crux-history-response.json` | Chrome UX Report API | `performance/crux_report.py --input` |
| `gsc-indexed.csv`, `gsc-crawled-not-indexed.csv` | Page indexing exports from Search Console | `gsc/compare_crawl_gsc.py` |
| `gsc-performance-pages.csv` | Performance export, Pages tab | `run_audit.py --performance`, `gsc/compare_crawl_gsc.py --performance` |
| `url-inspection-response.json` | URL Inspection API | Tests of `gsc/inspect_urls.py` |
| `ga4-landing-pages.csv` | Landing page report from Google Analytics | `links/find_orphans.py --landing-pages` |
| `important-pages.csv` | URL and importance from 1 to 5 | `--important` in all scripts that rank issues |
| `redirect-map.csv` | Old and new URL, with typical mistakes | `redirects/validate_redirect_map.py --map` |
| `schema-product.json`, `schema-site.json` | Facts for one product, and for a home page with company, website and page | `structured-data/generate_jsonld.py --data` |
| `schema-products.csv` | Facts for several products. The third price is unclear on purpose | `structured-data/generate_jsonld.py --data` |
| `urls.txt` | One URL per line | `--url-file` in all scripts |
