# Core Web Vitals and performance

Read this for LCP, INP, CLS, server response time, PageSpeed Insights, Lighthouse and CrUX data, and for performance fixes with code.

## Contents

- [Concept](#concept)
- [How it works](#how-it-works): metrics and thresholds, field and lab, the critical path
- [SEO implications](#seo-implications)
- [Common problems](#common-problems)
- [Diagnostic method](#diagnostic-method): per metric
- [Tools](#tools)
- [Implementation](#implementation): LCP, INP, CLS, server, fonts, third parties
- [Validation](#validation)
- [Troubleshooting](#troubleshooting)
- [Prevention](#prevention)

## Concept

Core Web Vitals describe three experiences of real visitors: how soon the main content appears (LCP), how quickly the page reacts (INP), and whether it jumps (CLS). **Field data decides whether a page passes. Lab data explains why it does not.** A Lighthouse score of 45 with passing field data is no SEO problem. A score of 95 with failing field data is one.

## How it works

### Metrics and thresholds

| Metric | Measures | Good | Poor | Type |
|---|---|---|---|---|
| **LCP** Largest Contentful Paint | Largest text block or image in the viewport is shown | ≤ 2.5 s | > 4.0 s | Core, field and lab |
| **INP** Interaction to Next Paint | Slowest reactions to clicks, taps and keys during the visit | ≤ 200 ms | > 500 ms | Core, field only |
| **CLS** Cumulative Layout Shift | Unexpected movement, largest burst | ≤ 0.1 | > 0.25 | Core, field and lab |
| FCP First Contentful Paint | First text or image | ≤ 1.8 s | > 3.0 s | Supporting |
| TTFB Time to First Byte | Redirects, connection and server time until the response starts | ≤ 0.8 s | > 1.8 s | Supporting, part of LCP |
| TBT Total Blocking Time | Main thread blocked between FCP and interactive | ≤ 200 ms | > 600 ms | Lab, a stand-in for INP |
| Speed Index | How quickly the visible area fills | ≤ 3.4 s | > 5.8 s | Lab |

Lab limits apply to the mobile test. The desktop test is stricter. The assessment uses the **75th percentile**: 75 of 100 visits must be at least that good. All three core metrics must be good. If INP has too little data, LCP and CLS decide.

### Field and lab data

| | Field (CrUX) | Lab (Lighthouse) |
|---|---|---|
| Who | Real Chrome users who share statistics, no iOS | One simulated visit on a slow phone |
| Period | Previous 28 days, moving window | Now |
| Interactions | Yes, INP | No, TBT only |
| Use | Judge, set priorities, prove an effect | Find causes, compare before and after |
| Traps | Small pages have no data. Values describe the past | Varies from run to run. Use the median of several |

- **URL or origin:** a page with too little traffic has no data of its own. PageSpeed Insights then shows the origin. Never present origin data as the value of a page.
- CrUX leaves out pages that are noindex or do not return 200, drops query strings, and counts route changes in a single-page app for the landing page.
- After a fix, the 28-day value needs four weeks to show the full effect.

### The critical path

Request → redirects → DNS, TCP, TLS → server → HTML → CSS (blocks rendering) and synchronous scripts (block parsing) → first paint → LCP resource → paint. Each step waits for the one before. Shorten the path that the LCP element is on. Everything else is secondary for LCP.

## SEO implications

- Core Web Vitals are used by Google's ranking systems, but relevance dominates. Good values guarantee nothing. Never promise a ranking effect.
- The Lighthouse *score* is not used in search. Nor is the gap between 95 and 100 worth an hour of work.
- Server time also limits crawling: slower responses, fewer pages.
- The clearest benefit is usually business: fewer abandoned visits. Measure that with the site's own analytics, do not quote other companies' numbers.

## Common problems

| Problem | Metric | Root causes to test |
|---|---|---|
| Hero image starts late | LCP | `loading="lazy"` on it, CSS background, slider script, low priority |
| Slow first byte | TTFB, LCP | No page cache, slow queries, distance, redirect chain |
| Hero image is huge | LCP | Original upload, no `srcset`, old format |
| Text waits for fonts or a script | LCP | `font-display: block`, client-side rendering, A/B test snippet that hides the page |
| Clicks react late | INP | Long tasks, heavy handlers, tag managers, large DOM |
| Content jumps while loading | CLS | Images without dimensions, late banners, ads, font swap |
| Content jumps later | CLS | Content inserted above, animated `top` or `height` |
| No field data (`cwv_no_field_data`) | All | Too few visits. Use origin data for the trend and lab data for causes, and say so |

## Diagnostic method

1. **Field data first,** mobile and desktop, for the important pages and the origin.
   ```
   scripts/performance/psi_report.py --url-file landing-pages.txt --strategy both --save-raw psi/
   scripts/performance/crux_report.py --origin https://example.com --history
   ```
2. **Name the failing metric and template.** Test two or three pages per template, not fifty pages of one.
3. **Look at the trend.** A step in the history points to a release. Slow drift points to growth in scripts or images.
4. **Find the element or interaction** in the lab, using the sections below.
5. **Change one thing, measure again**, median of at least three runs under equal conditions.

### LCP: which part is too long?

`psi_report.py` prints the breakdown when Lighthouse reports it.

| Part | Target share | When too long |
|---|---|---|
| Time to first byte | about 40% | Cache, CDN, faster queries, fewer redirects |
| Resource load delay | under 10% | The browser finds the image late: put it into the HTML, remove lazy loading, raise its priority, preload |
| Resource load duration | about 40% | Smaller file, better format, `srcset`, same host or CDN |
| Element render delay | under 10% | Render-blocking CSS and scripts, web fonts, client-side rendering, A/B test snippets |

Then ask: is the LCP element the same for most visitors? It can be the cookie banner or a headline on small screens.

### INP: which interaction?

1. In the field, the `web-vitals` library with attribution names the element and the phase.
2. In DevTools, record a trace in the Performance panel with 4x CPU throttling and use the page: menu, filter, add to cart, consent banner.
3. Split the interaction:

| Phase | Meaning | Fix |
|---|---|---|
| Input delay | Main thread was busy when the visitor clicked | Break up or postpone other work, reduce third-party scripts |
| Processing | The handler itself is slow | Do the visible change first, yield, then do the rest |
| Presentation | Style, layout and paint take long | Smaller DOM, `content-visibility`, no layout thrashing |

### CLS: which shift?

Performance panel, Layout Shifts track. Note the element that *moved* and the one that *caused* it, which is usually above it. Scroll and wait as well, because Lighthouse only sees the load.

## Tools

| Tool | Data | Access |
|---|---|---|
| PageSpeed Insights, `psi_report.py` | Field for URL or origin, plus lab | Free API key. Requests without a key share a quota that is often used up |
| CrUX API, `crux_report.py` | Field, current and weekly history | Free API key |
| Search Console, Core Web Vitals report | Field, grouped by similar URLs | Property |
| Chrome DevTools, Performance panel | Lab, elements, interactions, shifts | Free |
| WebPageTest | Waterfall, filmstrip, locations, repeat views | Free tier, paid API |
| `web-vitals` library | Your own visitors, all browsers that support the metric | Needs development and consent rules |

## Implementation

### LCP image

```html
<img src="/img/hero-800.avif"
     srcset="/img/hero-480.avif 480w, /img/hero-800.avif 800w, /img/hero-1600.avif 1600w"
     sizes="(max-width: 600px) 100vw, 50vw"
     width="1600" height="900" alt="Craftsman resoling a hiking boot"
     fetchpriority="high">
```

- Never `loading="lazy"` on the LCP image. Do use it for images below the fold.
- `fetchpriority="high"` on one image per page. Three high priorities are none.
- Preload only what the HTML cannot reveal early, such as a CSS background:

```html
<link rel="preload" as="image" href="/img/hero-800.avif" type="image/avif" fetchpriority="high">
```

- AVIF or WebP with a fallback through `<picture>` where old clients matter.

### Critical CSS and scripts

```html
<style>/* only the rules for the first screen */</style>
<link rel="stylesheet" href="/css/site.3f2a.css">
<script src="/js/app.91bc.js" defer></script>
<script src="https://analytics.example.net/tag.js" async></script>
```

- `defer` for scripts that need the page, `async` for independent ones.
- `preconnect` for one or two other hosts that are needed at once (fonts need `crossorigin`), `dns-prefetch` for less urgent ones. More than that competes with the page itself.

### INP: show first, compute later

```js
const pause = () => globalThis.scheduler?.yield
  ? scheduler.yield()
  : new Promise((resolve) => setTimeout(resolve, 0));

filterForm.addEventListener("change", async () => {
  showSpinner();                    // visible reaction first
  await pause();                    // let the browser paint
  for (const batch of batches(products, 50)) {
    updateList(batch);
    await pause();                  // stay below 50 ms per task
  }
  hideSpinner();
});
```

### CLS: reserve the space

```css
img, video { max-width: 100%; height: auto; }   /* with width and height attributes in the HTML */
.ad-slot { min-height: 280px; }                 /* the most common ad height */
.notice { position: fixed; bottom: 0; }         /* overlays do not move the page */
.panel { transition: transform .2s; }           /* move with transform, not top or height */
```

### Fonts

```css
@font-face {
  font-family: "Brand";
  src: url("/fonts/brand.woff2") format("woff2");
  font-display: swap;               /* "optional" avoids the shift, at the price of the fallback font */
}
@font-face {                        /* fallback with matching metrics, no jump on swap */
  font-family: "Brand Fallback";
  src: local("Arial");
  size-adjust: 104%;
  ascent-override: 92%;
}
body { font-family: "Brand", "Brand Fallback", sans-serif; }
```

The adjust values depend on the font pair. Calculate them, do not copy these.

### Server and delivery

1. Cache whole pages for visitors without session or cart. This beats every other server change.
2. Serve through a CDN close to the visitors, with HTML included where the content allows.
3. Remove redirects before the landing page.
4. Compress text with Brotli or gzip. Send `Cache-Control: public, max-age=31536000, immutable` for fingerprinted files.
5. Fix the slowest queries. A `Server-Timing` header shows where the time goes:

```http
Server-Timing: db;dur=412, template;dur=88, cache;desc="miss"
```

Server recipes: [implementation/server-config.md](implementation/server-config.md). WordPress specifics: [wordpress-seo.md](wordpress-seo.md).

### Third parties

List every external script with owner, purpose and cost. Remove those nobody claims. Load the others after consent, after interaction or with `async`. Chat widgets work well behind a button that loads the script on click.

## Validation

- Lab, at once: median of at least three runs before and after, same tool, same device setting.
- Field, own data: values of the changed template within days.
- Field, CrUX: the weekly history begins to move after about a week and is complete after 28 days. Report "in progress" until then.
- Check that conversion elements still work. Delayed scripts break forms and tracking more often than anything else.

## Troubleshooting

| Observation | Likely cause | Check |
|---|---|---|
| Lab good, field poor | Real devices are slower, consent banner, logged-in or uncached visits, slides viewed later | Own field measurement with attribution |
| Lab poor, field good | Visitors have faster devices or warm caches | Leave it, watch the trend |
| Field data disappeared | Too little traffic, new URL, page became noindex | Origin data, indexability |
| LCP worse after preloading | Preload competes with CSS, or loads the wrong size | Waterfall, `imagesrcset` |
| INP poor, nothing found in the lab | One interaction on some pages | `web-vitals` attribution |
| TTFB good for you, poor in the field | Distance, uncached pages, redirects from ads | WebPageTest from other places, `Server-Timing` |
| CLS only on phones | Address bar, sticky elements, late ad | Emulated phone, scroll |

## Prevention

- A performance budget in the build: size of JavaScript and CSS per template, size of the hero image.
- `psi_report.py --fail-on high` on key templates after each release. It judges field data, so add a lab budget for faster feedback.
- Tag manager changes go through the same review as code.
- Monthly look at `crux_report.py --history`. A new step gets an explanation or a ticket.

Sources: [sources.md](sources.md), section "Performance".
