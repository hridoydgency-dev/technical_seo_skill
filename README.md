# Technical SEO Architect

A skill for [Claude Code](https://code.claude.com/docs/en/overview) that audits websites, finds the cause behind technical SEO problems, and describes repairs that developers can build and test.

It works with any website: WordPress, WooCommerce, Shopify, Webflow, own PHP systems, React, Next.js, Vue, Nuxt, Angular and large platforms.

## Contents

- [What to ask](#what-to-ask)
- [Install](#install)
- [What is inside](#what-is-inside)
- [How it works](#how-it-works)
- [Use the scripts without Claude](#use-the-scripts-without-claude)
- [State and limits](#state-and-limits)
- [Documentation](#documentation)

## What to ask

| Request | What happens |
|---|---|
| "Perform a comprehensive technical SEO audit of https://example.com." | Crawl, checks, causes, priorities, reports, developer tickets |
| "Investigate why these pages are not being indexed in Google." | Separates technical, content, duplicate, rendering and linking causes |
| "Analyze the canonical issues in Google Search Console and identify the root causes." | Declared against chosen canonical, traced to template or plugin |
| "Compare the raw HTML and rendered DOM of this website." | Renders in a local browser and lists what depends on scripts |
| "Create Product schema for this page." | Markup from real page facts, checked against Google's requirements and Schema.org, with a list of open facts |
| "Audit the Core Web Vitals of these landing pages." | Field data first, laboratory data for the cause, repairs per template |
| "Perform an advanced WordPress technical SEO audit." | Theme, plugins, sitemap, canonical, archives, code for a site plugin |
| "Prepare a migration plan for moving this website to a new domain." | Baseline, redirect map with validation, launch list, monitoring |
| "Review this implementation before deployment." | Staging against live, with a verdict per key page |
| "Compare the latest crawl with the previous crawl." | Regressions, improvements and neutral changes |

More requests, guidelines and all important commands: [docs/USAGE.md](docs/USAGE.md).

A finished result is in [examples/sample-audit](examples/README.md): the [executive summary](examples/sample-audit/executive-summary.md), the [detailed audit](examples/sample-audit/report.md), the [developer tickets](examples/sample-audit/developer-tickets.md) and the [validation](examples/sample-audit/validation.md) after the repair. The shop in it is invented.

## Install

Needs Claude Code and Python 3.9 or newer. No packages. On macOS and Linux:

```bash
git clone https://github.com/hridoydgency-dev/technical_seo_skill.git ~/.claude/skills/technical-seo-architect
```

On Windows, in PowerShell:

```powershell
git clone https://github.com/hridoydgency-dev/technical_seo_skill.git "$HOME\.claude\skills\technical-seo-architect"
```

Then type `/technical-seo-architect` in Claude Code, or just describe the problem. Installing without Git, for one project only, API keys and problems: [docs/INSTALL.md](docs/INSTALL.md).

## What is inside

| Part | Content |
|---|---|
| [SKILL.md](SKILL.md) | Rules, choice of workflow, and a map that opens only the files a task needs |
| [references/](references/) | 18 topics from crawling to AI search, each with mechanism, faults, diagnosis, repair and prevention |
| [references/troubleshooting/](references/troubleshooting/) | 25 playbooks, one per symptom, with several causes and the test that decides between them |
| [references/implementation/](references/implementation/) | Code for servers, HTML, robots.txt, sitemaps, WordPress, JavaScript frameworks and 21 schema types, each with test and rollback |
| [workflows/](workflows/) | 11 procedures: full and quick audit, indexing, migration, JavaScript, ecommerce, schema markup, approved changes, validation, monitoring, special audits |
| [scripts/](scripts/) | 38 Python scripts, standard library only |
| [tools/](tools/) | 33 tools: what they are good for, their limits, access, export, automation |
| [templates/](templates/) | Reports, tickets, issue register, redirect map, migration checklist |
| [references/sources.md](references/sources.md) | Source, date and limits for the facts the skill relies on |

## How it works

- **Read-only.** Audits read websites and never change them. Changes to robots.txt, noindex, canonicals, redirects, servers or code are proposed with a test and a rollback, and need approval one by one.
- **Evidence classes.** Every finding is a verified issue, a strongly supported diagnosis, a potential issue, a recommendation, or unknown with the data that would decide it.
- **Causes before repairs.** Two hundred affected URLs from one template are one issue with one cause.
- **Priorities that can be checked.** The score combines impact, reach, importance of the pages and confidence. The formula is [documented](references/evidence-and-prioritization.md) and the weights can be changed.
- **No promises.** The skill does not invent rankings or traffic, and it does not claim that a change leads to indexing.

## Use the scripts without Claude

```
python scripts/run_audit.py --url https://example.com --out-dir audit
python scripts/canonical/check_canonicals.py --crawl audit --fetch-targets 50
python scripts/structured-data/generate_jsonld.py --type Product --url https://example.com/shop/boot/
python scripts/reporting/compare_crawls.py --before audit-november --after audit-december --fail-on high
```

The first command writes reports, tickets, an inventory and the crawl. The second analyses that crawl, the third writes schema markup for a page, the last compares two audits. All scripts and options: [docs/SCRIPTS.md](docs/SCRIPTS.md).

Crawl only websites you are responsible for or may examine. The default is 200 pages with two requests per second at most.

## State and limits

Version 1.1.0. What is finished, what was tested and how: [docs/IMPLEMENTATION_STATUS.md](docs/IMPLEMENTATION_STATUS.md). The most important limits:

- The scripts for PageSpeed Insights, the Chrome UX Report and Search Console were tested with recorded answers, not with real accounts.
- Tested with Python 3.12 on Windows. Older versions and other systems should work, but have not been tried.
- Code examples for PHP, servers and frameworks were checked against vendor documentation, not run on real installations.
- Generated markup was accepted by the Schema Markup Validator of schema.org. Google's Rich Results Test could not be run during development.
- A crawl shows what a server sends. Only Search Console shows what Google has indexed.

More: [docs/LIMITATIONS.md](docs/LIMITATIONS.md).

## Documentation

- [Installation and first steps](docs/INSTALL.md)
- [Usage guide: requests, guidelines, commands](docs/USAGE.md)
- [Script reference](docs/SCRIPTS.md)
- [Limits](docs/LIMITATIONS.md)
- [Maintenance: updating facts, adding checks, releasing](docs/MAINTENANCE.md)
- [Implementation status](docs/IMPLEMENTATION_STATUS.md)
- [Changes per version](CHANGELOG.md)

The list of Schema.org names in `scripts/lib/tseo/data/schema_vocabulary.json` comes from [schema.org](https://schema.org/docs/terms.html) and is available under the Creative Commons Attribution-ShareAlike License 3.0.
