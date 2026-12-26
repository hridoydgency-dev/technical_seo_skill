# Usage guide

Requests, guidelines and commands for daily work. The skill must be installed first: [INSTALL.md](INSTALL.md).

## Contents

- [Requests in Claude Code](#requests-in-claude-code)
- [Guidelines](#guidelines)
- [Read the results](#read-the-results)
- [Generate schema markup](#generate-schema-markup)
- [Run the scripts yourself](#run-the-scripts-yourself)
- [Repeat an audit every month](#repeat-an-audit-every-month)
- [Guard a release](#guard-a-release)

## Requests in Claude Code

Open Claude Code in a separate folder for each website, because the results are saved there. Type `/technical-seo-architect` and what you need:

| Goal | Request |
|---|---|
| Complete audit | `/technical-seo-architect Perform a comprehensive technical SEO audit of https://example.com` |
| Quick look | `/technical-seo-architect Give me a quick technical check of https://example.com/shop/` |
| Pages not indexed | `/technical-seo-architect Investigate why the pages in urls.txt are not indexed in Google` |
| Canonical issues | `/technical-seo-architect Analyze the canonical issues in this Search Console export` |
| JavaScript | `/technical-seo-architect Compare the raw HTML and rendered DOM of https://example.com` |
| Loading speed | `/technical-seo-architect Audit the Core Web Vitals of these landing pages and write developer tickets` |
| Schema markup | `/technical-seo-architect Create Product and BreadcrumbList schema for https://example.com/shop/boot/` |
| WordPress | `/technical-seo-architect Perform an advanced WordPress technical SEO audit of https://example.com` |
| Move to a new domain | `/technical-seo-architect Prepare a migration plan from example.com to example.org` |
| Before a release | `/technical-seo-architect Review staging.example.com against www.example.com before deployment` |
| After a repair | `/technical-seo-architect Validate the fix: compare the crawls audit-before and audit-after` |
| Server logs | `/technical-seo-architect Show what Googlebot requests in access.log, and verify the bots` |

The request can also be a plain sentence without the name of the skill, such as "Half of our category pages disappeared from Google". Calling it by name is safer if other SEO skills are installed.

## Guidelines

**Before**

- Name the goal and the ten to twenty most important pages.
- Say what changed recently: release, theme, plugin, migration, new filters.
- Supply exports if you have them: the "Pages" tab of the performance report, one export per reason from "Page indexing", access logs of at least two weeks.
- Audit only websites you are responsible for or may examine.

**During**

- The default is 200 pages with two requests per second at most. Ask for more if the site is larger. Above about 1,000 pages the skill asks back.
- Claude Code can ask for permission to run a script. The scripts read websites and write files into the folder you name. They change nothing on a website.
- Never type passwords or API keys into the conversation. Keys belong into environment variables, see [INSTALL.md](INSTALL.md#optional-api-keys-and-browser).

**Changes on a website**

- The skill proposes changes with code, test and rollback. It should wait for a clear yes for each change to robots.txt, noindex, canonicals, redirects, servers or code.
- Try every change on staging first, and keep a backup.
- Ask for a validation afterwards. A repair counts only when the same check passes again.

## Read the results

A complete audit writes these files:

| File | For whom |
|---|---|
| `executive-summary.md` | Management: findings, meaning for the business, roadmap |
| `report.md` | SEO: every issue with evidence, cause, priority and limits |
| `developer-tickets.md` | Developers: current and expected behaviour, acceptance criteria, test, rollback |
| `issues.csv`, `inventory.csv`, `tables/` | Spreadsheets: issue register, one row per URL, details per check |
| `findings.json`, `crawl.json`, `pages.jsonl` | Input for later comparisons. Keep them |

How sure a finding is:

| Label | Meaning |
|---|---|
| Verified issue | Observed directly |
| Strongly supported diagnosis | Several observations point to one cause |
| Potential issue | Looks wrong, needs a check |
| Recommendation | Improvement, not a fault |
| Unknown | The missing data is named |

"Indexable" means that a page may be indexed. Whether Google has indexed it is visible only in Search Console.

## Generate schema markup

The generator writes JSON-LD from facts, from a page, or from both. It follows the requirements of Google Search Central and the names of Schema.org. It never invents a fact: gaps are listed, and unclear values such as `1.299` or `05/08/2027` are refused.

```
python scripts/structured-data/generate_jsonld.py --list-types
python scripts/structured-data/generate_jsonld.py --fact-sheet Product --out product.json
```

Fill in `product.json` with what the page shows and leave the rest `null`. Then:

```
python scripts/structured-data/generate_jsonld.py --data product.json --url https://example.com/shop/boot/
```

Or let it read the page and add single facts:

```
python scripts/structured-data/generate_jsonld.py --type Product --type BreadcrumbList --url https://example.com/shop/boot/ --set price=189.00 --set currency=EUR
```

| Result | Meaning |
|---|---|
| `ready` | Google's requirements are met |
| `check` | A value is not in the visible text of the page. Compare it before you use the markup |
| `incomplete` | Required facts are missing or unreadable, and nothing is written |
| `refused` | The markup would break a guideline, for example stars for the own company |

Test the block in the [Rich Results Test](https://search.google.com/test/rich-results) before it goes live. Tables with many pages, crawls, repair of old markup and the way into the website: [schema-generation.md](../workflows/schema-generation.md).

## Run the scripts yourself

Everything also works without Claude. Go to the folder of the skill, on macOS and Linux:

```bash
cd ~/.claude/skills/technical-seo-architect
```

On Windows, in PowerShell:

```powershell
cd "$HOME\.claude\skills\technical-seo-architect"
```

Start with an audit. It saves the crawl, and the other scripts read it without new requests:

```
python scripts/run_audit.py --url https://example.com --out-dir audit
```

The same for more pages, with your list of important pages ([template](../templates/key-pages.csv)). `--force` replaces the earlier result:

```
python scripts/run_audit.py --url https://example.com --out-dir audit --force --max-pages 1000 --important key-pages.csv
```

Questions to a saved audit:

```
python scripts/indexability/classify_indexability.py --crawl audit --by-directory
python scripts/canonical/check_canonicals.py --crawl audit
python scripts/metadata/find_duplicates.py --crawl audit --field title
python scripts/links/find_broken_links.py --crawl audit
python scripts/links/find_orphans.py --crawl audit --site https://example.com
python scripts/gsc/compare_crawl_gsc.py --crawl audit --not-indexed "Crawled - currently not indexed=export.csv"
```

Single checks on a live website:

```
python scripts/robots/parse_robots.py --site https://example.com --test /shop/ --test /cart/
python scripts/sitemap/validate_sitemap.py --site https://example.com --check-urls
python scripts/redirects/trace_redirects.py --url http://example.com/old-page
python scripts/structured-data/validate_structured_data.py --url https://example.com/product
python scripts/hreflang/check_hreflang.py --url https://example.com/ --fetch-targets 20
python scripts/rendering/compare_rendered.py --url https://example.com/
```

Use `python3` where `python` is not found. `--help` explains each script, `--out result.csv` saves the complete result. All 38 scripts with all options: [SCRIPTS.md](SCRIPTS.md).

## Repeat an audit every month

Use the same settings each time, otherwise the comparison shows the settings and not the site:

```
python scripts/run_audit.py --url https://example.com --out-dir audit-december
python scripts/reporting/compare_crawls.py --before audit-november --after audit-december --out changes.csv
python scripts/reporting/generate_report.py --findings audit-december/findings.json --previous audit-november/findings.json --type monthly --changes changes.csv --out monthly.md
```

The report lists regressions first, then new, grown and solved issues.

## Guard a release

`key-pages.txt` holds one complete address per line. The first command tests a new robots.txt before it goes live, the second the pages after the release:

```
python scripts/robots/parse_robots.py --site https://www.example.com --proposed new-robots.txt --test-file key-pages.txt --expect-allowed
python scripts/indexability/classify_indexability.py --url-file key-pages.txt --expect-indexable
```

Both end with exit code 1 if a key page would be blocked or excluded from search. That can stop an automated deployment.

Compare staging with the live site before the release. Protect staging with a password and not with noindex, otherwise every page looks like a fault. The login is read from an environment variable:

```
python scripts/crawler/crawl_site.py --url https://www.example.com --out-dir live
python scripts/crawler/crawl_site.py --url https://staging.example.com --out-dir staging --basic-auth-env STAGING_LOGIN
python scripts/reporting/compare_crawls.py --before live --after staging --fail-on high
```

More about pipelines: [automation.md](../tools/automation.md).
