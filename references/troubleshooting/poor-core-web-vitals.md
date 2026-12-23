# Poor Core Web Vitals

Issue codes: `cwv_poor`, `cwv_needs_improvement`, `lab_performance`, `slow_response`, `image_dimensions_missing`. Background: [core-web-vitals.md](../core-web-vitals.md).

## Contents

[Definition](#definition) · [Common symptoms](#common-symptoms) · [Potential root causes](#potential-root-causes) · [Data required](#data-required) · [Diagnostic steps](#diagnostic-steps) · [Tools](#tools) · [Evidence to collect](#evidence-to-collect) · [Confirming the root cause](#confirming-the-root-cause) · [Recommended solution](#recommended-solution) · [Developer implementation](#developer-implementation) · [Validation procedure](#validation-procedure) · [Potential risks](#potential-risks) · [Rollback procedure](#rollback-procedure) · [Prevention strategy](#prevention-strategy)

## Definition

At the 75th percentile, real visits exceed at least one limit: LCP 2.5 s, INP 200 ms, CLS 0.1. A low Lighthouse score without poor field data is not this problem.

## Common symptoms

- "Poor" or "Need improvement" groups in the Core Web Vitals report.
- Values got worse in a certain week.
- Mobile fails, desktop passes.

## Potential root causes

| Metric | Hypothesis | Test that decides |
|---|---|---|
| LCP | Slow first byte | TTFB above 0.8 s in the field, cache status |
| LCP | Image found late or loaded lazily | Load delay in the breakdown |
| LCP | Image too large | Size against displayed size |
| LCP | Text or image waits for CSS, fonts, script | Render delay |
| INP | Heavy handler, long tasks | Trace of the interaction |
| INP | Third-party scripts | Block them for a test |
| CLS | Missing dimensions, late banner, fonts | Layout Shifts track |
| All | Changed mix of visitors | Countries, devices, new campaign |
| All | A release | Weekly history against release dates |

## Data required

Field data per URL and origin (PageSpeed Insights or CrUX), three pages per template, release history. Best: own field measurement with attribution.

## Diagnostic steps

1. Judge field data, mobile first.
   ```
   scripts/performance/psi_report.py --url-file landing-pages.txt --strategy mobile --save-raw psi/
   ```
2. Look at the trend.
   ```
   scripts/performance/crux_report.py --origin https://example.com --history
   ```
3. Choose metric and template with the largest effect: visits × distance from the limit.
4. Break the metric down, as described per metric in [core-web-vitals.md](../core-web-vitals.md).
5. Form one hypothesis, test it in the browser (local overrides, blocked request), measure three times.
6. Estimate the effect only from this test, not from "potential savings".

## Tools

- `psi_report.py`: field data and Lighthouse result per URL.
- `crux_report.py`: weekly history per URL or origin.
- Chrome DevTools: breakdown of LCP, traces of interactions, shifting elements.
- WebPageTest: waterfall and filmstrip from another place and device.
- `web-vitals` library with attribution: causes on real devices.

## Evidence to collect

Field values with period and level (URL or origin), LCP element, breakdown of its parts, interaction with duration, shifting element, before and after measurements with test conditions.

## Confirming the root cause

The change of one factor moves the metric clearly in repeated measurements. For INP and CLS after loading, only a trace of the real interaction counts.

## Recommended solution

| Cause | Solution |
|---|---|
| First byte | Page cache, CDN, faster queries, fewer redirects |
| Image late | In the HTML, no lazy loading, `fetchpriority="high"` |
| Image large | `srcset`, AVIF or WebP |
| Blocking resources | Critical CSS inline, `defer`, remove unused parts |
| Long tasks | Split work, yield to the browser, less JavaScript |
| Third parties | Remove, delay, load on interaction |
| Shifts | Width and height, reserved space, overlays instead of insertions |

## Developer implementation

Code for all cases is in [core-web-vitals.md](../core-web-vitals.md), server settings in [server-config.md](../implementation/server-config.md).

## Validation procedure

1. Lab: median of three runs, same settings, before and after.
2. Own field data: a few days after the release.
3. CrUX: starts to move after about a week, complete after 28 days. Then start the validation in Search Console.
4. Test forms, purchase, consent and tracking.

## Potential risks

Delayed scripts break tracking, consent and chat. Aggressive caching shows old prices. Automatic optimisation plugins change more than expected.

## Rollback procedure

Release each optimisation separately and switchable. In case of an error, switch off only the last one.

## Prevention strategy

Budget for JavaScript, images and third parties per template. Review of tag manager changes. Monthly look at the CrUX history.
