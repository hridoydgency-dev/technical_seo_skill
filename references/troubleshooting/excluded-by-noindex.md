# Excluded by 'noindex' tag

Issue codes: `noindex_present`, `directive_conflict`, `robots_meta_unknown`, `canonical_to_noindex`. Background: [crawlability-indexability.md](../crawlability-indexability.md).

## Contents

[Definition](#definition) · [Common symptoms](#common-symptoms) · [Potential root causes](#potential-root-causes) · [Data required](#data-required) · [Diagnostic steps](#diagnostic-steps) · [Tools](#tools) · [Evidence to collect](#evidence-to-collect) · [Confirming the root cause](#confirming-the-root-cause) · [Recommended solution](#recommended-solution) · [Developer implementation](#developer-implementation) · [Validation procedure](#validation-procedure) · [Potential risks](#potential-risks) · [Rollback procedure](#rollback-procedure) · [Prevention strategy](#prevention-strategy)

## Definition

Google found a noindex rule at its last visit and keeps the page out of search. That is the intended effect of the rule. The question is whether it was intended for *this* page.

## Common symptoms

- "Excluded by 'noindex' tag" in the page indexing report. For URLs in a submitted sitemap it deserves attention at once.
- A section disappears within days or weeks after a release, plugin update or launch.
- The source shows no noindex, but the report does.

## Potential root causes

| Hypothesis | Typical evidence | Test that decides |
|---|---|---|
| Intended | Cart, search, thank-you pages | Ask the owner |
| Leftover from staging | All pages, launch date | Site setting, for WordPress "Discourage search engines" |
| Rule of an SEO plugin | One content type or taxonomy | Plugin settings |
| HTTP header | Nothing in the HTML | `curl -sI` |
| Added by JavaScript | Only in the rendered DOM | `compare_rendered.py` |
| Condition in the code | Only when sold out, empty, with parameters | Compare pages of the template |
| Rule for one agent | `googlebot` tag or header with agent name | Classification output |
| Directive has a typing error | `no-index`, semicolons | `robots_meta_unknown` |

## Data required

Export of this reason, crawl, sitemaps, list of important pages. Access to the CMS settings speeds things up.

## Diagnostic steps

1. Classify and see where the rule comes from (meta tag or header).
   ```
   scripts/indexability/classify_indexability.py --url-file noindexed.csv
   ```
2. Compare with important pages and the sitemap. Only the overlap is a problem.
   ```
   scripts/sitemap/compare_sitemap_crawl.py --crawl crawl
   ```
3. Find the pattern: content type, directory, state (sold out, empty), date.
4. Compare raw and rendered version if the HTML shows nothing.
5. Locate the author: setting, plugin, template, server, CDN. In WordPress, see the isolation steps in [wordpress-seo.md](../wordpress-seo.md).
6. Check combinations: noindex together with a canonical to another page, or as target of other canonicals.

## Tools

`classify_indexability.py`, `curl -sI`, `compare_rendered.py`, URL Inspection ("Indexing allowed?").

## Evidence to collect

Exact text and place of the directive, response headers, affected pattern, number of pages with clicks in the last 16 months, date of the first appearance.

## Confirming the root cause

The setting, line or rule is found, and on staging the noindex vanishes when it is switched off. For caches: the uncached version is already correct.

## Recommended solution

| Case | Solution |
|---|---|
| Intended | Document it, remove the pages from the sitemap, close the case |
| By mistake | Remove the rule at its source, purge caches |
| Conflict with a canonical | Decide for one: duplicate → canonical, unwanted → noindex |
| Target of canonicals | Make the target indexable, or point the canonicals elsewhere |
| Typing error | Correct to `noindex`, or remove it if the page should appear |

## Developer implementation

Remove the header in Nginx only for the public location, keep it for staging hosts:

```nginx
map $host $robots_header {
    default              "";
    staging.example.com  "noindex";
}
add_header X-Robots-Tag $robots_header always;
```

Nginx sends no header when the value is empty. WordPress and PHP: [php-wordpress.md](../implementation/php-wordpress.md). Changes to noindex need approval.

## Validation procedure

1. Meta tag *and* header are gone, for browser and Googlebot user agent.
2. Pages that should stay excluded still are.
3. Request indexing for the most important pages, submit the sitemap again.
4. The number under this reason falls as Google recrawls.

## Potential risks

Removing a rule for a whole type can release thousands of thin pages. Look at the complete list before the change.

## Rollback procedure

Set the previous rule again. Removal from the index takes effect only after a new crawl, so mistakes should be corrected within days.

## Prevention strategy

Check the home page and one page per template daily for noindex. Release test: `classify_indexability.py --url-file key-pages.txt --expect-indexable`. Protect staging by password, not by noindex.
