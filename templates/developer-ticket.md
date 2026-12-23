<!--
Report 3 of 5: one ticket per change that a developer can implement without asking back.
Skeleton from data: generate_report.py --findings final.json --type developer --min-priority medium --out developer-tickets.md
Before writing code into a ticket, look at the existing template, rule or plugin. Delete all comments.
-->

# {ID}: {Requirement as a sentence: "Product pages have a canonical that points to themselves"}

| Priority | Effort (estimate) | Risk | Component | Owner | Due |
|---|---|---|---|---|---|
| {High} | {low} | {low} | {template product.php} | {team} | {date} |

## Current behaviour (observed)

- {What happens, on which URLs, since when if known.}
- Evidence: {command or tool, date, result}

| URL | Now |
|---|---|
| {https://www.example.com/products/a} | {`<link rel="canonical" href="https://www.example.com/">`} |

Affected pattern: {/products/*}, {n} URLs. Not affected: {/collections/*}.

## Expected behaviour

| URL | Should be |
|---|---|
| {https://www.example.com/products/a} | {`<link rel="canonical" href="https://www.example.com/products/a">`} |
| {https://www.example.com/products/a?utm_source=x} | {the same, without the parameter} |

## Root cause ({confirmed / hypothesis})

{File, setting, rule or plugin that produces it. If it is a hypothesis: the check that should be done first.}

## Implementation

{Steps for the platform in use. Code only after looking at the existing code.}

```text
{file and position}
{before}
{after}
```

- Edge cases: {pagination, parameters, languages, empty values, logged-in users}
- Caches to clear: {page cache, CDN}
- Out of scope: {what should not be changed in this ticket}

## Acceptance criteria

- [ ] {Checkable statement, for example: every URL in key-pages.txt has exactly one canonical in the head, equal to its own address}
- [ ] {Nothing else changed: title, robots and status are the same as before}
- [ ] {Works for the edge cases above}

## Test

1. On staging: `{command}`. Expected: {result}.
2. After the release: the same command on the live site, caches bypassed.

## Rollback

{How the previous state returns, who may decide it, up to when it is safe.} Backup: {file, commit, export}.

## Dependencies and approval

Depends on: {ID}. Approved by: {name, date}. No change on the live site before this field is filled in.
