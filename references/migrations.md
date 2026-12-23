# Site migrations

Read this for the background of any move: domain, HTTPS, URL structure, CMS, hosting, design or merger. The step-by-step procedure is [workflows/migration-audit.md](../workflows/migration-audit.md), the checklist to hand over is [templates/migration-checklist.md](../templates/migration-checklist.md).

## Contents

- [Concept](#concept)
- [How it works](#how-it-works): types, how Google processes a move, redirect map, Change of Address
- [SEO implications](#seo-implications)
- [Common problems](#common-problems)
- [Diagnostic method](#diagnostic-method)
- [Tools](#tools)
- [Implementation](#implementation)
- [Validation](#validation)
- [Troubleshooting](#troubleshooting)
- [Prevention](#prevention)

## Concept

A migration replaces addresses, content, templates or infrastructure while the site keeps running. Google has to learn the new state URL by URL. Losses come less from the move itself than from what changes unnoticed at the same time: missing pages, removed text, blocked crawling, wrong redirects.

**Principle: change one thing at a time.** Domain, design, CMS and texts in a single night make every later question unanswerable. If the business insists, the baseline and the tests must be better, and the plan must say so.

## How it works

### Types and their main risk

| Type | What changes | Main risk | Change of Address tool |
|---|---|---|---|
| Domain | Host of all URLs | Redirect gaps, reputation of the new domain | Yes |
| Subdomain to subdomain | Host | Same | Yes |
| Subdomain to directory | Host and path | Mapping | No, the target is a path |
| http to https | Protocol | Mixed content, loops, http canonicals | No |
| www and non-www | Host variant | Forgotten sitemaps and links | No |
| URL structure | Path | Pattern rules that catch too much | No |
| CMS or shop system | Templates, URLs, markup, often everything | Missing functions: noindex, canonicals, filters | Only if the host changes as well |
| Redesign, same URLs | Templates, links, content | Removed text and links, JavaScript | No |
| Hosting, CDN, server | IP, delivery | DNS, firewall, response time | No |
| International restructuring | Host or path per language | hreflang to old addresses | Only for host changes |
| Merger of several sites | Content and host | Mapping without equivalents | Yes, for each closed domain. Google advises moving one site at a time |

### How Google processes a move

1. It crawls the old URL, sees the permanent redirect and queues the new one.
2. It crawls the new URL, compares, and moves the signals.
3. It replaces the old URL in the index over time. During this phase both can appear.

A medium-sized site needs a few weeks for most pages. Large ones take longer, because every URL is processed individually. Fluctuations in this period are normal. Lasting losses of whole templates are not.

### Redirect map

- **One line per old URL**, decided by content, not by similar words in the address.
- Sources for old URLs: crawl, sitemaps, CMS export, Search Console (pages with clicks, 16 months), analytics landing pages, access logs, backlink export. A crawl alone misses the forgotten pages that still have links.
- Direct target: one hop, status 200, indexable.
- No equivalent: 404 or 410. Not the home page.
- Files count as well: PDFs and images with links or image traffic.
- Existing redirects must point to the final target.

### Change of Address

For moves between domains or subdomains that you own in Search Console. Prerequisites are working redirects and verified ownership of both sides. Submit every verified variant of the old domain. The tool does not include subdomains below the domain, so submit `www`, non-www and language subdomains one by one. The effect lasts 180 days. Do not chain moves. Keep the old domain and its redirects for at least one year, better as long as links bring visitors.

## SEO implications

- Permanent redirects lose no PageRank. Content that no longer exists loses its rankings all the same.
- Every move carries risk without a guaranteed gain. "Better URLs" alone do not justify it.
- Plan the date outside the high season and with developers available for at least a week after.

## Common problems

| Problem | Signal | Root causes to test |
|---|---|---|
| Traffic falls sharply on day one | Performance report | noindex or robots.txt from staging, redirects missing, server errors |
| Traffic falls over weeks | Performance report by template | Content removed, internal links removed, wrong mapping, slower pages |
| Many old URLs lead to the home page | `redirect_to_home` | Catch-all rule |
| Entries of the map do not work | `redirect_map_failure` | Rule order, encoding, slash, case |
| New pages show staging addresses | Canonicals, links, hreflang | Search and replace incomplete |
| Old URLs remain in the index | Page indexing report | robots.txt blocks the old site, temporary redirects |
| Tracking shows a drop, Search Console does not | GA4 against Search Console | Consent banner or tag missing on the new site |

## Diagnostic method

For a migration that has already happened and went wrong, work backwards:

1. **Separate measurement from reality:** clicks in Search Console against sessions in analytics.
2. **Date and template:** which day, which page types, which queries (brand or not)?
3. **Test the blockers on the new site:** robots.txt, noindex, status, canonical, hreflang.
   ```
   scripts/run_audit.py --url https://new.example.com --out-dir audit-new --audit-type migration
   ```
4. **Test the redirects** for the old URLs with clicks, most important first.
   ```
   scripts/redirects/validate_redirect_map.py --map redirect-map.csv
   ```
5. **Compare the state before with the state now:** titles, main text, links, markup.
   ```
   scripts/reporting/compare_crawls.py --before crawl-old --after crawl-new --map redirect-map.csv
   ```
6. **No old crawl available?** Use the last Search Console export for the URLs, a backup or web archive copies for the content.
7. **Compare losing pages with stable pages** of the same template. The difference is the hypothesis.
8. If nothing technical remains: search intent, competition, or an algorithm update at the same time. Say so instead of searching for a technical cause at any price.

Full playbook: [troubleshooting/migration-traffic-loss.md](troubleshooting/migration-traffic-loss.md).

## Tools

| Tool | Use |
|---|---|
| `crawl_site.py`, `run_audit.py` | Baseline before, test of staging, check after |
| `validate_redirect_map.py --offline` | Logic of the map before launch: loops, chains, duplicates, home page targets |
| `validate_redirect_map.py --staging-host` | Rules on staging |
| `compare_crawls.py --map` | Template by template comparison, old and new URL joined |
| `parse_robots.py --proposed` | robots.txt that will go live |
| Search Console | Both properties, sitemaps, Change of Address, Crawl Stats |

## Implementation

Pattern rules save work where only the host changes. One rule covers all paths, in one hop:

```nginx
server {
    listen 443 ssl;
    server_name old-example.com www.old-example.com;
    # certificate for the old domain must stay valid as long as the redirects exist
    return 301 https://www.new-example.com$request_uri;
}
```

Individual lines belong into a map, not into hundreds of `rewrite` rules. See [implementation/server-config.md](implementation/server-config.md).

**Staging:** password or IP allowlist. Its robots.txt and noindex must not be part of the deployment. Compare the files on the day itself.

**Rollback plan, written before the launch:** which observations trigger it (for example: more than 5% server errors for 30 minutes, orders impossible), who decides, how the old state returns (DNS, backup, release), until when it is possible. Undoing redirects after days creates new confusion for Google. After that point, repair forwards.

## Validation

- **Hour 0 to 2:** home page and one page per template: status, robots, canonical, robots.txt, sitemap, forms, purchase, tracking.
- **Day 1:** complete map tested, new crawl, no noindex, no staging address, Change of Address submitted, sitemaps submitted (new site, plus a list of the old URLs for some weeks).
- **Weeks 1 to 4:** indexed pages of both properties, 404 with visits, Crawl Stats, clicks by template.
- **Months 2 to 6:** remaining old URLs in the index, links from other sites updated, end-of-year check that redirects still exist.

## Troubleshooting

| Observation | Likely cause | Check |
|---|---|---|
| Change of Address rejects the move | Redirect of the home page missing or temporary, wrong property type | Pre-check message, `trace_redirects.py` |
| Old and new page both rank | Normal in the first weeks, or a 302 | Status, age |
| New site is crawled slowly | Response time, new host, many redirects | Crawl Stats of the new property |
| Rankings lost for images | Image URLs not redirected | Old image URLs from the log |
| Loss only in one country | hreflang points to old addresses | `check_hreflang.py` |

## Prevention

- Keep a complete crawl and Search Console exports from before each larger release.
- Make the redirect map part of the project plan, with an owner and a freeze date.
- No migration without a test on staging with the real map and the real robots.txt.

Sources: [sources.md](sources.md), section "Migrations and downtime".
