<!--
Report 4 of 5: did the change do what it should, and nothing else?
Skeleton from data: generate_report.py --findings after/findings.json --previous before/findings.json --type validation --changes changes.csv --out validation.md
Procedure: workflows/post-implementation-validation.md. Delete all comments before sending.
-->

# Validation: {change} on {site}

| | |
|---|---|
| Released | {date, time, version or ticket} |
| Checked | {date, time} |
| Baseline | {folder and date of the crawl before} |
| Checked with | {commands, user agent, caches bypassed yes/no} |

## Result

{One sentence: passed, partly passed or not passed, and what follows from it.}

| Ticket | Requirement | Before | After | Result |
|---|---|---|---|---|
| {TSA-001} | {Product pages have their own canonical} | {214 of 260 wrong} | {0 of 260 wrong} | {Passed} |

Meaning of the result:

| Result | Meaning |
|---|---|
| Passed | All affected URLs were checked again and are correct |
| Passed where checked | Correct where checked; some affected URLs were not visited again or cannot be indexed any more |
| Pages now excluded from search | The pages carry noindex, are blocked or are gone, so the check no longer covers them. Settled only if that was the plan |
| Partly resolved | Fewer URLs than before |
| Original URLs fixed, others affected | The fix worked where it was requested, and the same fault now appears elsewhere |
| Not resolved, Worse | Same number or more |
| Not checked again | The data source was not read this time. This is not a success |
| New issue | Not present before the release |

## Evidence

| URL | Field | Before | After | Source |
|---|---|---|---|---|
| {https://…} | {canonical} | {value} | {value} | {`curl`, crawl, date} |

## Side effects

- Checked for unwanted changes: {status, robots, canonical, title, structured data, internal links, speed} on {n} URLs.
- Found: {none / list with URLs}

## What Google has processed so far

<!-- A correct page is step one. Do not call it "fixed in Google" before this section shows it. -->

| Check | State on {date} | Next look |
|---|---|---|
| URL Inspection of {5} URLs: last crawl after the release? | {n of 5} | {date} |
| Page indexing, reason {name} | {number} | {date} |
| Clicks and impressions of the affected pages | {period against period} | {after 28 days} |

## Remaining concerns

- {Open point, risk, owner, date}

## Decision

{Close the ticket / correct and check again on {date} / roll back, because …}
