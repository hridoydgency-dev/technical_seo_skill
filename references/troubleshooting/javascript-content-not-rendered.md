# JavaScript content not rendered

Issue codes: `content_requires_js`, `render_content_dependent`, `render_directive_changed`, `render_metadata_changed`, `robots_blocks_resources`, `regression_content`. Background: [javascript-seo.md](../javascript-seo.md).

## Contents

[Definition](#definition) · [Common symptoms](#common-symptoms) · [Potential root causes](#potential-root-causes) · [Data required](#data-required) · [Diagnostic steps](#diagnostic-steps) · [Tools](#tools) · [Evidence to collect](#evidence-to-collect) · [Confirming the root cause](#confirming-the-root-cause) · [Recommended solution](#recommended-solution) · [Developer implementation](#developer-implementation) · [Validation procedure](#validation-procedure) · [Potential risks](#potential-risks) · [Rollback procedure](#rollback-procedure) · [Prevention strategy](#prevention-strategy)

## Definition

Content, links or metadata that visitors see are missing in what Google stores. Either rendering fails, or the content needs something the renderer does not do: a click, scrolling, a login, a stored setting.

## Common symptoms

- "Page indexed without content", soft 404, or "Crawled - currently not indexed" on many script-based pages.
- A quoted sentence from the page finds nothing in Google although the page is indexed.
- The title in search is the application's default title.

## Potential root causes

| Hypothesis | Typical evidence | Test that decides |
|---|---|---|
| Resource blocked by robots.txt | Script or API path disallowed | Page resources in the live test |
| Script error | Console message | Live test, `--save-dom` |
| API fails for the renderer | 401, 403, 429, CORS | Network tab without cookies |
| Bot protection on the API host | Works in the browser only | Firewall events |
| Content waits for interaction | Tab, "load more", scroll event | DOM without touching the page |
| Content depends on storage or location | Empty in a private window | Fresh browser profile |
| noindex in the shell | Removed later by script | Raw HTML |
| Hydration removes server content | Raw HTML right, DOM empty | Compare both |
| Not a rendering problem | Content is in Google's HTML | "View crawled page" |

## Data required

One URL per template, raw HTML, rendered DOM, live test of URL Inspection. Access to the front-end code helps.

## Diagnostic steps

1. Compare raw HTML and DOM.
   ```
   scripts/rendering/compare_rendered.py --url-file templates.txt --save-dom dom/
   ```
2. Open the live test: is the sentence in the rendered HTML? If yes, stop here, the problem is not rendering.
3. If no: note failed resources and console messages there.
4. Load the page in a private window with cookies blocked and touch nothing. What is missing?
5. Check blocked files against robots.txt of *their* host.
   ```
   scripts/robots/parse_robots.py --site https://api.example.com --test https://api.example.com/products/4711
   ```
6. Trace the content back: component, request, answer, condition.

## Tools

`compare_rendered.py`, URL Inspection live test, Rich Results Test (for pages without property access), DevTools.

## Evidence to collect

Word count and links in both versions, missing sentence, failed request with status, console message, Google's screenshot, affected templates.

## Confirming the root cause

Blocking or repairing the one suspected resource reproduces or removes the fault on staging. The missing content is tied to one request or one line of code.

## Recommended solution

| Cause | Solution |
|---|---|
| Blocked resource | Allow it in robots.txt |
| Script error | Repair it, and make errors visible in monitoring |
| API access | Public, cached endpoint, or fetch on the server |
| Interaction | Put content into the DOM at load |
| Storage, location | Sensible default without them |
| noindex in the shell | Decide on the server |
| Hydration | Same data on server and client |
| Basic dependence | Server rendering or static generation for pages that should rank |

## Developer implementation

Short term: links, title, canonical, robots and main text into the server response. Long term: rendering mode per route. Code for React, Next.js, Angular, Vue, Nuxt and Gatsby: [javascript-frameworks.md](../implementation/javascript-frameworks.md).

## Validation procedure

1. `compare_rendered.py` shows the main text in the raw HTML and no conflicting directives.
2. Live test contains the sentence, screenshot complete.
3. After the next crawl, "View crawled page" contains it, too.

## Potential risks

Server rendering raises server load and can expose private data if personal content is rendered into cached pages. Hydration faults can hide after the change.

## Rollback procedure

Switch the rendering mode per route by configuration, so that one route can go back. Keep the previous build.

## Prevention strategy

Test the server response of each template in the build. Run `compare_rendered.py --fail-on high` on staging before each release.
