# Evidence, root causes and priorities

Read this before you write findings, confirm a root cause, change a priority, or answer "why is this High?".

## Contents

- [Evidence classes](#evidence-classes)
- [Facts, estimates and hypotheses](#facts-estimates-and-hypotheses)
- [From symptom to root cause](#from-symptom-to-root-cause)
- [Writing results back into the findings](#writing-results-back-into-the-findings)
- [How the priority score works](#how-the-priority-score-works)
- [Adjusting priorities](#adjusting-priorities)
- [What not to report as an issue](#what-not-to-report-as-an-issue)
- [Findings file format](#findings-file-format)

## Evidence classes

Every finding carries exactly one class. It decides the wording and how much the score counts.

| Class | Requires | Wording | Weight |
|---|---|---|---|
| **Verified issue** (`verified`) | Observed directly: response, HTML, log line, Google's own report | "The canonical of 120 product pages points to the home page." | 1.00 |
| **Strongly supported diagnosis** (`strongly_supported`) | Several independent observations fit, no contradiction | "The evidence indicates that the theme prints this canonical." | 0.85 |
| **Potential issue** (`potential`) | An observation that can be a fault or intended | "120 pages carry noindex. Please confirm that this is intended." | 0.50 |
| **Recommendation** (`recommendation`) | No fault, an improvement | "Unique descriptions could make results clearer." | 0.70 |
| **Unknown** (`unknown`) | Data is missing | "Cannot be judged without Search Console access." | Not ranked |

Rules:

- A verified *observation* does not make the *explanation* verified. Class and root cause status are separate fields.
- Move an issue up a class only with new evidence, and add that evidence.
- Missing data is a finding of its own. Name the source and what it would show.
- Intent matters. noindex, canonicals and blocks are often deliberate. Without knowing the intent, the class is `potential`.

## Facts, estimates and hypotheses

Every sentence in a report belongs to one of these kinds, and readers must be able to tell which:

| Kind | Marker | Example |
|---|---|---|
| Observed fact | Source and date | "On 18 December, 30 of 400 pages returned HTTP 500 in our crawl." |
| Documented behaviour | "Google documents that…" with link | "Google slows crawling when servers return 5xx." |
| Estimate | "Estimate", with the basis | "Effort: about two days, based on one shared template." |
| Hypothesis | "Hypothesis", with the test that would decide it | "The nightly backup may overload the database. The server log from 02:00 to 03:00 would show it." |

Never write: invented positions, traffic or crawl figures. "This will improve rankings." "Google will index the page." "Google penalises this", unless a manual action is shown in Search Console.

Acceptable: "This removes an obstacle to indexing. Whether Google then indexes the pages is its decision."

## From symptom to root cause

A root cause names **a component and a change that would remove the symptom**. "Duplicate content" is a symptom. "The filter component links every combination with `<a href>`, and the canonical copies the request URL" is a root cause.

1. **Describe the pattern.** Which URLs are affected, which similar ones are not? One template, one directory, one host, one day?
2. **List two to four hypotheses.** The catalogue gives candidates per issue. Add your own.
3. **Find the test that separates them.** Prefer a test that can disprove the favourite.
4. **Run it** and record the result, negative ones too.
5. **Confirm** by one of these:

| Way to confirm | Example |
|---|---|
| Line of code or setting found | `header.php` prints `home_url()` as canonical |
| Switch off and on, on staging | Second canonical disappears with the plugin |
| Contrast | Same template, one page with and one without the field |
| Point in time | Fault begins with release 4.2, log and history agree |
| Direct message | Error log shows the exception for the same request |

Until then the status stays `hypothesis`, however plausible it is. One symptom can have several causes: check whether the confirmed cause explains *all* affected URLs.

## Writing results back into the findings

Scripts deliver hypotheses. Record what you found out, so that all reports show it. Create a small JSON file, keyed by issue ID or code:

```json
{
  "canonical_many_to_one": {
    "root_cause": {
      "status": "confirmed",
      "text": "header.php of the theme prints home_url() as canonical on every template.",
      "confirmed_by": "Source line 42, and correct output on staging after removing it."
    },
    "component": "Theme file header.php",
    "implementation": "Remove line 42. The SEO plugin already prints the correct canonical.",
    "owner": "Web team"
  },
  "noindex_present": {
    "status": "accepted",
    "detail": "The owner confirmed that the /campaign/ pages should stay out of search."
  }
}
```

```
scripts/reporting/score_issues.py --findings audit/findings.json --update causes.json --save audit/final.json
```

Fields that can change: `root_cause`, `evidence` (added in front), `evidence_class`, `detail`, `component`, `implementation`, `recommendation`, `validation`, `effort`, `risk`, `status` (`open`, `resolved`, `accepted`), `business_importance`, `dependencies`, `owner`, `due`. Counts and URLs stay as measured. A confirmed cause without `confirmed_by` is refused.

## How the priority score works

The model is a **working rule of this skill**, not a Google metric. It makes priorities comparable and explainable. Every report states the factors.

### Factors

| Factor | Question | Scale |
|---|---|---|
| Search impact | How much can this keep pages out of results or show the wrong one? | 1-5, per issue type |
| Crawl and index effect | How much does it disturb crawling and indexing? | 1-5, per issue type |
| Severity | How broken is the affected page? | 1-5, per issue type |
| Reach | Share of checked pages affected | 1-5, measured |
| Business importance | How important are the affected pages? | 1-5, supplied by you, else 2 and marked "assumed" |
| Confidence | Evidence class | 0.5-1.0 |
| Effort, risk | Cost and danger of the change | low, medium, high. Only order issues within a band |

### Calculation

Each factor from 1 to 5 becomes a value from 0 to 1: `(factor - 1) / 4`.

```
impact   = 0.50 × search impact + 0.25 × crawl effect + 0.25 × severity
exposure = 0.7 × larger of (reach, business importance) + 0.3 × smaller
score    = 100 × impact × (0.3 + 0.7 × exposure) × confidence
```

| Score | Priority | Meaning |
|---|---|---|
| 70 or more | **Critical** | Keeps the site or its most important pages out of search. Act now |
| 45 to 69 | **High** | Clear damage on many or important pages. Next release |
| 20 to 44 | **Medium** | Real, limited effect. Plan it |
| below 20 | **Low** | Tidiness or fine tuning. When convenient |

**Reach:** 50% of pages → 5, 20% → 4, 5% → 3, 1% → 2. Issues of the whole site (robots.txt, host variants, crawl traps) always count as reach 5 and importance 5. For pages picked by hand, reach is limited to 3, because nobody knows how much of the site shares the fault.

**Limits:** potential issues never exceed High, recommendations never exceed Medium. Some types have their own ceiling, for example missing meta descriptions: Low.

### Examples

| Finding | Reach | Importance | Score | Priority |
|---|---|---|---|---|
| robots.txt blocks the site | whole site | 5 | 100 | Critical |
| Canonical to the home page on 120 of 400 pages, importance unknown | 4 | 2 | 67.5 | High |
| Same fault, best-selling categories affected | 4 | 5 | 88.8 | Critical |
| Server errors on 30 of 400 pages | 3 | 2 | 59.7 | High |
| noindex on 120 of 400 pages, intent unknown | 4 | 2 | 22.5 | Medium |
| 300 of 400 pages have images without alt attribute | 5 | 2 | 15.8 | Low |
| No meta description on 200 of 400 pages | 5 | 2 | 0 | Low |

### Severity, priority and order

- **Severity** describes the fault itself. **Priority** adds reach, importance and confidence. A page with status 500 is severe. If it is one forgotten test page, it is no priority.
- **Dependencies** name issues to fix first, because they cause part of a later one or hide its result. Duplicate titles caused by parameter URLs disappear with the parameter URLs.
- Within a band, cheaper and safer fixes come first.

## Adjusting priorities

1. **Supply page importance.** This changes more than any weight. A list of URLs, or a CSV with `url,importance`:
   ```
   scripts/reporting/score_issues.py --findings audit/findings.json --important money-pages.csv --save audit/final.json
   ```
   With a Performance export (`run_audit.py --performance pages.csv`), importance is derived from clicks: pages behind the first half of all clicks count 5, up to 80% count 4, any clicks 3, none 2.
2. **Set the importance of a single issue** through `--update` with `business_importance`.
3. **Change weights** with `--weights weights.json` only for a documented reason, for example a news site that weights crawling higher: `{"search_impact": 0.4, "crawl_index": 0.4, "severity": 0.2}`.

When your judgment differs from the score, say so in the report and give the reason. Do not adjust weights until the result fits.

Consider the kind of site: facets matter for shops, freshness for news, address data for local businesses, JavaScript for applications. The same finding deserves a different place.

## What not to report as an issue

These appear in many tool exports. Leave them out, or mention them once as information:

- Titles or descriptions a few characters over a length limit, text-to-HTML ratio, word count targets, keyword density
- More than one H1, heading levels in an unusual order (a topic for accessibility)
- 404 for pages that were removed on purpose and have no links or visits
- "Page with redirect", "Alternate page with proper canonical tag", and noindex on pages that belong out of search
- Missing `priority` or `changefreq` in sitemaps, missing meta keywords, missing llms.txt
- W3C validation errors without effect on head, links or content
- A Lighthouse score below 100 while field data is good
- Missing security headers other than those that affect HTTPS
- Rich results that could be shown for content that does not exist on the page

## Findings file format

`findings.json` has `schema` `tseo-findings/1`. A file written by hand needs only this, and can be combined with others through `--findings`:

```json
{
  "site": "https://www.example.com/",
  "generated_at": "2026-12-22T10:00:00Z",
  "issues": [
    {
      "code": "wrong_country_prices",
      "title": "British visitors see euro prices",
      "category": "international",
      "evidence_class": "verified",
      "affected_urls": ["https://www.example.com/en-gb/boots/"],
      "affected_total": 40,
      "evidence": [
        {
          "url": "https://www.example.com/en-gb/boots/",
          "observed": "Prices in EUR, request from London without cookies",
          "expected": "Prices in GBP"
        }
      ],
      "factors": { "search_impact": 3, "crawl_index": 1, "severity": 4 },
      "recommendation": "Bind the currency to the URL path instead of the visitor's IP address.",
      "validation": "Request the URL from two countries without cookies and compare the currency.",
      "effort": "medium",
      "risk": "medium"
    }
  ]
}
```

`title`, `evidence_class` and `recommendation` are required, `evidence` as well for verified and strongly supported issues. Add `data_sources` and `limitations` where they matter. Missing factors count as 3.
