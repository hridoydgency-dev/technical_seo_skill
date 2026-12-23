# Search engine fundamentals

Read this to decide which stage of search a problem belongs to, to explain a status, or to judge a question about crawl budget, titles or snippets.

## Contents

- [Concept](#concept)
- [How it works](#how-it-works): distinctions, Googlebot, crawl scheduling, directives and signals, titles and snippets
- [SEO implications](#seo-implications)
- [Common problems](#common-problems)
- [Diagnostic method](#diagnostic-method): find the failing stage
- [Worked scenarios](#worked-scenarios)
- [Tools](#tools)
- [Implementation](#implementation)
- [Validation](#validation)
- [Troubleshooting](#troubleshooting)
- [Prevention](#prevention)

## Concept

A URL passes through stages. Assign the problem to a stage first: each stage has its own evidence and its own fixes, and a fix at the wrong stage changes nothing.

| Stage | Question | Evidence that answers it | Typical blocker |
|---|---|---|---|
| Discovery | Does Google know the URL? | URL Inspection: sitemaps, referring page. Verified log entries | No crawlable link, URL exists only in a click handler |
| Crawling | Was it fetched, and what came back? | Last crawl date, page fetch state, Crawl Stats, logs | robots.txt, 5xx, login, firewall, low demand |
| Rendering | Does the rendered page hold the content? | Rendered HTML in the live test, `compare_rendered.py` | Blocked or failing script, content that needs a click |
| Canonicalization | Which URL represents the duplicates? | Google-selected canonical | Conflicting signals, near-identical pages |
| Indexing | Was it kept? | Page indexing status | noindex, soft 404, little value of its own |
| Serving | Is it shown? | Performance report: impressions by page and query | Relevance, competition, snippet rules |

Google states that crawling, indexing and serving are never guaranteed, even for pages that meet every requirement. Never promise any of them.

## How it works

### Distinctions that decide the diagnosis

| Pair | Difference | Why it matters |
|---|---|---|
| Discovery / crawling | A known URL waits until crawl capacity and demand allow a visit | "Discovered - currently not indexed" is a crawl question, not a content verdict on that page |
| Crawling / indexing | Crawling reads the page, indexing stores it. robots.txt controls the first, noindex the second | A blocked URL can still be indexed without content |
| Crawled / indexed | Google may read a page and decline to keep it | "Crawled - currently not indexed" needs a comparison with indexed siblings, not more crawling |
| Indexability / indexation | Indexability is a property you can test. Indexation is Google's decision, visible only in Search Console | Scripts report "indexable", never "indexed" |
| Canonicalization / redirection | A canonical is a hint and leaves both URLs reachable. A redirect moves everyone | Use a redirect when nobody needs the old URL |
| Ranking / eligibility | Technical work makes a page eligible. It does not make it relevant | Do not forecast positions from technical fixes |

**The minimum for indexing** is short: Googlebot is not blocked, the page returns 200, and it has indexable content.

### Googlebot

- Googlebot Smartphone makes most requests, Googlebot Desktop a minority. Both obey the same robots.txt token `Googlebot`, so they cannot be controlled separately there.
- It fetches the first **2 MB** of an HTML, CSS or JavaScript file, measured uncompressed, and the first 64 MB of a PDF. The rest is ignored, so a huge inline JSON block can push content or links past the limit.
- It renders pages with a recent Chrome, without cookies or storage from earlier pages, and does not click or scroll.
- It crawls mainly from US addresses and sends no `Accept-Language` header.
- The user agent string proves nothing. Verify by IP: see [log-file-analysis.md](log-file-analysis.md).

### Crawl scheduling, capacity and demand

- **Capacity** is what the host tolerates. Fast, healthy responses raise it; slow responses, 5xx and 429 lower it.
- **Demand** is what Google wants: how many URLs it believes exist (perceived inventory), how popular they are, how stale the stored copy is.
- Crawl budget is a topic for sites with roughly a million pages, for 10,000 pages or more that change daily, or for sites where many URLs stay "Discovered - currently not indexed". On a 300-page site, blame something else first.
- Two levers work: serve faster, and shrink the perceived inventory (duplicates, facets, endless parameters). noindex does not save crawling, because the page must be fetched to see it.

### Directives, signals and ignored input

| Kind | Examples | Effect |
|---|---|---|
| Directive | robots.txt `Disallow`, `noindex`, `nosnippet`, login | Obeyed, if the crawler can read it |
| Strong canonical signal | 301/308 redirect, `rel="canonical"` | Usually followed, can be outvoted |
| Weak signal | Sitemap entry, 302/307, internal links, accurate `lastmod` | Adds weight |
| Ignored by Google | `priority`, `changefreq`, `crawl-delay`, meta keywords, `noindex` in robots.txt, `rel=next/prev` | None. Do not bill time for them |

### Titles and snippets

- Google builds the title link from the `title` element, the main visual heading, `h1`, `og:title`, other prominent text, anchor text of links to the page and WebSite markup. Half-empty, outdated or boilerplate titles are the usual reason for a rewrite.
- There is no length limit. Long titles are cut to the device width. The 70-character check in the toolkit is a working rule, not a Google rule.
- Snippets come mainly from the page text and change with the query. The meta description is used when it describes the page better. It is not a ranking factor.

## SEO implications

- Effort spent at a late stage is wasted when an earlier stage fails: rewriting a page that is blocked by robots.txt cannot help.
- Many Search Console statuses are correct behaviour. "Page with redirect" and "Alternate page with proper canonical tag" need no action for URLs that are meant to be redirected or canonicalized.
- A page can be indexed and still get no impressions. That is a relevance question, not a technical fault.

## Common problems

| Problem | Stage | Usual root cause | Next step |
|---|---|---|---|
| Google does not know the URL | Discovery | No `<a href>` link, not in a sitemap | [technical-crawling.md](technical-crawling.md) |
| Known for weeks, never crawled | Crawling | Slow host, too many low-value URLs, weak internal links | [troubleshooting/discovered-not-indexed.md](troubleshooting/discovered-not-indexed.md) |
| Crawled, not kept | Indexing | Duplicate, thin or soft 404 content on a template | [troubleshooting/crawled-not-indexed.md](troubleshooting/crawled-not-indexed.md) |
| Another URL is shown | Canonicalization | Parameters, http/https, swapped regional pages | [canonicalization.md](canonicalization.md) |
| Text missing from the index | Rendering | Script fails, content after interaction | [javascript-seo.md](javascript-seo.md) |
| HTML over 2 MB (`html_too_large`) | Crawling | Inline JSON of a framework, embedded images as data URLs, endless lists | Move the data out of the HTML, load it when needed |
| Title in search differs from the page | Serving | Boilerplate, half-empty or outdated title | [troubleshooting/duplicate-titles.md](troubleshooting/duplicate-titles.md) |
| Title is cut off (`title_long`) | Serving | The important words come last | Put them first. Low priority |

## Diagnostic method

Work from the first stage to the last and stop at the first failure. The later stages cannot be judged before it is fixed.

1. **Eligibility.** Classify the URL. This covers status, robots.txt, noindex and canonical in one step.
   ```
   scripts/indexability/classify_indexability.py --url https://example.com/page
   ```
2. **Google's view.** Read the index status through URL Inspection, in the interface or with a token.
   ```
   scripts/gsc/inspect_urls.py --site sc-domain:example.com --url https://example.com/page
   ```
3. **Discovery.** If the status is "URL is unknown to Google", check internal links and sitemaps.
   ```
   scripts/links/extract_links.py --crawl crawl --to https://example.com/page
   ```
4. **Crawling.** Compare the last crawl date with the date of the change in question. A page last crawled before the fix still shows the old state.
5. **Rendering.** If the content depends on scripts, compare raw HTML and rendered DOM.
   ```
   scripts/rendering/compare_rendered.py --url https://example.com/page
   ```
6. **Canonicalization.** Compare the declared and the Google-selected canonical.
7. **Indexing.** Compare the page with a sibling of the same template that is indexed: unique text, internal links, age, demand.
8. **Serving.** Filter the Performance report by page. Impressions without clicks point to position or snippet, no impressions to relevance.

Record the stage and the evidence before you write any recommendation.

## Worked scenarios

**A new service page is not on Google after two weeks.** Classification says indexable. URL Inspection says "URL is unknown to Google". The page is linked only from a slider that uses `onclick`. Stage: discovery. Fix: a normal link from the services page. Requesting indexing alone would hide the cause.

**A product page is indexed with an old price.** The last crawl was before the price change, and the server sends the same `Last-Modified` date for every page. Stage: crawling. Fix: correct `Last-Modified`, `ETag` and sitemap `lastmod`. Not a rendering problem.

**4,000 of 5,000 tag pages are "Crawled - currently not indexed".** They hold one or two posts each. Stage: indexing, working as intended. The question is not how to index them but whether they should exist.

**`robots.txt` blocks `/search/`, yet `/search?q=boots` appears in results without a description.** Stage: crawling is blocked, indexing is not. To remove it, allow crawling and serve noindex. Blocking alone keeps the noindex invisible.

**Impressions are stable, clicks fell by a third.** All stages work. Look at positions, search features and title links before you touch the site.

## Tools

| Need | Tool | Free alternative or limit |
|---|---|---|
| Google's stored view of one URL | URL Inspection in Search Console | Needs access to the property |
| The same for up to 2,000 URLs a day | `scripts/gsc/inspect_urls.py` | Needs an OAuth token |
| Eligibility at scale | `scripts/run_audit.py`, `scripts/indexability/classify_indexability.py` | Free. Sees the raw HTML only |
| Crawl capacity and host health | Crawl Stats report | Root-level properties. Meant for sites over about 1,000 pages |
| What Googlebot really requested | `scripts/logs/analyze_logs.py` | Needs server or CDN logs |

## Implementation

Conditional requests save bandwidth on both sides and let Google revisit more pages. The server compares the validators and answers without a body when nothing changed:

```http
GET /guides/boot-care HTTP/1.1
If-None-Match: "a1b2c3"

HTTP/1.1 304 Not Modified
ETag: "a1b2c3"
```

The validator must change when the main content changes, and only then. A timestamp of the current request is worse than none.

A title template that avoids boilerplate, half-empty output and stale years:

```html
<title>Trail boot repair: prices and turnaround | Example Workshop</title>
<meta name="description" content="Resoling from 45 euros, usually ready in five working days. See prices per boot type and how to send your pair.">
```

Recipes for servers, templates and frameworks are in the [implementation library](implementation/html-head.md).

## Validation

- Repeat the step that failed, on the same URL and with the same tool.
- Use the live test for the current page and the indexed view for what Google stored. They differ until the next crawl.
- Allow for the delay: a new crawl can take days to weeks. Record the date of the fix, so that "not fixed yet" and "not crawled yet" stay apart.
- For titles, wait until the last crawl date is later than the change before you judge.

## Troubleshooting

| Observation | Check | Likely reading |
|---|---|---|
| Live test passes, status stays "not indexed" | Last crawl date | Google has not processed the change |
| `site:` search does not list the page | URL Inspection | `site:` is not a complete list. Only URL Inspection settles it |
| Indexed, but only the URL is shown | robots.txt | Indexed without content because crawling is blocked |
| Status differs between two properties | Property type and path | A URL-prefix property sees only its own part |
| Crawl rate dropped overnight | Response times, 5xx and 429 in Crawl Stats, then deployments | Capacity fell. More sitemaps will not help |

## Prevention

- Keep a list of ten to thirty important URLs, at least one per template, and check them after every release with `classify_indexability.py --url-file key-pages.txt --expect-indexable`.
- Track the ratio of indexed to intended pages per template, not the total number of indexed URLs.
- Write the intended state (index, noindex, redirect, canonical) into the specification of every new template.

Sources: [sources.md](sources.md), sections "Crawling, Googlebot and crawl budget", "Titles, snippets, images and accessibility" and "Search Console and APIs".
