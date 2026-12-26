# Performance tools: PageSpeed Insights, Lighthouse, CrUX, WebPageTest

Read this to measure Core Web Vitals correctly, to set up API keys, or when tools show different numbers. Metrics and causes: [core-web-vitals.md](../references/core-web-vitals.md).

## Contents

- [Field and lab](#field-and-lab)
- [PageSpeed Insights](#pagespeed-insights)
- [Lighthouse](#lighthouse)
- [Chrome User Experience Report](#chrome-user-experience-report)
- [WebPageTest](#webpagetest)
- [API keys](#api-keys)

## Field and lab

| | Field | Lab |
|---|---|---|
| Source | Real Chrome users, last 28 days, 75th percentile | One simulated load |
| Tools | CrUX, the upper part of PageSpeed Insights, Core Web Vitals report | Lighthouse, WebPageTest, DevTools |
| Decides whether Core Web Vitals are passed | Yes | No |
| Finds the cause | Rarely | Yes |
| Shows a fix | Gradually, complete after 28 days | At once |
| INP | Yes | No. TBT is only a substitute |

Report both, separately and labelled. If a page has no field data, say so, and do not present the origin value as the value of the page.

## PageSpeed Insights

**Purpose.** Field data and a Lighthouse test for one URL in one place. Address: `pagespeed.web.dev`.

**Best for.** A first look at a template, evidence for clients, and field data without setting up anything.

**Key features.** Core Web Vitals assessment for the URL and the origin, Lighthouse report for mobile and desktop, treemap of scripts, API.

**Data.** LCP, INP, CLS, FCP and TTFB from CrUX; Lighthouse categories and audits.

**Limits.** Field data exists only for pages with enough visits. If the URL has none, the tool shows the origin. The lab score varies between runs: compare medians, not single runs. Google plans to remove CrUX data from the *API* and points to the CrUX API.

**Access.** Public URL. The API works without a key only while a shared quota lasts.

**Workflow.**
1. Take three to five URLs per template, not only the home page.
2. Read the field data first. Passed: speed is probably not the most important topic.
3. Failed: which metric, on which device, for the page or the origin?
4. Use the lab part to find the element and the cause for exactly that metric.

   ```
   scripts/performance/psi_report.py --url-file landing-pages.txt --strategy both --save-raw psi/ --out psi.json
   ```

5. Reproduce the cause in the [Performance panel](browser-devtools.md#devtools-performance-panel).

**Export.** Report link in the interface, JSON through the API.

**Automation.** `psi_report.py` with the variable `PSI_API_KEY`. One request takes 10 to 60 seconds, because a real test runs.

## Lighthouse

**Purpose.** Open-source lab test for performance, accessibility, best practices and basic SEO.

**Best for.** Regression checks in a pipeline, test systems behind a login, finding render-blocking resources and heavy scripts.

**Key features.** Runs in Chrome DevTools, on the command line, as a Node module and in Lighthouse CI with assertions.

**Data.** FCP, LCP, TBT, CLS, Speed Index, a score, and audits with elements and estimated savings.

**Limits.** Simulated mid-range phone and slow network. No INP. The performance score has no meaning in Google Search. The SEO category checks a handful of basics: 100 points do not mean "technically fine". Audit names change between versions.

**Access.** Chrome, and Node.js for the command line.

**Workflow.**
1. Use a private window without extensions.
2. Run at least three times and take the median.
3. Read the metric first, then the audits that affect it. Ignore the rest of the list.
4. Fix one cause, measure again under the same conditions.

```bash
npx lighthouse https://staging.example.com/product --only-categories=performance --output=json --output-path=./lighthouse.json --chrome-flags="--headless=new"
```

**Export.** HTML, JSON, CSV.

**Automation.** Lighthouse CI (`@lhci/cli`) runs in the build and fails it when an assertion is broken. Set limits with a margin above the measured median, otherwise random variation breaks builds. Note that its "temporary public storage" upload makes reports visible to anyone with the link.

## Chrome User Experience Report

**Purpose.** The public dataset of real Chrome users behind the Core Web Vitals assessment, called CrUX.

**Best for.** Trends, comparing origins, and the question whether a release really helped users.

**Key features.** CrUX API (current 28 days), CrUX History API (weekly values, up to 40 periods), CrUX Vis (`cruxvis.withgoogle.com`) for charts, BigQuery dataset by month.

**Data.** LCP, INP, CLS, FCP, TTFB and more by form factor, as histogram and 75th percentile, for an origin or a page.

**Limits.** Only public, sufficiently visited, indexable pages. No iPhone users. Query strings are combined into one URL. Data is about two days old and moves slowly, because every value covers 28 days.

**Access.** API key, free. CrUX Vis needs none.

**Workflow.**
1. Start with the origin, by form factor.
2. Look at single pages of important templates.
3. Compare the history with the dates of releases:

   ```
   scripts/performance/crux_report.py --origin https://example.com --history --out history.csv
   ```

4. Do not judge a release before 28 days have passed. Look at the direction after one or two weeks.

**Export.** JSON through the API, SQL through BigQuery.

**Automation.** `crux_report.py` with the variable `CRUX_API_KEY`. The limit is 150 requests per minute.

## WebPageTest

**Purpose.** Detailed lab test with real browsers at different places and connections.

**Best for.** Slow server answers in distant markets, CDN questions, third-party scripts, filmstrips that show visitors' waiting time to decision makers.

**Key features.** Waterfall, filmstrip, video, several runs with median, first and repeat view, custom scripts, blocking of domains, comparison of tests.

**Data.** All loading metrics, every request with timings, headers and priority.

**Limits.** Lab data. Free account: 150 runs a month, no API, no private tests. WebPageTest belongs to LogicMonitor now, so old addresses of its documentation no longer answer.

**Access.** One test works without an account. A free account keeps results, the Professional plan adds the API and private tests.

**Workflow.**
1. Choose the place and device of real visitors, three runs or more.
2. Read the waterfall from the top: server answer, redirects, blocking files, then the LCP image.
3. Repeat with one suspected third party blocked. The difference is the evidence.
4. Compare before and after as a filmstrip.

**Export.** HAR, CSV, JSON, video, permanent link.

**Automation.** API in paid plans. The free alternatives for pipelines are Lighthouse CI and `psi_report.py`.

## API keys

1. In the Google Cloud console create or choose a project.
2. Enable "PageSpeed Insights API" and "Chrome UX Report API".
3. Create an API key and restrict it to these two APIs.
4. Set it as an environment variable in the terminal before Claude Code starts: `PSI_API_KEY`, `CRUX_API_KEY`. The same key can serve both.

Do not paste keys into the chat and do not commit them. The scripts never write a key into a report.
