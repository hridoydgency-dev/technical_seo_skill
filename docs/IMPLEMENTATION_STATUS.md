# Implementation status

Version 1.1.0, state of 26 December 2026.

## Contents

- [Summary](#summary)
- [Phases](#phases)
- [Knowledge modules](#knowledge-modules)
- [Troubleshooting playbooks](#troubleshooting-playbooks)
- [Workflows, tools and templates](#workflows-tools-and-templates)
- [Implementation library](#implementation-library)
- [Scripts](#scripts)
- [Acceptance criteria](#acceptance-criteria)
- [Unavailable during development](#unavailable-during-development)
- [Next steps](#next-steps)

## Summary

| State | What |
|---|---|
| Completed and tested | Crawler, robots.txt, sitemaps, status codes, redirects, canonical, metadata, links, structured data, hreflang, URLs, indexability, comparison of crawls, scoring, five report types, generation of schema markup, log analysis, verification of crawlers, comparison of raw and rendered HTML |
| Completed, tested only with recorded answers | PageSpeed Insights, Chrome UX Report, URL Inspection, Search Analytics |
| Completed, checked but not executed | Code examples for PHP, WordPress, Nginx, Apache, Shopify and JavaScript frameworks |
| Completed text | 18 knowledge modules, 25 playbooks, 11 workflows, 33 tools, 6 implementation guides, templates, documentation |
| Not available | Real Google accounts, commercial crawlers, a second operating system, older Python versions, a fresh Claude Code session for the activation test |

"Tested" means: an automated test in `tests/` checks the behaviour with pages of known content, and the script was also run against public websites where a network is needed.

## Phases

| Phase | State | Result | Open |
|---|---|---|---|
| 1 Foundation | Complete | `SKILL.md`, structure, conventions checked in the official documentation | |
| 2 Knowledge base | Complete | 18 modules | Repeat the check of facts every six months |
| 3 Workflows | Complete | 11 workflows, 18 audit types | |
| 4 Scripts | Complete | 38 scripts, shared library, 123 issue codes | First run with real API keys |
| 5 Playbooks | Complete | 25 playbooks | |
| 6 Implementation library | Complete | 43 recipes and examples for 21 schema types | Run server and PHP examples on a test installation |
| 7 Reports | Complete | 5 report types, templates, worked example | |
| 8 Integration | One point open | Accepted by Claude Code's validator. Commands for nine of the ten example requests run from an installed copy | See the skill activate by itself in a new session |
| 9 Documentation | Complete | README, installation, usage guide, script reference, limits, maintenance | |

## Knowledge modules

All modules are complete. Common tests for all: required sections, working links, commands that really run, examples that parse (`test_package.py`, `test_documented_commands.py`). The research column names the section in [sources.md](../references/sources.md).

| Module | Research | Scripts with their tests | Known limits | Next step |
|---|---|---|---|---|
| [Search engine fundamentals](../references/search-engine-fundamentals.md) | Crawling, Googlebot and crawl budget | | Google publishes no numbers for many processes | Follow the change log of Google |
| [Crawlability and indexability](../references/crawlability-indexability.md) | Robots.txt and robots meta | `parse_robots`, `classify_indexability`: `test_robots.py`, `test_html_records.py` | Index state only in Search Console | |
| [Technical crawling](../references/technical-crawling.md) | Crawling; sitemaps, URLs, links and facets | `crawl_site`, sitemap scripts, `find_orphans`: `test_network_crawl.py`, `test_comparisons.py`, `test_links_urls.py` | Raw HTML only | |
| [URL architecture](../references/url-architecture.md) | Sitemaps, URLs, links and facets | `normalize_urls`, `detect_parameters`: `test_urls.py`, `test_links_urls.py` | The purpose of a parameter is guessed from its name | |
| [HTTP status and redirects](../references/http-status-redirects.md) | Canonicalization, redirects and status codes | Redirect scripts: `test_redirects.py`, `test_page_analysis.py` | | |
| [Canonicalization](../references/canonicalization.md) | Canonicalization, redirects and status codes | Canonical scripts: `test_page_analysis.py`, `test_html_records.py` | Google's choice only in Search Console | |
| [JavaScript SEO](../references/javascript-seo.md) | JavaScript; CMS and frameworks | `compare_rendered`, `compare_user_agents`: `test_performance_render.py` | Local browser, not Google's renderer | Check examples with each major framework version |
| [Core Web Vitals](../references/core-web-vitals.md) | Performance | `psi_report`, `crux_report`: `test_performance_render.py` | Not run with a real key | First run with a key |
| [Structured data](../references/structured-data.md) | Structured data | `extract_jsonld`, `validate_structured_data`: `test_schema_hreflang.py`. `generate_jsonld`: `test_schema_generator.py` | JSON-LD only | Update `schema_rules.json` when Google changes a type, and the vocabulary after a release of Schema.org |
| [International SEO](../references/international-seo.md) | International and mobile | `check_hreflang`: `test_schema_hreflang.py` | | |
| [Ecommerce SEO](../references/ecommerce-seo.md) | Sitemaps, URLs, links and facets; structured data | `detect_parameters`, `find_duplicates`: `test_links_urls.py`, `test_page_analysis.py` | No access to Merchant Center | |
| [WordPress SEO](../references/wordpress-seo.md) | CMS and frameworks | `run_audit`: `test_reporting.py` | Defaults of SEO plugins differ by version | |
| [Log file analysis](../references/log-file-analysis.md) | Crawling, Googlebot and crawl budget | `analyze_logs`, `verify_bots`: `test_logs.py`, live DNS check | | |
| [Migrations](../references/migrations.md) | Migrations and downtime | `validate_redirect_map`, `compare_crawls`: `test_redirects.py`, `test_comparisons.py`, `test_workflow.py` | | |
| [Security and SEO](../references/security-seo.md) | Security and spam | Delivery checks in `run_audit`: `test_links_urls.py` | No search for malware | |
| [Mobile SEO](../references/mobile-seo.md) | International and mobile | `trace_redirects`, `compare_user_agents`: `test_redirects.py`, `test_performance_render.py` | No visual comparison | |
| [Accessibility overlap](../references/accessibility-overlap.md) | Titles, snippets, images and accessibility | `check_image_alt`: `test_page_analysis.py` | Not a WCAG audit | |
| [AI search](../references/ai-search-discoverability.md) | AI search and AI crawlers | `parse_robots`, `analyze_logs`: `test_robots.py`, `test_logs.py` | Changes quickly, few official statements | Check every three months |

## Troubleshooting playbooks

All 25 are complete, each with the same 14 sections. The tests require every section, check the links and run every command in them.

| Group | Playbooks |
|---|---|
| Search Console statuses | Crawled and not indexed, discovered and not indexed, duplicate without canonical, other canonical chosen, soft 404, blocked by robots.txt, noindex, sitemap URLs not indexed |
| Discovery | Important URLs not discovered, orphan pages, crawl traps, index bloat, unexpected behaviour of Googlebot |
| Responses | Redirect loops, unexpected 404s, server errors |
| Page | JavaScript content, hreflang, structured data, Core Web Vitals, duplicate titles, duplicate descriptions |
| Decline | Organic traffic, indexed pages, losses after a migration |

**Known limits.** Google names no cause for most statuses. The playbooks therefore lead to tests, not to one answer. **Next step.** Add causes that audits bring to light.

## Workflows, tools and templates

| Part | State | Files | Tests | Known limits |
|---|---|---|---|---|
| Workflows | Complete | 11 files in `workflows/` | `test_workflow.py` runs the way from the first audit to the validation report | |
| Audit types | Complete | 18 types in [audit-types.md](../workflows/audit-types.md) | Commands run in `test_documented_commands.py` | |
| Tools | Complete | 33 tools in 12 files in `tools/` | Structure and links | No licences for Screaming Frog, Sitebulb, JetOctopus, Oncrawl, Lumar, Ahrefs, Semrush. Described from documentation, partly from secondary sources |
| Templates | Complete | 10 files in `templates/` | `test_samples.py` reads the CSV and JSON templates with the scripts | |
| Worked example | Complete | `examples/sample-audit/`, sample data in `examples/data/` | Rebuilt and compared in `test_samples.py` | Invented shop |
| Evaluations | Complete | [evals.json](../evals/evals.json) | Files, scripts and routes exist (`test_package.py`) | Quality of answers needs a person |

## Implementation library

| File | Content | Checked by | Known limits |
|---|---|---|---|
| [server-config.md](../references/implementation/server-config.md) | 10 recipes, Nginx and Apache | Syntax rules, a model of the redirects, converter for maps run | Not run on a server |
| [html-head.md](../references/implementation/html-head.md) | 7 recipes | Validator of this skill | |
| [robots-and-sitemaps.md](../references/implementation/robots-and-sitemaps.md) | 7 recipes | Own parsers, sitemap generator run | |
| [php-wordpress.md](../references/implementation/php-wordpress.md) | 10 recipes | Vendor documentation and source code, brackets | Not run in WordPress |
| [javascript-frameworks.md](../references/implementation/javascript-frameworks.md) | 9 recipes | Vendor documentation, brackets | Not built |
| [structured-data-examples.md](../references/implementation/structured-data-examples.md) | 21 types | Every example passes the validator of this skill | Not sent to Google's test |

## Scripts

The 29 functions of the specification are covered by 37 scripts. Version 1.1.0 adds one for generating markup. Options and formats: [SCRIPTS.md](SCRIPTS.md).

| Functions | Scripts | Tests | Run live |
|---|---|---|---|
| Complete audit | `run_audit.py` | `test_reporting.py`, `test_workflow.py`, `test_cli.py` | Yes |
| Crawl, limits, errors | `crawler/crawl_site.py` | `test_network_crawl.py` | Yes, 120 and 60 pages |
| Sitemap extraction, validation, comparison | `sitemap/` (3) | `test_network_crawl.py`, `test_comparisons.py` | Yes |
| robots.txt | `robots/parse_robots.py` | `test_robots.py` | Yes |
| Status codes, chains, loops, host variants, redirect maps | `redirects/` (4) | `test_redirects.py` | Yes, the links of this documentation were checked with it |
| Canonical extraction and conflicts | `canonical/` (2) | `test_page_analysis.py`, `test_html_records.py` | Yes |
| Titles, descriptions, H1, duplicates, missing data, alt text | `metadata/` (4) | `test_page_analysis.py` | Yes |
| Links, broken links, orphans | `links/` (3) | `test_links_urls.py` | Yes |
| JSON-LD: extract, validate | `structured-data/` (2) | `test_schema_hreflang.py` | Yes |
| JSON-LD: generate | `structured-data/generate_jsonld.py` | `test_schema_generator.py` | Yes, public pages. Samples of 20 types accepted by the Schema Markup Validator, Google's test not run |
| hreflang | `hreflang/check_hreflang.py` | `test_schema_hreflang.py` | Partly |
| URL normalization, parameters | `urls/` (2) | `test_urls.py`, `test_links_urls.py` | Yes |
| Indexability | `indexability/classify_indexability.py` | `test_html_records.py`, `test_page_analysis.py` | Yes |
| Raw against rendered, user agents | `rendering/` (2) | `test_performance_render.py` | Yes |
| Field and laboratory data | `performance/` (2) | `test_performance_render.py` | No, no API key |
| Logs and crawlers | `logs/` (2) | `test_logs.py` | DNS and published ranges yes, logs with sample data |
| Search Console | `gsc/` (3) | `test_comparisons.py` | No, no account |
| Scoring, comparison, reports | `reporting/` (3) | `test_issues.py`, `test_comparisons.py`, `test_reporting.py` | Yes |

Edge cases with tests: malformed HTML, missing metadata, several canonicals, invalid XML, redirect loops, timeouts, content that needs JavaScript, large sitemaps, encoded and international addresses, duplicate addresses, broken structured data, instructions and spreadsheet formulas hidden in pages.

## Acceptance criteria

| Criterion | Evidence |
|---|---|
| 1 Valid skill | `claude plugin validate --strict` of Claude Code 2.1.355 accepts it. Name, description, keys and size are tested as well |
| 2 Detailed `SKILL.md` | Rules, modes, workflow selection, procedure, scripts, map of references, report |
| 3 Knowledge modules | 18 of 18, sections and minimum length tested |
| 4 Workflows | 11 |
| 5 Playbooks | 25 of 25 |
| 6 Tool documentation | 33 tools, nine fields each |
| 7 Scripts | 38, covering 29 functions and the generation of markup |
| 8 Tests pass | `python tests/run_tests.py` |
| 9 Developer examples | 43 recipes, each with test and rollback |
| 10 Report templates | 5 reports and further templates |
| 11 Progressive disclosure | Every reference is linked from `SKILL.md`, none is loaded without need |
| 12 Installation | [INSTALL.md](INSTALL.md) |
| 13 Invocation examples | In [evals.json](../evals/evals.json). The commands behind nine of ten requests were run from an installed copy: full audit and rendering live, the others with the sample data. The WordPress audit was not run, because no WordPress site was available. This test found and removed one bug |
| 14 Limits | [LIMITATIONS.md](LIMITATIONS.md) |

## Unavailable during development

| Missing | Effect | What exists instead |
|---|---|---|
| Search Console property | API scripts not proven with real data | Exports as CSV work without an API; answers in the documented format in the tests |
| Keys for PageSpeed Insights and Chrome UX Report | Same | Recorded answers; the refusal without a key is handled |
| PHP, Nginx, Apache, Shopify, WordPress | Examples not executed | Vendor documentation, syntax checks |
| Licences for commercial tools | Descriptions from documentation | Class S in [sources.md](../references/sources.md) where only secondary sources were readable |
| Other systems and Python versions | Only Windows with Python 3.12 tried | A test checks the syntax for Python 3.9 |
| A new session of Claude Code | It was not observed that the skill starts by itself when a request fits | The validator accepts the skill, the description follows the official rules |

## Next steps

1. Install the skill, open a new session and try the requests in [evals.json](../evals/evals.json).
2. Run `psi_report.py`, `crux_report.py` and `inspect_urls.py` once with real access and compare with the web interfaces.
3. Run the tests on macOS or Linux and with the oldest supported Python version.
4. Use the skill for a first real audit and add missing causes to the playbooks.
5. Repeat the check of facts in June 2027.
