# Canonicalization and duplicate content

Read this for canonical tags, duplicate and near-duplicate pages, and every Search Console status that mentions "duplicate", "canonical" or "currently not indexed".

## Contents

- [Concept](#concept)
- [How it works](#how-it-works): clustering, signals, valid declarations
- [SEO implications](#seo-implications)
- [Common problems](#common-problems)
- [Diagnostic method](#diagnostic-method): root cause for the eight statuses
- [Tools](#tools)
- [Implementation](#implementation): case by case
- [Validation](#validation)
- [Troubleshooting](#troubleshooting)
- [Prevention](#prevention)

## Concept

Google groups pages with the same or very similar content into a cluster and shows one of them, the canonical. Your `rel="canonical"` is a vote in that choice, not an order.

**Never assume that the Google-selected canonical must match the declared one.** A different choice is a finding only when it harms: the wrong page appears, the wrong country is shown, or a page that should stand alone is merged. If Google's choice is better for visitors, change the declaration instead.

## How it works

### Clustering first, selection second

1. Google clusters by content. Pages with the same main content end up together, whatever their canonicals say.
2. It then selects the representative from the signals of the cluster.

This order explains two frequent surprises. A canonical between two different pages is ignored, because they never form a cluster. And regional pages with identical text are merged even though each has a self-referencing canonical.

### Signals

| Signal | Strength | Note |
|---|---|---|
| 301/308 redirect | Strong | Also moves visitors |
| `rel="canonical"` in the HTML head or `Link` header | Strong | A hint. Ignored when it is implausible |
| Sitemap entry | Weak | Lists the preferred URL |
| Internal links | Contributes | Consistent links avoid conflicts |
| HTTPS | Preferred over HTTP | Not with an invalid certificate, or when https redirects to http |
| hreflang cluster membership | Contributes | See [international-seo.md](international-seo.md) |

Signals add up. Most wrong selections come from signals that contradict each other: the canonical names A, links and sitemap name B.

### What makes a declaration valid

- In the `head` of the HTML, or as an HTTP header. Google ignores it in the `body`. An element that does not belong in the head, such as a `div` or `img`, closes the head early, and everything after it counts as body.
- An absolute URL, without a fragment.
- Exactly one. Several different ones cancel each other out.
- Without `hreflang`, `lang`, `media` or `type` attributes on the same element.
- Present in the HTML response. JavaScript must not change it to another value.

## SEO implications

- Reports split across duplicates. Search Console assigns clicks to the canonical, so a page may "lose" traffic that its twin receives.
- Without a canonical tag nothing breaks by itself. Risk appears where variants exist: parameters, several hosts, print versions.
- A wrong canonical on a template can remove a whole section from search as quietly as noindex.
- Duplicates within a site are normal and carry no penalty.

## Common problems

| Problem | Signal | Root causes to test |
|---|---|---|
| All pages point to the home page or page 1 | `canonical_many_to_one` | Hard-coded tag in the template, SEO plugin default |
| Target redirects, fails, is noindex or blocked | `canonical_to_redirect`, `_error`, `_noindex`, `_blocked` | Template builds an old URL form |
| Chain or loop | `canonical_chain`, `canonical_loop` | Variants point to each other |
| Two canonicals | `canonical_multiple` | Theme and plugin both print one |
| Tag in the body | `canonical_outside_head` | Broken head, tag manager |
| Tag with http or the wrong host | `canonical_to_http`, `canonical_cross_domain` | Site address setting, staging host in production |
| Different content behind the canonical | `canonical_different_content` | Canonical used to push authority to another page |
| Canonical and noindex together | `directive_conflict` | Two plugins, two opinions |
| Relative canonical | `canonical_relative` | Works, but copies host and protocol faults. Low priority |

## Diagnostic method

1. **List the declarations** and check their targets.
   ```
   scripts/canonical/extract_canonicals.py --crawl crawl --out canonicals.csv
   scripts/canonical/check_canonicals.py --crawl crawl --fetch-targets 50
   ```
2. **Find real duplicates** by content, not only by title.
   ```
   scripts/metadata/find_duplicates.py --crawl crawl --field content
   ```
3. **Get Google's choice** for one URL per template: `google_canonical` and `user_canonical`.
   ```
   scripts/gsc/inspect_urls.py --site sc-domain:example.com --url-file samples.txt
   ```
4. **Compare the two pages** that Google relates: main text, title, hreflang, status, protocol, internal links.
5. **Count the votes.** For both URLs, note redirect, canonical, internal links, sitemap and hreflang. The contradiction is usually visible in this table.
6. **Judge harm** before you recommend anything.

### Root cause for the eight statuses

None of these statuses has one universal cause. Each row lists hypotheses and the test that separates them.

| Status | What it says | Hypotheses | Test that decides | Is it a problem? |
|---|---|---|---|---|
| **Duplicate without user-selected canonical** | Google chose another page of the cluster. This one declares nothing | Parameters, http or www variants, print pages, PDF copies | Open the Google-selected URL. Same content? | Only if this URL should be the representative |
| **Duplicate, Google chose different canonical than user** | A canonical is declared, Google disagrees | Conflicting links or sitemap. Pages too similar (regions, variants). Target weak, blocked or not crawlable. Hacked canonical | Table of votes, content similarity, target status | Yes, if the declared page is the better one |
| **Alternate page with proper canonical tag** | Works as declared | Parameters, mobile version, variants | Is the canonical target indexed and correct? | No. Unless the canonical was a mistake |
| **Excluded by 'noindex' tag** | noindex was found at the last crawl | Meta tag, header, plugin rule, JavaScript | `classify_indexability.py`, `curl -sI`, rendered HTML | Only if the page should be in search |
| **Page with redirect** | The URL redirects and is not indexed itself | Normal move, slash or protocol variant | Is the target indexed? | No. Remove it from sitemap and links |
| **Soft 404** | 200, but it looks like an error or an empty page | Empty listing, error template, sold-out page, blocked script | Rendered HTML, word count, message text | Yes, if the page has real content |
| **Crawled - currently not indexed** | Read, not kept | Duplicate that is not yet clustered, thin or templated content, site-wide value question, very new page | Compare with indexed siblings of the template | Depends on the page. Do not force it |
| **Discovered - currently not indexed** | Known, not fetched | Too many URLs, slow host, weak internal links, new site | Share per template, response times, logs | On templates that matter, yes |

Detailed procedures: [duplicate-no-user-canonical](troubleshooting/duplicate-no-user-canonical.md), [google-chose-different-canonical](troubleshooting/google-chose-different-canonical.md), [excluded-by-noindex](troubleshooting/excluded-by-noindex.md), [soft-404](troubleshooting/soft-404.md), [crawled-not-indexed](troubleshooting/crawled-not-indexed.md), [discovered-not-indexed](troubleshooting/discovered-not-indexed.md).

After a content fix Google may keep a page in its old cluster for up to two weeks.

## Tools

| Tool | Shows | Limit |
|---|---|---|
| URL Inspection, `inspect_urls.py` | Declared and Google-selected canonical | The live test cannot predict the selection |
| `check_canonicals.py` | Faults of declarations and targets | Knows nothing about Google's choice |
| `find_duplicates.py --field content` | Identical and near-identical main text | Raw HTML. Near duplicates are a hint, checked by a person |
| Page indexing report | Counts and examples per status | 1,000 examples per reason |

## Implementation

| Case | Recommended | Not recommended |
|---|---|---|
| http, www, slash and case variants | One permanent redirect | Canonical alone |
| Tracking and sort parameters | Canonical to the clean URL | noindex |
| Product in several categories | One product URL. Otherwise canonical to it | A canonical that changes with the path |
| Product variants | Canonical to the URL without the optional parameter. Own page if a variant has its own demand and content | One page per size |
| Pagination | Self-referencing canonical per page | All to page 1 |
| "View all" page exists | Only if it loads fast: canonical from the pages to it | |
| Regional pages in one language | Self-referencing canonicals plus hreflang, and real differences (prices, stock, address) | Canonical to one country |
| Translated pages | Self-referencing canonicals plus hreflang | Canonical to the original language |
| Location pages | Unique local content, else merge | Swapped place names |
| PDF and HTML copy | `Link: <https://example.com/guide/>; rel="canonical"` on the PDF | |
| Syndicated articles | The partner sets noindex on the copy | Cross-domain canonical |
| Two similar articles of your own | Merge, redirect the weaker one | Canonical between different texts |

```html
<head>
  <meta charset="utf-8">
  <title>Trail boot X2 | Example Shop</title>
  <link rel="canonical" href="https://www.example.com/products/trail-boot-x2">
</head>
```

Generate the canonical from the route or the database record. Never from the request URL, because that copies parameters and hosts. Code for WordPress, PHP, Next.js and server headers: [implementation/html-head.md](implementation/html-head.md), [implementation/php-wordpress.md](implementation/php-wordpress.md), [implementation/javascript-frameworks.md](implementation/javascript-frameworks.md).

Changing canonicals on a live site needs the owner's approval: a wrong template removes many pages at once.

## Validation

1. Re-crawl: one canonical per page, in the head, target returns 200 and is indexable.
2. Request a page with `?utm_source=test`, in upper case and with the other slash form: the canonical must not change.
3. After the next crawl, URL Inspection shows the wanted Google-selected canonical for the samples.
4. In the Performance report, clicks collect on the canonical URL and the variants fade.

## Troubleshooting

| Observation | Likely cause | Check |
|---|---|---|
| Google selects the http URL | https has a bad certificate, redirects to http, or links and sitemap use http | `check_host_variants.py` |
| Google selects a page of another site | Syndication, copied content, a server that answers for foreign hosts, or a hack | View the source as Googlebot, check the header |
| Canonical is right in the browser, missing in the report | JavaScript inserts it, or the head is broken | `extract_canonicals.py` on the raw HTML |
| German page is replaced by the Austrian one | Same language, same text | hreflang, plus real differences |
| Nothing changes after a fix | Not crawled yet | Last crawl date for both URLs |

## Prevention

- One function builds the preferred URL for links, canonical, sitemap and hreflang.
- Test per template: exactly one canonical, absolute, https, equal to the preferred URL.
- Deactivate canonical output in either the theme or the plugin, never run both.

Sources: [sources.md](sources.md), section "Canonicalization, redirects and status codes".
