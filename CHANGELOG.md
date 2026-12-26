# Changelog

Versions follow [semantic versioning](https://semver.org/): patch for corrections, minor for new checks or files, major for changed options or data formats. Entries say what changes in the results of an audit.

## 1.1.0 (2026-12-26)

- New script `generate_jsonld.py`: schema markup from facts, tables, pages and saved crawls, for 22 types with a fact sheet and any other type of Schema.org. It converts values into the documented form, lists missing facts instead of filling them, compares values with the visible page, tests images, connects several objects with `@id`, and repairs existing markup.
- New workflow for generating markup, with a choice of types, limits and requests to decline.
- New check in `validate_structured_data.py` and `run_audit.py`: names that Schema.org does not define (`schema_unknown_term`). Audits can report more issues than before without a change on the site.
- Every subtype of `LocalBusiness` and `Organization` is now checked against Google's requirements, not only a list of common ones.
- Page records keep `article:` and `product:` metadata and mark breadcrumb links.

## 1.0.0 (2026-12-26)

First version.

- `SKILL.md` with safety rules, evidence classes, modes, workflow selection and a map of all references.
- 18 knowledge modules, 25 troubleshooting playbooks, 10 workflows, 33 documented tools.
- Implementation library for servers, HTML, robots.txt, sitemaps, WordPress and PHP, JavaScript frameworks, and JSON-LD for 21 schema types.
- 37 Python scripts without dependencies: crawler, 122 issue codes, scoring, five report types, comparison of crawls, Search Console, PageSpeed Insights, Chrome UX Report, log analysis and verification of crawlers.
- Templates, a worked example and sample data.
- Usage guide with requests, guidelines and commands.
- Facts verified between 22 and 26 December 2026, with sources and limits.
