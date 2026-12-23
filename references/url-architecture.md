# URL structure and information architecture

Read this for URL design, parameters, slash and case variants, faceted navigation, pagination, category depth and internal linking structures.

## Contents

- [Concept](#concept)
- [How it works](#how-it-works): what makes two URLs different, parameters, hierarchy, pagination, facets
- [SEO implications](#seo-implications)
- [Common problems](#common-problems)
- [Diagnostic method](#diagnostic-method)
- [Tools](#tools)
- [Implementation](#implementation): patterns per page type
- [Validation](#validation)
- [Troubleshooting](#troubleshooting)
- [Prevention](#prevention)

## Concept

A URL is an identifier. To a crawler, two URLs that differ in one character are two pages until proven otherwise. URL architecture has two jobs: give every piece of content exactly one address, and arrange pages so that important ones are close to the start and related ones link to each other.

Changing URLs is expensive. A cleaner pattern alone is rarely a reason to change working URLs: every change costs redirects, recrawling and some risk.

## How it works

### What makes two URLs different

| Part | Same address? | Note |
|---|---|---|
| `HTTPS://Example.com` and `https://example.com` | Yes | Scheme and host ignore case |
| `:443` on https | Yes | Default port |
| `/a%7Eb` and `/a~b` | Yes | Unreserved characters need no encoding |
| `/a/../b` and `/b` | Yes | Dot segments are resolved |
| `#section` | Yes, for crawling | Fragments are not sent to the server. Do not use them for content |
| `/Boots` and `/boots` | **No** | Paths are case-sensitive |
| `/boots` and `/boots/` | **No** | Only the bare host is the same with and without slash |
| `?a=1&b=2` and `?b=2&a=1` | **No** | Order matters to a crawler |
| `http` and `https`, with and without `www` | **No** | Four addresses for one site |

Decide one form for each row marked "No", redirect the others, and use the chosen form in links, canonicals, sitemaps and hreflang.

### Parameters

| Category | Examples | Changes the content? | Default handling |
|---|---|---|---|
| Tracking | `utm_source`, `gclid`, `fbclid` | No | Canonical to the clean URL, never on internal links |
| Session | `sid`, `PHPSESSID` | No | Remove from URLs |
| Sort, view | `sort`, `order`, `view`, `per_page` | Order only | No crawlable link, or disallow |
| Filter | `color`, `size`, `brand`, `price` | Yes, a subset | Disallow, except combinations with demand |
| Pagination | `page`, `p`, `offset` | Yes | Crawlable, own canonical |
| Search | `q`, `s`, `query` | Yes, endless | Disallow |
| Variant | `variant`, `sku`, `variation` | Slightly | Canonical to the product, or an own URL if the variant sells on its own |
| Language, currency | `lang`, `currency` | Yes | Prefer paths for languages. One currency per URL |
| Action | `add-to-cart`, `replytocom` | Triggers something | Use a button or POST, never a link |
| Content ID | `id`, `product_id` | Yes | Fine, if there is one per page |

A parameter name only suggests its category. Open one example before you act.

### Hierarchy and depth

- Folder depth and click depth are different things. `/a/b/c/page` linked from the home page has click depth 1. Click depth is what influences discovery.
- Folders help people, and they let you segment reports, sitemaps and rules by section.
- **Flat** (everything two clicks away) works for small sites. On a large site it creates pages with hundreds of links and no context. **Deep** structures bury products behind pagination. The workable middle is hubs: category, subcategory, item, with links to siblings and to the parent.
- **Topic clusters ("silos")** are useful as related links within a topic. Strict isolation, where sections must not link to each other, has no basis in Google's documentation and hurts visitors.

### Pagination

Every page of a list needs its own URL and a canonical to itself. Page 2 is not a duplicate of page 1. `rel=next/prev` is no longer used by Google. Googlebot does not press "Load more", so the button must be a link, or crawlable page links must exist next to it.

### Faceted navigation

Ten filters with five values each can produce millions of combinations. Google recommends preventing the crawl of facets that need no indexing through robots.txt. Canonicals and nofollow are less effective in the long run, because the URLs still have to be crawled. Combinations without results must return 404.

## SEO implications

- **Crawling:** each unnecessary variation is a request that another page did not get. Noticeable from roughly tens of thousands of URLs.
- **Duplication:** variants split signals until Google has consolidated them, and Google may choose the variant you do not want.
- **Internal links:** links to variants or redirects weaken the message about the preferred URL.
- **Words in the URL** are a very small signal at best. They matter for people who read or share the link.

## Common problems

| Problem | Signal | Root causes to test |
|---|---|---|
| Page answers with and without slash | `url_variants` | Framework default, missing redirect rule |
| Upper-case duplicates | `url_variants` | Case-insensitive server (IIS), old links |
| Repeated folders `/en/en/en/` | `url_crawl_trap` | Relative links resolved against the current folder |
| Tracking parameters on internal links | `internal_tracking_links` | Campaign tags used in banners and menus |
| Parameter URLs indexable | `url_parameters_indexable` | No canonical, or a canonical that copies the parameters |
| Empty filter pages with 200 | `soft_404` | Template prints "0 results" with status 200 |
| Upper case, underscores, spaces, very long paths | `url_structure` | Old naming habits. Correct for new pages, do not change working URLs for it |
| Canonical of page 2 points to page 1 | `canonical_many_to_one`, items on later pages lose discovery | SEO plugin setting, own template code |

## Diagnostic method

1. **Test the host and the forms** of one inner page.
   ```
   scripts/redirects/check_host_variants.py --site https://example.com --sample https://example.com/services/resoling
   ```
2. **Group variants** in any URL list, for example a Search Console export.
   ```
   scripts/urls/normalize_urls.py --file gsc-pages.csv --variants
   ```
3. **Inventory parameters** and open one example of each unknown one.
   ```
   scripts/urls/detect_parameters.py --crawl crawl --out parameters.csv
   ```
4. **Measure sections.** Count states per directory. A directory with 90% canonicalized or noindexed URLs should not be linked so prominently.
   ```
   scripts/indexability/classify_indexability.py --crawl crawl --by-directory
   ```
5. **Check pagination and facets in the raw HTML:** is there an `<a href>` to page 2? Which filter links are crawlable?
6. **Decide per pattern**, not per URL. Write the decision as a table: pattern, purpose, state, control.

## Tools

`check_host_variants.py`, `normalize_urls.py` and `detect_parameters.py` from the toolkit. In Search Console, the page indexing report filtered by path. Access logs show which patterns Googlebot spends its requests on.

## Implementation

### Patterns per page type

| Page type | Pattern | Notes |
|---|---|---|
| Category | `/boots/hiking/` | Stable, without counts or dates |
| Product | `/products/trail-boot-x2` | One URL per product, whatever category led there |
| Variant | `/products/trail-boot-x2?color=brown` | Canonical to the URL without the optional parameter |
| Service | `/services/boot-resoling/` | One page per service, not per synonym |
| Location | `/locations/dublin/` | Needs content of its own: address, staff, hours, local work. Swapped place names are near duplicates |
| Service in a location | `/locations/dublin/boot-resoling/` | Only where the offer really differs |
| Article | `/guides/boot-care/` | A date in the path makes later updates awkward |
| Filter with demand | `/boots/hiking/waterproof/` | A curated page with own title and text, linked from the category |
| Internal search | `/search?q=` | Disallow |
| Language | `/de/`, `/fr-ca/` | See [international-seo.md](international-seo.md) |

Rules for new URLs: lower case, hyphens, words people understand, no file extensions, UTF-8 percent-encoded where the language needs it, one trailing-slash style.

### Facet links that crawlers do not follow

Block the parameters in robots.txt, and do not print links for combinations nobody should land on:

```html
<form action="/boots/hiking/" method="get">
  <label><input type="checkbox" name="filter" value="waterproof"> Waterproof</label>
  <button type="submit">Apply</button>
</form>
```

### Pagination that works without JavaScript

```html
<a href="/boots/hiking/?page=2" class="load-more">Load more</a>
```

The script may intercept the click and append items. The link keeps working for crawlers and when the script fails.

Server rules for case, slash and host: [implementation/server-config.md](implementation/server-config.md).

## Validation

- `check_host_variants.py` reports no failed check.
- Each decided pattern shows the intended state in a new crawl.
- Links in templates, canonicals, sitemaps and hreflang all use the same form.
- In the logs, the share of Googlebot requests to the blocked patterns falls within days, because robots.txt works quickly.

## Troubleshooting

| Observation | Likely cause | Check |
|---|---|---|
| Slash redirect loops | Web server adds the slash, application removes it | `trace_redirects.py`, one layer at a time |
| Canonical contains tracking parameters | Template prints the request URL | View the source with `?utm_source=test` |
| Items on page 5 and later are never crawled | Pagination links only 1, 2, 3 and "last" | Add links to more pages, or split the category |
| Google indexes filters although they are canonicalized | Content differs enough to count as an own page | Disallow or noindex, not canonical |
| Non-Latin URLs look broken in reports | Percent-encoding | `normalize_urls.py` shows they are the same |

## Prevention

- Approve URL patterns before development, with the table of patterns as the specification.
- Create URLs in one helper function that applies slash, case and language rules, and use it for links, canonical, sitemap and hreflang.
- Add a test: every internal link must be equal to the canonical of its target.

Sources: [sources.md](sources.md), section "Sitemaps, URLs, links and facets".
