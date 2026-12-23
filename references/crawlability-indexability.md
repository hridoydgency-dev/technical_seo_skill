# Crawlability and indexability

Read this for robots.txt, meta robots, X-Robots-Tag, index bloat, crawl waste, and for deciding how a URL should be kept in or out of search.

## Contents

- [Concept](#concept)
- [How it works](#how-it-works): robots.txt, robots meta and header, how the controls interact, access and staging
- [SEO implications](#seo-implications)
- [Decision tree: which control for which URL](#decision-tree-which-control-for-which-url)
- [Common problems](#common-problems)
- [Diagnostic method](#diagnostic-method)
- [Tools](#tools)
- [Implementation](#implementation)
- [Validation](#validation)
- [Troubleshooting](#troubleshooting)
- [Prevention](#prevention)

## Concept

Two separate questions: may a crawler *fetch* the URL, and may it *appear* in search?

- robots.txt answers the first. It does not hide a URL from search and is no access control.
- `noindex` answers the second, and works only if the crawler may fetch the page.
- A login answers both, for everyone.

Most serious mistakes in this area come from using one control for the job of another.

## How it works

### robots.txt

- One file per protocol, host and port. `https://www.example.com/robots.txt` says nothing about `https://example.com`.
- **One group applies.** The most specific matching `User-agent` wins, groups for the same agent are merged, and a specific group never adds the rules of `*`. Adding a `Googlebot` group therefore switches off all `*` rules for Googlebot.
- **The longest matching path wins.** On a tie, allow wins. The order of lines does not matter.
- `*` matches any characters, `$` anchors the end. Paths are case-sensitive and match from the start, so `Disallow: /shop` also blocks `/shopping-guide`.
- Google reads `user-agent`, `allow`, `disallow` and `sitemap`. It ignores `crawl-delay` and `noindex` there. Bing honours `crawl-delay`.
- AdsBot ignores the `*` group and must be named. User-triggered fetchers generally ignore the file.
- The file is cached for up to 24 hours and read up to 500 KiB.

| Response for robots.txt | Google's behaviour |
|---|---|
| 200 | Rules apply |
| 404 and other 4xx except 429 | No restrictions, everything may be crawled |
| 5xx, 429, timeout, DNS failure | Crawling of the host stops for 12 hours, then the last good copy is used for up to 30 days |
| Redirect | Followed for at least 5 hops, then treated as 404 |

An unreachable robots.txt can stop the crawl of a whole site. Treat it as critical.

| Rule | `/shop?sort=price` | `/shop/boots` | `/shopping` | `/files/a.pdf` |
|---|---|---|---|---|
| `Disallow: /shop` | blocked | blocked | blocked | allowed |
| `Disallow: /shop/` | allowed | blocked | allowed | allowed |
| `Disallow: /*?sort=` | blocked | allowed | allowed | allowed |
| `Disallow: /*.pdf$` | allowed | allowed | allowed | blocked |

### Robots meta tag and X-Robots-Tag

- Same rules, two places: `<meta name="robots" content="noindex">` for HTML, the `X-Robots-Tag` header for every file type, PDFs and images included.
- Tokens Google reads in the meta tag: `robots`, `googlebot`, `googlebot-news`. The header may name an agent before the rules: `X-Robots-Tag: otherbot: noindex` does not concern Google.
- Google combines all sources. When rules conflict, the more restrictive one applies. A forgotten header beats a correct meta tag.
- Google honours a robots meta tag in the body, too, for example one injected through user content.

| Directive | Effect |
|---|---|
| `noindex` | Not shown in search |
| `nofollow` | Links on the page are not followed. Rarely right for a whole page |
| `none` | `noindex, nofollow` |
| `nosnippet`, `max-snippet:0` | No text snippet, and no direct input for AI Overviews and AI Mode |
| `max-snippet:N`, `max-image-preview:large`, `max-video-preview:N` | Preview limits |
| `noimageindex` | Images on the page are not indexed |
| `notranslate` | No translation offered in results |
| `unavailable_after: DATE` | Not shown after that date |
| `indexifembedded` | With `noindex`: content may be indexed when embedded elsewhere |
| `all`, `index`, `follow` | Default, no effect |
| `noarchive`, `nocache`, `nositelinkssearchbox` | No longer used by Google |

Anything else, such as `no-index` or `noindex;nofollow`, is ignored. The page then stays eligible, which nobody notices without a check.

### How the controls interact

| Combination on one URL | What happens | Do this |
|---|---|---|
| Disallow + noindex | noindex is never read, the bare URL can stay indexed | Allow crawling until the page is gone, then decide |
| Disallow + canonical | The canonical is never read | Allow crawling, or redirect |
| Disallow + redirect | The redirect is never seen, signals stay on the old URL | Never block redirected URLs |
| noindex + canonical to another URL | Two contradicting instructions, outcome undefined | Canonical for duplicates, noindex for pages that should not appear |
| noindex + sitemap entry | The sitemap asks for what the page forbids | Remove it from the sitemap |
| noindex removed by JavaScript | Google may skip rendering when the HTML says noindex | Decide on the server |
| Canonical to a URL that is blocked, noindex, 404 or redirecting | The target cannot serve as representative | Point to a 200, indexable URL |
| 200 + "not found" text | Soft 404 | Return 404 or 410 |
| 401 or 403 | Treated like 404: content does not exist | Right for private pages, wrong when a firewall causes it |
| 404 or 410 + noindex | The status decides | No extra directive needed |

### Access and staging

A staging site needs a password (HTTP authentication) or an IP allowlist. With robots.txt alone its URLs can still be indexed, and the blocking file tends to be deployed to production one day. Both accidents are common, so check for them in every migration.

## SEO implications

- A wrong rule in robots.txt or one noindex in a template can remove a site section within days. These are the cheapest outages to cause and to fix.
- Endless low-value URLs lower the average value of the site's inventory and use crawl capacity. This matters on large sites. On small ones it is a tidiness topic.
- Blocking CSS or JavaScript changes what Google renders and can hide content that depends on it.
- Removing a page from the index is not a loss by itself. Judge it by the traffic and purpose of the page.

## Decision tree: which control for which URL

```
Should people find this URL in search?
|
+-- Yes: return 200, allow crawling, no noindex, self-referencing canonical,
|        at least one internal link, sitemap entry
|
+-- No
    |
    +-- Content has moved ............... 301 or 308 to the closest equivalent
    +-- Content is gone ................. 404 or 410, remove links and sitemap entry
    +-- Copy that visitors still need ... rel=canonical to the main URL
    +-- Useful to visitors, not search .. noindex, and keep it crawlable
    +-- Private ......................... login. Never robots.txt
    +-- Endless combinations ............ robots.txt disallow plus no crawlable links
        (sort, filter, calendar)          Already indexed? noindex first, block later
```

| URL type | Default choice | Exception |
|---|---|---|
| Internal search results | Disallow, no links | Already indexed: noindex until gone |
| Filter and sort combinations | Disallow the parameters | A few combinations with real demand get their own static landing page |
| Paginated lists | Index, own canonical per page | None. Do not canonicalize page 2 to page 1 |
| Tracking parameters | Canonical to the clean URL | Do not use them on internal links at all |
| Session IDs in URLs | Remove from URLs, use cookies | Canonical while that is being built |
| Cart, checkout, account | noindex or login | Disallow is acceptable if they were never indexed |
| Tag pages with one or two items | Merge or remove | Keep tags that work as real topic pages |
| Thank-you and campaign pages | noindex | |
| PDF copies of HTML pages | `X-Robots-Tag: noindex`, or a canonical in the `Link` header | PDF is the main version |

## Common problems

| Problem | How it shows | Root causes to test |
|---|---|---|
| Site blocked | `robots_blocks_site`, all URLs "Blocked by robots.txt" | Staging file deployed, maintenance rule left behind |
| Noindex on a template | A whole directory leaves the index | CMS setting, SEO plugin rule, header from server or CDN |
| Directive never seen | "Indexed, though blocked by robots.txt" | Disallow and noindex combined |
| Index bloat | Far more indexed URLs than pages that matter | Facets, tags, parameters, internal search |
| Crawl trap | URLs grow without new content | Calendars, relative links that repeat folders, filter combinations |
| Soft 404 | "Soft 404" status | Empty category, error template with 200, very little text |
| Crawl waste | Logs show most hits on parameters | Links to sort and filter URLs |
| Ignored directive | Page stays indexed | Misspelled value, wrong agent token |

## Diagnostic method

1. **Classify a representative set.** Take it from a crawl, or from the list of URLs that worry you.
   ```
   scripts/indexability/classify_indexability.py --url-file not-indexed.csv --out states.csv
   scripts/indexability/classify_indexability.py --crawl crawl --by-directory
   ```
2. **Group by state and by template**, not by URL. One cause usually explains one group.
3. **Find the source of a directive.** Compare the meta tag with the header. A noindex only in the header comes from the server, the CDN or a plugin that sends headers.
   ```
   curl -sI https://example.com/page
   ```
4. **Test robots.txt as Google reads it**, with the URLs that matter.
   ```
   scripts/robots/parse_robots.py --site https://example.com --test-file important-urls.txt
   ```
5. **Inventory the parameters** before you block any. Open one example of each.
   ```
   scripts/urls/detect_parameters.py --crawl crawl
   ```
6. **Compare with intent.** Ask the owner which groups should be in search. A noindex is a fault only if the page was meant to appear.
7. **Check the history.** When did the group leave the index, and what was released then?
8. **State the root cause at its layer:** CMS setting, plugin, template, server, CDN. The recommendation must name that layer.

## Tools

| Tool | Use |
|---|---|
| `scripts/robots/parse_robots.py` | Group and longest-match logic like Google's, AI and search crawler access, effect of a proposed file |
| `scripts/indexability/classify_indexability.py` | State per URL with reasons and conflicts |
| `scripts/urls/detect_parameters.py` | Parameter inventory with advice per category |
| Search Console: robots.txt report, URL Inspection live test | Google's own fetch of the file and of a page |
| Search Console: Removals | Hides a URL for about six months. A stopgap, not a fix |

## Implementation

A robots.txt for a shop, with the reason for every block:

```robots
User-agent: *
# Sort and filter combinations create endless URLs
Disallow: /*?sort=
Disallow: /*&sort=
Disallow: /*?filter=
Disallow: /*&filter=
# Internal search results
Disallow: /search
# Cart and account hold nothing to index
Disallow: /cart
Disallow: /account

Sitemap: https://www.example.com/sitemap.xml
```

Test the new file against important URLs *before* anyone deploys it:

```
scripts/robots/parse_robots.py --site https://example.com --proposed new-robots.txt --test-file important-urls.txt
```

noindex for PDF files, in Nginx:

```nginx
location ~* \.pdf$ {
    add_header X-Robots-Tag "noindex" always;
}
```

More recipes with rollback steps: [implementation/robots-and-sitemaps.md](implementation/robots-and-sitemaps.md), [implementation/server-config.md](implementation/server-config.md), [implementation/php-wordpress.md](implementation/php-wordpress.md).

These are proposals for the owner. Never change robots.txt or noindex on a live site without explicit approval.

## Validation

- Fetch the changed file or page yourself and classify again: the state must be the intended one for the example URLs *and* unchanged for the rest of the template.
- Use the URL Inspection live test for one URL per template.
- For removals, watch the count under "Excluded by 'noindex' tag" rise before you block crawling.
- For unblocked sections, watch Crawl Stats and the page indexing report for two to four weeks.

## Troubleshooting

| Observation | Likely cause | Check |
|---|---|---|
| noindex in the HTML, page still indexed | robots.txt blocks it, or no crawl since the change | `parse_robots.py`, last crawl date |
| No noindex in the source, report says noindex | Header, or a tag added by JavaScript | `curl -sI`, `compare_rendered.py` |
| robots.txt looks right, URL is blocked | Another group applies, or another host's file | `--agent Googlebot-Image`, check protocol and host |
| "Indexed, though blocked by robots.txt" | Links point to a blocked URL | Decide: allow plus noindex to remove, or accept the bare URL |
| Search Console shows an old robots.txt | Cache of up to 24 hours | Request a recrawl in the robots.txt report |
| Rules work for Google, not for another crawler | Leniency of Google's parser, or a crawler that ignores the file | Fix typing errors. Block hostile bots at the firewall |

## Prevention

- Put robots.txt, headers and meta robots of key templates into automated checks. `classify_indexability.py --url-file key-pages.txt --expect-indexable` returns exit code 1 as soon as one of them cannot be indexed.
- Generate robots.txt per environment instead of copying files between them.
- Review the parameter inventory once per quarter and after every new filter feature.

Sources: [sources.md](sources.md), section "Robots.txt and robots meta".
