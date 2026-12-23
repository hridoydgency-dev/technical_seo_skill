# Browser: DevTools, Performance panel, rendering inspection

Read this to check a single page by hand: raw against rendered HTML, headers, blocked files, layout shifts, slow interactions.

## Contents

- [Chrome DevTools](#chrome-devtools)
- [Rendering inspection](#rendering-inspection)
- [DevTools Performance panel](#devtools-performance-panel)
- [Snippets for the console](#snippets-for-the-console)

## Chrome DevTools

**Purpose.** Shows what the browser requests, receives and builds. Available in every Chromium browser with F12.

**Best for.** Explaining a finding on one URL: which file is blocked, which script writes the canonical, where a redirect comes from.

**Key features.**

| Panel | Use in technical SEO |
|---|---|
| Network | Status, redirects, headers, protocol, compression, priority, initiator of each request. "Preserve log" keeps the entries across redirects, "Disable cache" simulates a first visit |
| Network conditions | Other user agent, for example Googlebot smartphone. Only the name changes, not the address |
| Elements | The DOM after JavaScript. Search with Ctrl+F for `canonical`, `robots`, `hreflang` |
| Console | Script errors that stop rendering |
| Application | Service workers, cookies, storage |
| Coverage | Unused CSS and JavaScript |
| Rendering | Shows layout shift regions, emulates media features |
| Request blocking | What happens when a file is missing, as for a crawler that robots.txt keeps away from it |

**Data.** Every request with timing, headers and content; the DOM; errors.

**Limits.** One page, your computer, your location, your login. "View source" shows a new request, "Elements" the current DOM: never mix them up. Extensions change pages, so use a private window.

**Access.** None. For staging sites the user's own login in the browser.

**Workflow.**
1. Private window, "Preserve log" and "Disable cache" on, device toolbar set to a phone.
2. Load the URL. First document request: status, `x-robots-tag`, `link`, `cache-control`, `vary`.
3. Compare the response of that request (Network > Response) with Elements.
4. Filter for status 4xx and 5xx and for blocked files.
5. Write down the evidence: URL, header line, date, screenshot.

**Export.** HAR file (it can contain cookies and tokens: check it before passing it on), "Copy as cURL", screenshots.

**Automation.** `compare_rendered.py` for raw against rendered HTML. For interactive work, Google's official [Chrome DevTools MCP server](automation.md#mcp-servers) gives Claude Code access to a browser.

## Rendering inspection

**Purpose.** Finds out what depends on JavaScript, and whether a search engine gets it.

**Best for.** Single-page applications, product data loaded later, links and canonical tags written by scripts.

**Key features.** Three views of the same page: raw response, DOM in a local browser, DOM in Google's renderer.

**Data.** Differences in title, robots, canonical, hreflang, headings, main text, links and structured data.

**Limits.** A local browser shows what is possible, not what Google did. Only URL Inspection (live test, "View tested page") shows Google's rendering. Google's renderer does not click or scroll and keeps no storage between pages.

**Access.** A Chromium browser for the script. Search Console for Google's view. The script runs the page's JavaScript in a temporary browser profile on this computer: use it for sites the user trusts.

**Workflow.**
1. Choose one URL per template.

   ```
   scripts/rendering/compare_rendered.py --url-file templates.txt --save-dom dom --format json --out rendering.json
   ```

2. Only in the DOM: content, links or canonical depend on JavaScript. Different values: conflict.
3. Test the most important URL in URL Inspection and look for the same text in the tested HTML.
4. Compare user agents, because some servers prerender only for bots:

   ```
   scripts/rendering/compare_user_agents.py --url https://example.com/product
   ```

**Export.** JSON and CSV from the scripts, HTML files with `--save-dom`.

**Automation.** The same commands in a release pipeline on staging.

## DevTools Performance panel

**Purpose.** Shows why LCP, INP or CLS is bad on a page.

**Best for.** Slow interactions, late LCP elements, layout shifts without an obvious cause.

**Key features.** Live values for LCP, CLS and INP, comparison with field data from CrUX, insights per metric, CPU and network throttling, recording of a load or an interaction, LCP split into its four parts.

**Data.** Main thread activity, long tasks with script names, layout shifts with elements, network chain.

**Limits.** Your computer is faster than most phones: throttle. A recording is a single sample. Field data must be switched on once ("Field data > Set up"), because the visited address is then sent to Google.

**Access.** Chrome.

**Workflow.**
1. Set mobile emulation and the throttling the panel suggests from field data.
2. **LCP:** record a reload. Which element? Which part is long: server (TTFB), load delay, load duration or render delay? Each part has a different remedy.
3. **INP:** record the slow interaction from the field data page type. Long input delay: other tasks block. Long processing: own handler. Long presentation delay: too much rendering.
4. **CLS:** look at the shift track, and at what was inserted above the shifted element.
5. Confirm with a local change: block a request, add a size, move a script. Measure again.

**Export.** Trace file (JSON) that others can open in DevTools.

**Automation.** Traces through the Chrome DevTools MCP server or Puppeteer. Limits in a pipeline: Lighthouse CI.

## Snippets for the console

They only read the page.

```js
// Metadata as it is in the DOM now
console.table({
  title: document.title,
  canonical: [...document.querySelectorAll('link[rel="canonical"]')].map((node) => node.href).join(" | "),
  robots: [...document.querySelectorAll('meta[name="robots" i], meta[name="googlebot" i]')].map((node) => node.content).join(" | "),
  hreflang: document.querySelectorAll('link[rel="alternate"][hreflang]').length,
  h1: [...document.querySelectorAll("h1")].map((node) => node.textContent.trim()).join(" | "),
});
```

```js
// Elements that look like links but cannot be followed by a crawler
[...document.querySelectorAll('a:not([href]), a[href^="javascript:"], [onclick]:not(a):not(button)')].slice(0, 50);
```

```js
// Layout shifts and what moved, while you scroll and click
new PerformanceObserver((list) => {
  for (const entry of list.getEntries()) {
    if (!entry.hadRecentInput) console.log(entry.value.toFixed(4), entry.sources.map((source) => source.node));
  }
}).observe({ type: "layout-shift", buffered: true });
```

```js
// The LCP element
new PerformanceObserver((list) => {
  const last = list.getEntries().at(-1);
  console.log(Math.round(last.startTime), "ms", last.element, last.url);
}).observe({ type: "largest-contentful-paint", buffered: true });
```
