<!--
Report 2 of 5: detailed technical audit for SEO managers, consultants and technical leads.
Skeleton from data: generate_report.py --findings final.json --type detailed --out report.md
This template shows the target structure and what to add by hand. Delete all comments before sending.
-->

# Technical SEO audit: {site}

| | |
|---|---|
| Scope | {Whole site / directory / list of pages} |
| Type of audit | {full, indexability, JavaScript, …} |
| Date of the data | {from – to} |
| Platform | {CMS or framework, version if known, CDN} |
| Author | {Name} |

## Contents

{Generate this list after the last change, or delete it for a short report.}

## Summary

{Three to five sentences: state, main causes, order of work. Link to the executive summary.}

## Data sources

<!-- Also list what is missing. A reader must see at once what was not checked. -->

| Source | Status | Period and limits |
|---|---|---|
| Crawl | {used} | {200 of about 1,900 URLs, smartphone user agent, no JavaScript} |
| Search Console | {used / not supplied} | {property, 16 months; at most 1,000 examples per reason} |
| Field performance data | {used / no data} | {28 days, mobile} |
| Access logs | {used / not supplied} | {from – to, CDN or origin} |
| Rendered DOM | {used} | {one page per template} |

## How to read the findings

| Class | Meaning |
|---|---|
| Verified issue | Observed directly, reproducible with the evidence given |
| Strongly supported diagnosis | Several independent observations fit one cause; the last proof is missing |
| Potential issue | An indication. Needs a check before work starts |
| Recommendation | Improvement without a fault |
| Unknown | Cannot be decided with the available data |

Priority combines effect on crawling, indexing and search, number and importance of affected pages, and certainty of the finding. It does not predict rankings.

## Indexability of the crawled URLs

| State | URLs | Assessment |
|---|---|---|
| Indexable | {n} | {Does the number fit what the business offers?} |
| Canonical points elsewhere | {n} | {intended?} |
| noindex | {n} | {intended?} |
| Blocked by robots.txt | {n} | {intended?} |
| Redirect, client error, server error | {n} | |

## Issue overview

| ID | Priority | Issue | Pages | Class | Root cause | Effort |
|---|---|---|---|---|---|---|
| {TSA-001} | {Critical} | {Title} | {n of m checked} | {Verified issue} | {Confirmed / hypothesis} | {low} |

## Issues in detail

<!-- One section per issue with priority medium or higher. Several issues with one cause: one section. -->

### {TSA-001} {Title}

**Evidence**

| URL | Observed | Expected | Source, date |
|---|---|---|---|
| {https://…} | {exact value} | {exact value} | {crawl, 2026-12-22} |

**Affected:** {pattern, for example /products/*}, {n of m} checked URLs.

**Why it matters:** {Mechanism in one or two sentences, with the official source if Google documents it.}

**Root cause ({confirmed / hypothesis}):** {What produces the fault: setting, template, rule, plugin.} Confirmed by: {test and result}. Excluded: {other causes that were tested}.

**Business impact (estimate):** {Which pages, which share of clicks or revenue, assumption named.}

**Recommendation:** {Target state, solution, alternative if there is one.}

**Validation:** {Command or step, expected result.}

**Severity / confidence / effort / risk:** {high} / {0.9} / {low} / {medium: what could go wrong}. **Depends on:** {ID}.

## What is in good order

<!-- Short. Prevents repeated checks and shows what was covered. -->

- {For example: redirects of all four host variants lead to https://www. in one step.}

## Limits of this analysis

- {Sample, missing sources, day of the crawl.}
- {Statements that would need further data.}

## Next steps

1. {Step, owner, date}

Appendix: issue register (issues.csv), URL inventory (inventory.csv), developer tasks (developer-tickets.md).
