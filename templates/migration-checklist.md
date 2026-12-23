<!--
To hand over: plan and protocol of a migration. Fill in the header, delete lines that do not apply, and keep the evidence column honest:
a tick needs a link, a file or a command result. Procedure: workflows/migration-audit.md. Delete all comments before sending.
-->

# Migration of {old site} to {new site}

## Contents

- [Frame](#frame)
- [1 Baseline and inventory](#1-baseline-and-inventory)
- [2 Mapping](#2-mapping)
- [3 New site on staging](#3-new-site-on-staging)
- [4 Go or no-go](#4-go-or-no-go)
- [5 Launch day](#5-launch-day)
- [6 After the launch](#6-after-the-launch)
- [Rollback plan](#rollback-plan)
- [Protocol](#protocol)

## Frame

| | |
|---|---|
| Type | {domain / URL structure / CMS / design / hosting / protocol / merger} |
| What does **not** change | {for example: texts, titles, prices} |
| Launch date and time | {outside season and weekend, with staff for the following days} |
| Decides go or no-go | {name} |
| Responsible | SEO {name}, development {name}, hosting and DNS {name}, tracking {name} |
| Expected effect | Temporary fluctuation is normal. No gain is promised |

## 1 Baseline and inventory

*Eight to four weeks before launch.*

| Done | Task | Owner | Evidence |
|---|---|---|---|
| [ ] | Complete crawl of the old site saved | | {folder} |
| [ ] | Search Console: pages and queries, 16 months, exported | | |
| [ ] | Analytics: landing pages with conversions exported | | |
| [ ] | Old URLs also collected from sitemaps, logs and backlinks | | |
| [ ] | Files with links or visits listed (PDF, images) | | |
| [ ] | List of key pages with importance 1 to 5 | | key-pages.csv |
| [ ] | Field data and response times recorded | | |
| [ ] | Existing redirects, robots.txt and disavow file exported | | |
| [ ] | Search Console: old and new site verified, old and new directories as properties | | |

## 2 Mapping

*Six to three weeks before launch.*

| Done | Task | Owner | Evidence |
|---|---|---|---|
| [ ] | One target per old URL, chosen by content | | redirect-map.csv |
| [ ] | No equivalent: decided as 404 or 410, not the home page | | |
| [ ] | Earlier redirects point to the final target | | |
| [ ] | Offline check without errors | | `validate_redirect_map.py --offline` |
| [ ] | Every old URL with clicks is in the map | | |
| [ ] | Content that will not move is approved by its owner | | |

## 3 New site on staging

*Four to one week before launch.*

| Done | Task | Owner | Evidence |
|---|---|---|---|
| [ ] | Staging protected by a password | | |
| [ ] | Crawl of staging compared with the baseline | | `compare_crawls.py` |
| [ ] | Titles, headings, main text and internal links of key pages kept | | |
| [ ] | Canonicals, hreflang and sitemap show the **final** addresses | | |
| [ ] | Structured data valid | | |
| [ ] | Main content and links present without JavaScript, or tested in Google's rendering | | |
| [ ] | Redirects tested on staging | | `validate_redirect_map.py --staging-host` |
| [ ] | robots.txt and noindex settings of the live version checked | | `parse_robots.py --proposed` |
| [ ] | Error page returns 404 | | |
| [ ] | Speed of each template not worse than before | | |
| [ ] | Tracking and consent work | | |
| [ ] | Load on the new server and CDN tested, crawlers not blocked | | |

## 4 Go or no-go

Launch only if every line is "yes".

| Condition | Yes / no | Evidence |
|---|---|---|
| Every key page has a target that returns 200 and can be indexed | | |
| Redirect test: no error for key pages, under {1}% for the rest | | |
| robots.txt and noindex of the live version are open | | |
| Rollback was tried out, not only described | | |
| People for development, hosting and SEO are available on launch day and the days after | | |

## 5 Launch day

| Done | Time | Task | Owner | Evidence |
|---|---|---|---|---|
| [ ] | | Backup of old site, database, configuration and DNS | | |
| [ ] | | New site live, redirects active, certificates valid for old **and** new host | | |
| [ ] | +15 min | Home page and one page per template: status, title, canonical, robots | | |
| [ ] | +15 min | All host variants lead to the new site in one step | | `check_host_variants.py` |
| [ ] | +30 min | Key pages can be indexed | | `classify_indexability.py --expect-indexable` |
| [ ] | +60 min | Whole redirect map tested | | `validate_redirect_map.py` |
| [ ] | +60 min | Form, purchase, tracking tested | | |
| [ ] | +2 h | Sitemaps submitted: new site, and the list of old URLs | | |
| [ ] | +2 h | Domain change: Change of Address submitted for each old host | | |

## 6 After the launch

| Done | When | Task | Owner | Evidence |
|---|---|---|---|---|
| [ ] | Daily, week 1 | 404 and 5xx in logs, top URLs of the map | | |
| [ ] | Day 1 and 7 | New crawl compared with the baseline | | |
| [ ] | Weekly, to week 8 | Clicks of old and new property together, by template | | |
| [ ] | Weekly, to week 8 | Indexed pages of both properties | | |
| [ ] | Week 2 | Links under own control changed: profiles, ads, partners | | |
| [ ] | Week 8 | Validation report | | |
| [ ] | Month 6 and 12 | Redirects and old certificate still active | | |
| [ ] | At least 1 year | Redirects stay, old domain stays registered | | |

## Rollback plan

| | |
|---|---|
| Trigger | {for example: orders impossible, more than 5% server errors for 30 minutes, key pages not reachable} |
| Not a trigger | Changing positions in the first days |
| Decides | {name, telephone} |
| Steps | {DNS, release, database: who does what, how long it takes} |
| Until when | {hours after launch. After that, problems are repaired in the new system} |

## Protocol

| Date, time | What was done or observed | By |
|---|---|---|
| | | |
