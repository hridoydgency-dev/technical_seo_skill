# Workflow: validate an implementation

Read this after a change went live or to staging: "is it fixed?", "review this implementation before deployment", "compare before and after".

## Checklist

```
- [ ] 1 Expected behaviour per ticket, in one testable sentence
- [ ] 2 Baseline from before the change
- [ ] 3 Direct test of the changed URLs
- [ ] 4 Same crawl as before, with the same limits
- [ ] 5 Comparison: solved, partly, not solved, new problems
- [ ] 6 Side effects on other templates
- [ ] 7 Report with result per issue
- [ ] 8 Date for the check in Search Console
```

## Before deployment: review of an implementation

1. Read the change: code, configuration, template. Which URLs does it touch? Which responses change (status, headers, head, links, text)?
2. Search for typical traps:

| Change | Look for |
|---|---|
| Redirect rule | Loops, chains, query strings, POST requests, order of rules, 301 cached in browsers |
| robots.txt | Important URLs, own group for a bot, scripts and styles |
| Canonical | One per page, absolute, final URL, page 2, parameters |
| noindex | Condition (sold out, empty, language), header *and* tag |
| Template | One H1, title, hreflang, markup, links as `<a href>` |
| JavaScript | Content in the server response, 404 status, metadata |
| Caching | Personal content, cart, vary by device or language, robots.txt |
| Security headers | Content Security Policy that blocks analytics or JSON-LD |

3. Test on staging and compare it with the live site:

   ```
   scripts/crawler/crawl_site.py --url https://staging.example.com --out-dir staging --basic-auth-env STAGING_LOGIN --max-pages 300
   scripts/crawler/crawl_site.py --url https://www.example.com --out-dir live --max-pages 300
   scripts/reporting/compare_crawls.py --before live --after staging --fail-on high
   ```

   If the hosts differ, the comparison pairs pages by path. If staging carries noindex on purpose, expect that difference on every page, and check separately that it disappears at launch.

4. Give a verdict: can be released, can be released with conditions, should not be released. With reasons.

## After deployment

1. **Direct test** of the affected URLs with the script named under "Validation" in the ticket. Bypass caches: test a URL nobody has requested recently, and check `Age` and cache headers.
2. **Same crawl again**, with exactly the limits of the baseline (they are in `crawl.json`).

   ```
   scripts/run_audit.py --url https://www.example.com --out-dir after --max-pages 200
   scripts/reporting/compare_crawls.py --before before --after after --out changes.csv
   ```
3. **Report.**

   ```
   scripts/reporting/generate_report.py --findings after/findings.json --previous before/findings.json --type validation --changes changes.csv --out validation.md
   ```

   | Result | Meaning |
   |---|---|
   | Passed | Issue no longer found, and the formerly affected URLs were visited again |
   | Passed where checked, Not seen again | Some or all of these URLs were not visited. No link leads there any more, which can be the fix, or the crawl did not reach them. Test them directly |
   | Pages now excluded from search | The pages carry noindex, are blocked or are gone, and the check covers indexable pages only. Settled if that was the plan, otherwise hidden and not fixed |
   | Not checked again | The later findings lack the data source, for example field data. Repeat that check |
   | Partly resolved, Not resolved, Worse | Fewer, equally many, or more URLs affected |
   | Original URLs fixed, others affected | The fix worked where it was requested. The same fault now shows on other URLs: look for a new cause |
   | Accepted earlier | The owner decided to live with it. Not part of this fix |
   | New issue | Was not there before. Side effect? |

   The report finds the later crawl by itself if it lies beside `findings.json`. Otherwise name it with `--crawl`.
4. **Side effects.** Look at the regressions in `changes.csv` for templates that were not part of the change.
5. **Search Console.** Start validation for the reason. Note date and count. Google needs days to weeks, and a passed technical test is not proof of indexing.

## Answer

Table per ticket: expected, observed, result, evidence. Then new problems. Then what cannot be judged yet (indexing, field data, clicks) with the date when it can. Structure: [validation-report.md](../templates/validation-report.md).
