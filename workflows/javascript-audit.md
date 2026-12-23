# Workflow: JavaScript SEO audit

Read this for "compare raw HTML and rendered DOM", for single-page apps, and for sites on React, Next.js, Angular, Vue, Nuxt or Gatsby. Background: [javascript-seo.md](../references/javascript-seo.md).

## Checklist

```
- [ ] 1  One URL per template, plus one missing URL
- [ ] 2  Raw HTML saved
- [ ] 3  Rendered DOM saved
- [ ] 4  Directives and canonical identical in both
- [ ] 5  Main text, headings and links compared
- [ ] 6  Metadata and structured data compared
- [ ] 7  Status codes for missing and moved pages
- [ ] 8  Blocked or failing resources
- [ ] 9  What Google stored (URL Inspection)
- [ ] 10 Cause per template, rendering recommendation
```

## Steps

1. **Choose templates.** Home, listing, detail, article, filter or search, page 2 of a list, and one invented address. Save them in `templates.txt`.

2. **Compare.** The script opens a local Chromium-based browser with an empty profile, which runs the scripts of the site.

   ```
   scripts/rendering/compare_rendered.py --url-file templates.txt --save-dom dom --format json --out rendering.json
   ```

   No browser on this machine: save both versions by hand (`curl` for the raw HTML, DevTools "Copy outerHTML" for the DOM), then:

   ```
   scripts/rendering/compare_rendered.py --raw-file raw.html --rendered-file rendered.html --base-url https://example.com/products/trail-boot-x2
   ```

3. **Judge the difference**, most serious first:

| Difference | Meaning | Priority |
|---|---|---|
| noindex only in the raw HTML | Google may skip rendering, the page can stay out | Highest |
| noindex or another canonical only after rendering | Directive appears late or by mistake | High |
| Main text or links only after rendering | Depends on rendering. Works in Google, usually not for other crawlers | Medium to high |
| Title and description only after rendering | Google can use them, previews and other services do not | Medium |
| Structured data only after rendering | Works, but late. Risky for price and stock | Medium |
| Small differences: counters, recommendations | Normal | None |

4. **Status codes.** The invented address must return 404, a moved one 301.

   ```
   scripts/redirects/check_status.py --url https://example.com/products/does-not-exist-4711
   ```

5. **Links.** Controls without an address are invisible to crawlers.

   ```
   scripts/links/extract_links.py --url-file templates.txt --uncrawlable
   ```

6. **Resources.** The audit reports blocked scripts and styles. For APIs on other hosts, test robots.txt there.

7. **Google's view.** For two templates: live test in URL Inspection (screenshot, HTML, failed resources), and "View crawled page" for the stored version. Without property access, the Rich Results Test shows the rendered HTML too.

8. **Find the cause in the code** if a repository is available: rendering mode of the route, data fetching in the browser or on the server, where metadata is set, `Suspense` and `loading` files, router links, handling of missing data.

9. **Recommend per template**, not for the whole site:

| Template | Usual recommendation |
|---|---|
| Rarely changing content | Static generation |
| Content with changing data | Server rendering or static with regeneration |
| Logged-in area | Rendering in the browser is fine |
| Filters and sorting | Server for the base page, browser for the rest |

   Code: [javascript-frameworks.md](../references/implementation/javascript-frameworks.md).

## Limits to state

- The local browser is not Googlebot: no 2 MB limit on the first fetch, other timing, no robots.txt.
- Content behind a click or a login is in neither version.
- A page that works in the comparison can still fail for Google if the API blocks its IP addresses. Only the live test shows that.

## Answer

Per template: what is missing in the raw HTML (word count, links, directives), what follows from it, cause in the code or as a hypothesis, recommended rendering mode, effort, how to check. Name templates that are fine as well.
