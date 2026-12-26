# Source registry

Every load-bearing fact in this skill traces to a row here. Read this file when you need to cite a source, when a user challenges a claim, or when a fact may have changed since the verification date.

**All rows were verified on 2026-12-22** unless the row says otherwise. All links were requested again on 2026-12-26: they answer, apart from help pages of Shopify and Webflow, which refuse automated requests. If the current date is more than six months later, re-read the source before relying on a number, a limit or a feature's availability.

## Contents

- [How to use this registry](#how-to-use-this-registry)
- [Crawling, Googlebot and crawl budget](#crawling-googlebot-and-crawl-budget)
- [Robots.txt and robots meta](#robotstxt-and-robots-meta)
- [Canonicalization, redirects and status codes](#canonicalization-redirects-and-status-codes)
- [Titles, snippets, images and accessibility](#titles-snippets-images-and-accessibility)
- [Sitemaps, URLs, links and facets](#sitemaps-urls-links-and-facets)
- [JavaScript](#javascript)
- [Search Console and APIs](#search-console-and-apis)
- [Performance](#performance)
- [Structured data](#structured-data)
- [International and mobile](#international-and-mobile)
- [Migrations and downtime](#migrations-and-downtime)
- [AI search and AI crawlers](#ai-search-and-ai-crawlers)
- [Security and spam](#security-and-spam)
- [Bing and IndexNow](#bing-and-indexnow)
- [Tools and vendors](#tools-and-vendors)
- [CMS and frameworks](#cms-and-frameworks)
- [Retired features and outdated advice](#retired-features-and-outdated-advice)
- [Known gaps](#known-gaps)

## How to use this registry

Source classes, strongest first:

| Class | Meaning | How to phrase it |
|---|---|---|
| **O** | Official search engine documentation | "Google documents that…" |
| **V** | Official vendor documentation (CMS, framework, AI company, browser) | "WordPress documents that…" |
| **S** | Secondary: search snippets, forums, practitioners | "Reported, not confirmed by the vendor: …" |
| **J** | Judgment built into this skill (weights, thresholds, heuristics) | "As a working rule…" |

Never upgrade a class in a report. An S or J statement presented as O is a reporting error.

## Crawling, Googlebot and crawl budget

| Class | Key finding | Source | Limitation |
|---|---|---|---|
| O | Googlebot fetches the first **2 MB** of a supported file and the first **64 MB** of a PDF, measured on uncompressed data; the part already downloaded is sent for indexing. CSS and JS are fetched separately under the same limit. | https://developers.google.com/search/docs/crawling-indexing/googlebot | Other Google crawlers default to 15 MB |
| O | Most Googlebot requests use the smartphone crawler, a minority the desktop crawler. | same | No percentage is published |
| O | Google crawlers support HTTP/1.1 and HTTP/2, gzip, deflate and Brotli, and conditional requests through ETag and Last-Modified (ETag preferred). A 421 response opts out of HTTP/2. | https://developers.google.com/crawling/docs/crawlers-fetchers/overview-google-crawlers | |
| O | Google egresses primarily from US IP addresses; it may use others when a site blocks US requests. | same | |
| O | Verify with reverse DNS, then forward DNS back to the same IP, or match the published JSON ranges. Host names: common crawlers `crawl-*.googlebot.com` and `geo-crawl-*.geo.googlebot.com`, special cases `rate-limited-proxy-*.google.com`, user-triggered `google-proxy-*.google.com` and `*.gae.googleusercontent.com`. | https://developers.google.com/crawling/docs/crawlers-fetchers/verify-google-requests | User agents are spoofable |
| O | Googlebot Smartphone and Desktop share one robots.txt token and cannot be addressed separately. For most sites Googlebot requests no more than one page every few seconds on average. | https://developers.google.com/search/docs/crawling-indexing/googlebot | |
| O | Search works in three stages: crawling, indexing, serving. None is guaranteed, even for pages that follow the guidelines. | https://developers.google.com/search/docs/fundamentals/how-search-works | |
| O | IP range files: `common-crawlers.json`, `special-crawlers.json`, `user-triggered-fetchers.json`, `user-triggered-fetchers-google.json`, `user-triggered-agents.json` under `https://developers.google.com/static/crawling/ipranges/`. | same | Older `googlebot.json` references are outdated |
| O | Crawl budget guidance targets sites with 1M+ pages changing weekly, 10k+ pages changing daily, or a large share of "Discovered - currently not indexed". Google calls these rough estimates. | https://developers.google.com/crawling/docs/crawl-budget | |
| O | Crawl capacity rises with healthy, fast responses and falls with slowdowns, 5xx and 429. Demand depends on perceived inventory, popularity and staleness. | same | |
| O | Do not use noindex to save crawl budget (the page is still fetched), and do not use robots.txt to "reallocate" budget. | same | |
| O | To slow crawling urgently, return 500, 503 or 429 for a couple of hours, at most 1-2 days. Longer risks URLs being dropped. | https://developers.google.com/crawling/docs/crawlers-fetchers/reduce-crawl-rate | Applies to the whole hostname |
| O | Technical minimum for indexing: Googlebot is not blocked, the page returns 200, the page has indexable content. Meeting it does not guarantee indexing. | https://developers.google.com/search/docs/essentials/technical | |

## Robots.txt and robots meta

| Class | Key finding | Source | Limitation |
|---|---|---|---|
| O | Scope is one protocol + host + port. Maximum 500 KiB; the rest is ignored. UTF-8, a leading BOM is ignored. | https://developers.google.com/crawling/docs/robots-txt/robots-txt-spec | |
| O | One group applies: the most specific matching user agent. Groups for the same agent are merged; specific groups never merge with `*`. | same | AdsBot crawlers and Mediapartners-Google ignore `*` and must be named; Storebot-Google may |
| O | Longest matching path wins; on a tie the least restrictive rule wins. `*` matches any characters, `$` anchors the end. Paths are case-sensitive. | same | |
| O | Status handling: 4xx except 429 = no restrictions. 5xx and 429 = stop crawling for 12 hours, then use the last good copy for up to 30 days, then depends on whether the site is generally reachable. 3xx: at least 5 hops, then treated as 404. | same | |
| O | Google's open source parser also accepts a missing colon (`Disallow /x`), the typos `useragent`, `user agent`, `dissallow`, `dissalow`, `disalow`, `diasllow`, `disallaw` and `site-map`, and lets `Allow: /index.html` open `/`. Only allow and disallow lines end a run of user-agent lines. | https://github.com/google/robotstxt/blob/master/robots.cc | Leniency of one parser; other crawlers may ignore such lines |
| O | Cached for up to 24 hours. Only `user-agent`, `allow`, `disallow` and `sitemap` are supported; `crawl-delay` is ignored by Google. `noindex` in robots.txt is not supported. | same; https://developers.google.com/search/docs/crawling-indexing/block-indexing | |
| O | `noindex` is only seen if the URL can be crawled. A disallowed URL can still be indexed without content. | https://developers.google.com/search/docs/crawling-indexing/robots-meta-tag | |
| O | Google honours a robots meta tag in the body as well as in the head. On conflict the more restrictive rule applies; for several crawler-specific tags, the negative rules are summed. | same | Canonical and hreflang are head-only |
| O | Rules: `all`, `noindex`, `nofollow`, `none`, `nosnippet`, `indexifembedded`, `max-snippet`, `max-image-preview`, `max-video-preview`, `notranslate`, `noimageindex`, `unavailable_after`. Supported meta names: `robots`, `googlebot`, `googlebot-news`. `X-Robots-Tag` works for all file types and may name an agent. | same | |
| O | `noarchive`, `nocache` and `nositelinkssearchbox` are no longer used by Google Search. | same | Other engines may differ |
| O | `nosnippet` and `max-snippet` also limit direct use in AI Overviews and AI Mode. `data-nosnippet` works on span, div and section. | same | Rich result data is not limited by snippet rules |

## Canonicalization, redirects and status codes

| Class | Key finding | Source | Limitation |
|---|---|---|---|
| O | Canonicalization picks one representative from a cluster of same or very similar pages. A declared canonical is a hint, not a rule. | https://developers.google.com/search/docs/crawling-indexing/canonicalization | |
| O | Strength: redirects (strong), `rel=canonical` (strong), sitemap inclusion (weak). Methods stack. HTTPS and hreflang-cluster membership also influence selection. | https://developers.google.com/search/docs/crawling-indexing/consolidate-duplicate-urls | |
| O | `rel=canonical` counts only in a valid head or an HTTP `Link` header, should be absolute, must not be a fragment, and is ignored when the element carries `hreflang`, `lang`, `media` or `type`. | same | Use HTML or header, not both |
| O | Do not use robots.txt, the removals tool or noindex to choose a canonical within a site. | same | |
| O | After a fix, pages may stay in a duplicate cluster for up to two weeks. | https://developers.google.com/search/docs/crawling-indexing/canonicalization-troubleshooting | |
| O | `rel=canonical` is not recommended for syndicated content; partners should block indexing of the copy. | same | |
| O | Permanent: 301, 308, instant meta refresh, instant HTTP refresh, JavaScript location, crypto redirect. Temporary: 302, 303, 307, delayed refresh. | https://developers.google.com/search/docs/crawling-indexing/301-redirects | JavaScript only when nothing else is possible |
| O | Googlebot follows up to 10 redirect hops. 301/308 are a strong canonical signal, 302/307 a weak one. | https://developers.google.com/crawling/docs/troubleshooting/http-status-codes | For moves Google advises ideally 3 or fewer |
| O | 400, 401, 403, 404, 410 and 411 are treated the same: the content does not exist and indexed URLs are removed. Only 429 affects crawl rate. | same | Practitioners report 410 is processed slightly faster (S) |
| O | 5xx slows crawling for the host; persistently failing URLs are dropped. 204 passes no content to indexing. A 2xx page that looks like an error is reported as a soft 404. | same | |
| O | Network timeouts, resets and DNS errors are treated like 5xx; unreachable indexed URLs are removed within days. | https://developers.google.com/crawling/docs/troubleshooting/dns-network-errors | |

## Titles, snippets, images and accessibility

| Class | Key finding | Source | Limitation |
|---|---|---|---|
| O | Title links are generated from the title element, the main visual title, headings, `og:title`, other prominent text, anchor text and WebSite markup. No length limit; cut to the device width. Google rewrites half-empty, obsolete, inaccurate and boilerplate titles. Changes take days to weeks. | https://developers.google.com/search/docs/appearance/title-link | |
| O | Snippets come primarily from page content and may differ per query; the meta description is sometimes used. No length limit. Generated descriptions with page-specific data are fine for large sites. | https://developers.google.com/search/docs/appearance/snippet | |
| O | Google finds images through `src` on `<img>`, also inside `<picture>`; CSS images are not indexed. Formats: BMP, GIF, JPEG, PNG, WebP, SVG, AVIF. Alt text, captions and nearby text help; file names give very light clues. | https://developers.google.com/search/docs/appearance/google-images | |
| O | Avoid overlays that hide the page; use small banners. Do not redirect all URLs to a consent page. For mandatory age gates, let verified Googlebot requests through. | https://developers.google.com/search/docs/appearance/avoid-intrusive-interstitials | |
| V | The European Accessibility Act has applied since 28 June 2025 and covers e-commerce, among others. | https://accessible-eu-centre.ec.europa.eu/content-corner/news/eaa-comes-effect-june-2025-are-you-ready-2025-01-31_en and https://commission.europa.eu/strategy-and-policy/policies/justice-and-fundamental-rights/disability/european-accessibility-act-eaa_en | Not legal advice; exemptions and national law differ |

## Sitemaps, URLs, links and facets

| Class | Key finding | Source | Limitation |
|---|---|---|---|
| O | 50,000 URLs or 50 MB uncompressed per sitemap; 50,000 sitemaps per index; 500 index files per site in Search Console. Nested indexes are not supported. | https://developers.google.com/search/docs/crawling-indexing/sitemaps/large-sitemaps | |
| O | `priority` and `changefreq` are ignored. `lastmod` is used only when consistently and verifiably accurate; a time needs a timezone offset. | https://developers.google.com/search/docs/crawling-indexing/sitemaps/build-sitemap | |
| O | Image sitemap: up to 1,000 `image:image` per page, only `image:loc` counts; title, caption, place and licence are no longer used. Images on another host need both domains in Search Console. | https://developers.google.com/search/docs/crawling-indexing/sitemaps/image-sitemaps | |
| O | Video sitemap: thumbnail, title, description and the address of file or player are required. Category, gallery, price and TV show tags are no longer used. | https://developers.google.com/search/docs/crawling-indexing/sitemaps/video-sitemaps | |
| O | Submission is a hint, not a guarantee. Sites under about 500 well-linked pages may not need a sitemap. | https://developers.google.com/search/docs/crawling-indexing/sitemaps/overview | |
| O | Google crawls `<a href>` links only. Empty anchors fall back to `title`, image links to `alt`. Every important page needs at least one internal link. | https://developers.google.com/search/docs/crawling-indexing/links-crawlable | |
| O | URLs are case-sensitive; use `key=value` joined by `&`; hyphens over underscores; no fragments for content; avoid session IDs. | https://developers.google.com/search/docs/crawling-indexing/url-structure | |
| O | Facets: block with robots.txt when they need no indexing. Canonical and nofollow are generally less effective long term. Return 404 for empty or nonsensical combinations. | https://developers.google.com/crawling/docs/faceted-navigation | |
| O | Paginated pages need unique URLs and their own canonicals. `rel=next/prev` is no longer used by Google. Googlebot does not click buttons. | https://developers.google.com/search/docs/specialty/ecommerce/pagination-and-incremental-page-loading | |
| O | Ecommerce variants: a path segment or a query parameter per variant; the canonical is the URL without the optional parameter. | https://developers.google.com/search/docs/specialty/ecommerce/designing-a-url-structure-for-ecommerce-sites | |

## JavaScript

| Class | Key finding | Source | Limitation |
|---|---|---|---|
| O | Pages with a 200 status are queued for rendering unless robots rules forbid indexing. Rendering may be skipped for non-200 pages. Blocked files are not rendered. | https://developers.google.com/search/docs/crawling-indexing/javascript/javascript-seo-basics | |
| O | If the initial HTML has `noindex`, Google may skip rendering, so removing it with JavaScript may not work. | same | |
| O | Set the canonical in HTML. JavaScript must not change it to a different value; if HTML is impossible, set it only with JavaScript. | same | |
| O | Google recommends content fingerprinting because the renderer caches aggressively and may ignore cache headers. | same | |
| O | The renderer keeps no state between page loads (local storage, session storage, cookies), declines permission prompts, and does not support WebSockets or WebRTC. | https://developers.google.com/search/docs/crawling-indexing/javascript/fix-search-javascript | |
| O | Dynamic rendering is a workaround, not a recommended solution. Use server-side rendering, static rendering or hydration. | https://developers.google.com/search/docs/crawling-indexing/javascript/dynamic-rendering | |
| O | Lazy loading must trigger on viewport visibility, never on scroll or click. Do not lazy-load content visible on load. | https://developers.google.com/search/docs/crawling-indexing/javascript/lazy-loading | |
| O | Product markup generated by JavaScript can make Shopping crawls less frequent and less reliable. | https://developers.google.com/search/docs/appearance/structured-data/generate-structured-data-with-javascript | |

## Search Console and APIs

| Class | Key finding | Source | Limitation |
|---|---|---|---|
| O | Page indexing examples are capped at 1,000 rows. "Source: Website" issues are the ones an owner can generally fix. Validation takes up to about two weeks. | https://support.google.com/webmasters/answer/7440203 | |
| O | URL Inspection's live test cannot predict the canonical, sitemap discovery, duplicates or quality decisions. | https://support.google.com/webmasters/answer/9012289 | |
| O | Crawl stats covers root-level properties; host status covers robots.txt fetching, DNS and server connectivity over 90 days. | https://support.google.com/webmasters/answer/9679690 | |
| O | Search Analytics: up to 25,000 rows per request, 50,000 rows per day per search type. Anonymized queries are missing from rows but counted in chart totals. | https://developers.google.com/webmaster-tools/v1/how-tos/all-your-data | |
| O | Search Analytics request has `scope` (`overall`, `generativeAi`), `type` including `webMultimodal`, and a `brandedClassification` dimension. | https://developers.google.com/webmaster-tools/v1/searchanalytics/query | |
| O | URL Inspection API: `POST https://searchconsole.googleapis.com/v1/urlInspection/index:inspect`; 2,000 per day and 600 per minute per site. Index data only, no live test. | https://developers.google.com/webmaster-tools/limits | OAuth 2.0 required |
| O | PageSpeed Insights API v5: `GET https://www.googleapis.com/pagespeedonline/v5/runPagespeed`; default category performance, default strategy desktop. Google plans to discontinue CrUX data in this API and recommends the CrUX APIs. | https://developers.google.com/speed/docs/insights/v5/get-started | Requests without a key share a quota; on 2026-12-22 it answered HTTP 429 (daily quota used up) |
| O | CrUX API: `POST https://chromeuxreport.googleapis.com/v1/records:queryRecord`; 28-day rolling window, updated daily, about two days behind; 150 queries per minute. | https://developer.chrome.com/docs/crux/api | API key required |
| O | CrUX History API: weekly points, up to 40 collection periods, default 25. | https://developer.chrome.com/docs/crux/history-api | |
| O | Data usually appears after 2-3 days; dates use Pacific time. | https://support.google.com/webmasters/answer/96568 | Retention is not stated on that page; the report offers "Last 16 months" |

## Performance

| Class | Key finding | Source | Limitation |
|---|---|---|---|
| V | Good at the 75th percentile, split by mobile and desktop: LCP ≤ 2.5 s, INP ≤ 200 ms, CLS ≤ 0.1. Poor: LCP > 4.0 s, INP > 500 ms, CLS > 0.25. | https://web.dev/articles/vitals | |
| O | Core Web Vitals pass when LCP, INP and CLS are all good at the 75th percentile. Without enough INP data, LCP and CLS decide. Without LCP or CLS data there is no assessment. | https://developers.google.com/speed/docs/insights/v5/about | |
| V | FCP: good ≤ 1.8 s, poor > 3.0 s. Lighthouse mobile limits: TBT 200/600 ms, Speed Index 3.4/5.8 s. Desktop limits are stricter: LCP 1.2/2.4 s, FCP 0.9/1.6 s, TBT 150/350 ms, Speed Index 1.3/2.3 s. | https://web.dev/articles/fcp, https://developer.chrome.com/docs/lighthouse/performance/lighthouse-total-blocking-time, https://developer.chrome.com/docs/lighthouse/performance/speed-index, https://developer.chrome.com/docs/lighthouse/performance/lighthouse-largest-contentful-paint and https://developer.chrome.com/docs/lighthouse/performance/first-contentful-paint | Lab limits, not Core Web Vitals |
| V | Supporting metric TTFB: good ≤ 0.8 s, poor > 1.8 s. | https://web.dev/articles/ttfb | A rough guide, not a Core Web Vital |
| V | LCP target split: TTFB about 40%, load delay under 10%, load duration about 40%, render delay under 10%. | https://web.dev/articles/optimize-lcp | Proportions, not fixed times |
| V | INP ignores one highest interaction per 50. Clicks, taps and key presses count; scrolling and hovering do not. | https://web.dev/articles/inp | |
| V | CLS is the largest session window of unexpected shifts: under 1 s between shifts, 5 s maximum. Shifts within 500 ms of input are excluded. | https://web.dev/articles/cls | |
| V | A long task is over 50 ms. Use `scheduler.yield()` with a `setTimeout` fallback; `isInputPending` is no longer recommended. | https://web.dev/articles/optimize-long-tasks | |
| V | CrUX excludes pages that are noindex or non-200, strips query strings and fragments, and attributes single-page-app navigations to the landing page. iOS Chrome is not included. | https://developer.chrome.com/docs/crux/methodology | |
| V | Lighthouse 10 weights: TBT 30, LCP 25, CLS 25, FCP 10, Speed Index 10. | https://developer.chrome.com/docs/lighthouse/performance/performance-scoring | Lighthouse 13 kept scoring unchanged |
| V | Lighthouse 13 replaced many audits with `*-insight` audits. IDs differ between versions, so parse them dynamically. | https://developer.chrome.com/blog/lighthouse-13-0 | |
| O | Core Web Vitals are used by ranking systems, but good scores guarantee nothing. Other page experience aspects do not directly raise rankings. | https://developers.google.com/search/docs/appearance/page-experience | Relevance dominates |

## Structured data

| Class | Key finding | Source | Limitation |
|---|---|---|---|
| O | JSON-LD, Microdata and RDFa are all supported; JSON-LD is recommended. Valid markup never guarantees a rich result. | https://developers.google.com/search/docs/appearance/structured-data/sd-policies | |
| O | Mark up only what is visible on the page. A structured data manual action removes rich result eligibility but does not affect ranking. | same | |
| O | Gallery features: Article, Breadcrumb, Carousel, Course list, Dataset, Discussion forum, Education Q&A, Employer aggregate rating, Event, Image metadata, Job posting, Local business, Math solver, Movie, Organization, Product, Profile page, Q&A, Recipe, Review snippet, Software app, Speakable, Subscription and paywalled content, Vacation rental, Video. | https://developers.google.com/search/docs/appearance/structured-data/search-gallery | Dataset serves Dataset Search only |
| O | Per-type required and recommended properties are encoded in `scripts/lib/tseo/data/schema_rules.json`. | https://developers.google.com/search/docs/appearance/structured-data/ + type page | |
| O | Self-serving reviews on LocalBusiness and Organization pages are not eligible for stars, including embedded third-party widgets. | https://developers.google.com/search/docs/appearance/structured-data/review-snippet | |
| O | General guidelines: markup must describe content that visitors of this page see, with the most specific type, true and up to date. Image addresses must be crawlable and indexable. Duplicate pages carry the same markup. Several items on a page can be nested or connected with `@id`. If reviews are marked up, all visible ones belong in. | https://developers.google.com/search/docs/appearance/structured-data/sd-policies | Updated by Google on 2026-07-10, read on 2026-12-26 |
| O | Where Google and Schema.org differ, Google's documentation decides for Google Search. Few complete and accurate recommended properties are better than many poor ones. | https://developers.google.com/search/docs/appearance/structured-data/intro-structured-data | Read on 2026-12-26 |
| V | Schema.org 30.1 of 2026-09-16: 939 types and 1,538 properties, stored in `scripts/lib/tseo/data/schema_vocabulary.json`. Licence CC BY-SA 3.0. | https://schema.org/docs/developers.html and https://schema.org/docs/terms.html | Read on 2026-12-26; several releases a year |
| V | Schema.org is tolerant: text instead of an object, and properties on other types, are no errors there. Order of values is not defined without a list or `position`. | https://schema.org/docs/datamodel.html | Google is stricter for its features |
| O | Breadcrumb rich results show on desktop only. | https://developers.google.com/search/docs/appearance/structured-data/breadcrumb | |
| O | LocalBusiness: `opens` and `closes` both at `00:00` mean closed all day, together with `validFrom` and `validThrough` for holidays. | https://developers.google.com/search/docs/appearance/structured-data/local-business | Read on 2026-12-23 |
| O | ProfilePage suits forum and social profiles, author pages, "About me" pages of blogs and employee pages. It does not suit the home page of a store. | https://developers.google.com/search/docs/appearance/structured-data/profile-page | Read on 2026-12-23 |
| O | JobPosting only on the page of a single job. Expired jobs: 404 or 410, markup removed, or `validThrough` in the past. Delay can lead to a manual action. | https://developers.google.com/search/docs/appearance/structured-data/job-posting | Read on 2026-12-23 |
| O | Event: for a change keep all other properties and set `eventStatus` (`EventCancelled`, `EventPostponed`, `EventRescheduled` with `previousStartDate`). Times need a UTC offset. | https://developers.google.com/search/docs/appearance/structured-data/event | Events without a physical place are not supported |
| O | Course list: at least three courses, about 60 characters of the description are shown. Lists on one page link to anchors, overview pages to detail pages on the same domain. | https://developers.google.com/search/docs/appearance/structured-data/course and https://developers.google.com/search/docs/appearance/structured-data/carousel | Read on 2026-12-23 |
| O | Merchant listing: `shippingDetails` with one `deliveryTime` per entry; `merchantReturnDays` is required for a finite return window. Shipping and returns can also be described once for the organization. | https://developers.google.com/search/docs/appearance/structured-data/merchant-listing | Read on 2026-12-23 |

## International and mobile

| Class | Key finding | Source | Limitation |
|---|---|---|---|
| O | Hreflang by HTML, HTTP header or sitemap is equivalent. Each version lists itself and all others; missing return links can void the annotation. Language ISO 639-1, region ISO 3166-1 alpha-2, script ISO 15924. | https://developers.google.com/search/docs/specialty/international/localized-versions | `UK`, `EU` and `UN` have no effect as regions |
| O | Google does not use hreflang or `lang` to detect language. Avoid automatic redirects by assumed language. | https://developers.google.com/search/docs/specialty/international/managing-multi-regional-sites | |
| O | Googlebot sends no `Accept-Language` header; locale-adaptive pages may not be fully crawled. | https://developers.google.com/search/docs/specialty/international/locale-adaptive-pages | |
| O | Only the content shown on the mobile version is used for indexing. A mobile version is not required but strongly recommended. | https://developers.google.com/search/docs/crawling-indexing/mobile/mobile-sites-mobile-first-indexing | |

## Migrations and downtime

| Class | Key finding | Source | Limitation |
|---|---|---|---|
| O | Keep redirects at least 1 year. Redirect straight to the final URL; keep chains ideally at 3 or fewer and under 5. Permanent redirects do not lose PageRank. Mass redirects to the home page may be treated as soft 404s. | https://developers.google.com/search/docs/crawling-indexing/site-move-with-url-changes | |
| O | Small and medium sites should move all at once; most pages move within a few weeks. | same | |
| O | Change of Address is for domain or subdomain moves only: not HTTP to HTTPS, not www to non-www, not paths. Effects last 180 days. Subdomains are not included, so submit every variant. Do not chain moves; move several sites into one location one at a time. | https://support.google.com/webmasters/answer/9370220 | |
| O | Hosting moves: lower DNS TTL at least a week ahead, test on a temporary hostname, watch logs on both servers. | https://developers.google.com/search/docs/crawling-indexing/site-move-no-url-changes | |
| O | Maintenance: 503 with `Retry-After` for 1-2 days at most. Never return 503 for robots.txt during planned downtime. | https://developers.google.com/search/docs/crawling-indexing/pause-online-business | |

## AI search and AI crawlers

| Class | Key finding | Source | Limitation |
|---|---|---|---|
| O | Google AI features need no special files, chunking, rewriting or schema. A page must be indexed and snippet-eligible, and the site must be included in the Search generative AI control. | https://developers.google.com/search/docs/fundamentals/ai-optimization-guide | llms.txt neither helps nor harms Google visibility |
| O | Search Console has a "Search generative AI" setting (include, exclude, inherit). Default: include. It is not a ranking signal and does not affect training. | https://developers.google.com/search/docs/fundamentals/gen-ai-controls | |
| O | `Google-Extended` controls training and grounding for Gemini products outside Search. It is a robots.txt token, not a crawler, and does not affect Search. | https://developers.google.com/crawling/docs/google-extended | |
| O | A shared training opt-out token is announced for 2027. | https://developers.google.com/search/blog/2026/10/ai-training-control | Not live; do not deploy yet |
| O | Generative AI performance report: clicks, impressions and CTR by page, country, date and device. | https://support.google.com/webmasters/answer/16984139 | No query dimension |
| O | Google Search traffic is identifiable by the Referer origin; UK AI links carry `googsrc=ai-uk`. | https://developers.google.com/search/docs/monitor-debug/identify-google-search-traffic | |
| V | OpenAI: `OAI-SearchBot` (search), `GPTBot` (training), `ChatGPT-User` (user-triggered; robots.txt may not apply), `OAI-AdsBot`. Changes take about 24 hours. IP lists at `openai.com/{searchbot,gptbot,chatgpt-user,adsbot}.json`. | https://developers.openai.com/api/docs/bots | |
| V | Anthropic: `ClaudeBot` (training), `Claude-SearchBot` (search quality), `Claude-User` (user-triggered). Honours robots.txt and `Crawl-delay`. IP list at `https://claude.com/crawling/bots.json`. | https://support.claude.com/en/articles/8896518-does-anthropic-crawl-data-from-the-web-and-how-can-site-owners-block-the-crawler | |
| V | Perplexity: `PerplexityBot` (search), `Perplexity-User` (generally ignores robots.txt). Up to 24 hours for changes. | https://docs.perplexity.ai/docs/resources/perplexity-crawlers | |
| V | Microsoft: Microsoft Copilot sends its web search queries to the Bing search service and builds answers from the results. | https://learn.microsoft.com/en-us/microsoft-365/copilot/manage-public-web-access | Says nothing about how pages are chosen |
| V | Apple: `Applebot` respects robots.txt and ignores crawl-delay. Without its own group it follows the Googlebot group. `Applebot-Extended` does not crawl; it only controls training use. | https://support.apple.com/en-us/119829 | |

## Security and spam

| Class | Key finding | Source | Limitation |
|---|---|---|---|
| O | Cloaking means showing users and search engines different content to manipulate rankings. Paywalls and accessible tabs or accordions are not cloaking. | https://developers.google.com/search/docs/essentials/spam-policies | |
| O | Hacked content includes code, page and content injection, and redirects that fire only for some referrers, user agents or devices. | same | |
| O | Back button hijacking is a listed malicious practice. | same | |
| O | Monitor with the Security issues report and periodic `site:` searches; check logs for open-redirect abuse. | https://developers.google.com/search/docs/monitor-debug/security/prevent-malware | |
| O | Traffic drop triage: compare 16 months, check position change, then technical, security, spam, seasonality and moves. | https://developers.google.com/search/docs/monitor-debug/debugging-search-traffic-drops | |
| O | Not worth worrying about: meta keywords, heading order, word count targets, minor internal duplication. E-E-A-T is not itself a ranking factor. | https://developers.google.com/search/docs/fundamentals/seo-starter-guide | |

## Bing and IndexNow

| Class | Key finding | Source | Limitation |
|---|---|---|---|
| O | Bing crawlers: Bingbot, AdIdxBot, BingPreview, MicrosoftPreview, BingVideoPreview. Verify with the Verify Bingbot tool. Crawl rate is adjustable in Webmaster Tools. | https://www.bing.com/webmasters/help/which-crawlers-does-bing-use-8c184ec0 | |
| O | Bing honours `crawl-delay` per host, and it overrides the Webmaster Tools setting. | https://blogs.bing.com/webmaster/2012/5/To-crawl-or-not-to-crawl,-that-is-BingBot-s-questi/ | Old post, read through a search excerpt |
| O | Bingbot reverse DNS ends in `search.msn.com`. | https://blogs.bing.com/webmaster/2012/8/How-to-Verify-that-Bingbot-is-Bingbot/ | Read through a search excerpt |
| O | IndexNow: POST to `https://api.indexnow.org/indexnow`, up to 10,000 URLs, key file on the host. Participants: Amazon, Bing, Naver, Seznam, Yandex, Yep. **Google does not participate.** No indexing guarantee. | https://www.indexnow.org/faq | |

## Tools and vendors

| Class | Key finding | Source | Limitation |
|---|---|---|---|
| O | Search Console exports stop at 1,000 rows. Restricted users can read most reports; URL Inspection is "Fetch only" for them, and submitting sitemaps needs a full user or owner. | https://support.google.com/webmasters/answer/12919797 and https://support.google.com/webmasters/answer/7687615 | |
| O | Bulk data export to BigQuery: owners only, first export within 48 hours, data stays unless an expiry of at least 14 days is set. | https://support.google.com/webmasters/answer/12917675 | Storage and queries can cost money |
| O | OAuth scope `webmasters.readonly` gives read-only access to the Search Console API. | https://developers.google.com/webmaster-tools/v1/how-tos/authorizing | |
| V | `gcloud auth application-default login` needs an own OAuth client (`--client-id-file`) for scopes outside Google Cloud. | https://docs.cloud.google.com/sdk/gcloud/reference/auth/application-default/login | The route through gcloud was not run for this skill |
| O | Rich Results Test: result links are valid for about 90 days. It does not support site names; for those use the Schema Markup Validator. | https://support.google.com/webmasters/answer/7445569 and https://developers.google.com/search/docs/appearance/site-names | |
| V | Looker Studio was renamed Data Studio on 16 April 2026. The Search Console connector offers site or URL impressions per data source, not both. | https://docs.cloud.google.com/data-studio/release-notes and https://docs.cloud.google.com/data-studio/connect-to-search-console | |
| O | The Google Trends API is an alpha with applications; it covers a rolling five years. | https://developers.google.com/search/apis/trends | |
| V | CrUX Vis shows the data of the CrUX History API without a key. | https://developer.chrome.com/docs/crux/vis | |
| V | The DevTools Performance panel shows local LCP, CLS and INP and can compare them with field data after a one-time setup. | https://developer.chrome.com/docs/devtools/performance/overview | |
| V | Bing Webmaster Tools "AI Performance" (preview, February 2026) shows citations, cited pages and sample grounding queries. | https://blogs.bing.com/webmaster/2026/2/Introducing-AI-Performance-in-Bing-Webmaster-Tools-Public-Preview | A sample; says nothing about rank |
| V | Ahrefs Free (formerly Ahrefs Webmaster Tools): verified sites only, 5,000 crawl credits per project and month, counted for HTML pages with status 200. The MCP server needs the Lite plan or higher. | https://ahrefs.com/webmaster-tools and https://docs.ahrefs.com/en/mcp/docs/introduction | Plans change |
| V | Semrush Site Audit: 100 pages a month without a paid plan, 100,000 Pro, 300,000 Guru, 1,000,000 Business; 20,000 per audit (100,000 Business). API v3 for the audit is deprecated in favour of v4. | https://www.semrush.com/kb/31-site-audit and https://developer.semrush.com/api/v3/projects/site-audit/ | Plans change |
| V | DataForSEO OnPage: $0.00015 per page, $0.0015 with JavaScript, $0.0051 with browser rendering. | https://dataforseo.com/help-center/cost-of-onpage-api-parameters | Prices change |
| V | Sitebulb: 14-day trial, 10,000 or 500,000 URLs per audit depending on the desktop plan, scheduling only in Pro; exports can be saved automatically per project. | https://sitebulb.com/subscriptions/pricing/index/ and https://support.sitebulb.com/en/articles/9854016-data-exports-settings | Plans change |
| V | JetOctopus, Oncrawl and Lumar: crawl, logs, integrations, API or MCP as described on their own sites. | https://jetoctopus.com/, https://www.oncrawl.com/ and https://www.lumar.io/platform/ | Marketing pages; not tested |
| V | Chrome DevTools MCP server by the Chrome team; performance tools may send URLs to the CrUX API unless switched off. | https://github.com/ChromeDevTools/chrome-devtools-mcp | |
| V | `claude -p` runs Claude Code without interaction and loads hooks and MCP servers of the folder unless `--bare` is used. | https://code.claude.com/docs/en/headless | |
| V | WebPageTest belongs to LogicMonitor. One test needs no account. The free account has 150 runs a month and 30 places. API, private tests and schedules need the Professional plan. | https://www.logicmonitor.com/webpagetest | Read on 2026-12-26. The page gives two figures for the free history, 6 and 60 days |
| S | Bing Site Scan: 10,000 pages a month. | https://www.searchenginejournal.com/bing-site-scan-tool-audits-sites-for-technical-seo-issues/371480/ | From 2020 |
| S | Screaming Frog command-line options for version 24. | https://chrisleverseo.com/forum/t/screaming-frog-seo-spider-cli.150/ | Third party; confirm with `--help` |

## CMS and frameworks

| Class | Key finding | Source | Limitation |
|---|---|---|---|
| V | WordPress core: `/wp-sitemap.xml` since 5.5, 2,000 URLs per file, disabled when the site discourages indexing; posts include `lastmod` in current versions. | https://make.wordpress.org/core/2020/07/22/new-xml-sitemaps-functionality-in-wordpress-5-5/ and https://developer.wordpress.org/reference/classes/wp_sitemaps_posts/get_url_list/ | |
| V | WordPress `rel_canonical()` prints only on singular views. "Discourage search engines" outputs a noindex meta tag, not `Disallow: /`, since 5.3. The virtual robots.txt disallows `/wp-admin/` and allows `admin-ajax.php`. | https://developer.wordpress.org/reference/functions/rel_canonical/ and https://developer.wordpress.org/reference/functions/do_robots/ | |
| V | WordPress 6.4+: attachment pages are off for new sites, on for upgraded sites (`wp_attachment_pages_enabled`). | https://make.wordpress.org/core/2023/10/16/changes-to-attachment-pages/ | |
| V | WordPress looks for a similar slug when a URL is not found and redirects to it; the filter `do_redirect_guess_404_permalink` switches this off (5.5+). Site Health warns when autoloaded options exceed 800 KB (6.6+). | https://developer.wordpress.org/reference/functions/redirect_guess_404_permalink/ and https://developer.wordpress.org/reference/hooks/site_status_autoloaded_options_size_limit/ | |
| V | WordPress advises against running debug tools on live sites. | https://developer.wordpress.org/advanced-administration/debug/debug-wordpress/ | |
| V | Yoast omits the canonical on noindex and error pages and strips query strings from generated canonicals. Filters: `wpseo_canonical`, `wpseo_robots`, `wpseo_frontend_presenters`. | https://developer.yoast.com/features/seo-tags/canonical-urls/functional-specification/ | Default noindex list not confirmed |
| V | WooCommerce default bases: `product-category`, `product-tag`, empty attribute base. Changing permalinks does not add redirects for all old URLs. | https://woocommerce.com/document/permalinks/ | |
| V | Shopify: `robots.txt.liquid` in templates is an unsupported customization. Redirects fire only when the source URL returns 404. `seo.hidden` metafield hides from search and sitemap. | https://help.shopify.com/en/manual/promoting-marketing/seo/editing-robots-txt and https://help.shopify.com/en/manual/online-store/menus-and-links/url-redirect | |
| V | Shopify `within` filter creates `/collections/x/products/y` URLs with the same content as `/products/y`. | https://shopify.dev/docs/api/liquid/filters/within | |
| V | Next.js: `redirects()` sends 308 or 307; `redirect()` sends 307; `notFound()` returns 404 only before streaming starts, otherwise 200 plus noindex. Metadata may stream into the body for bots that run JavaScript (`htmlLimitedBots`). | https://nextjs.org/docs/app/api-reference/functions/not-found and https://nextjs.org/docs/app/api-reference/functions/generate-metadata | |
| V | Next.js nested metadata objects are replaced, not merged. | https://nextjs.org/docs/app/api-reference/functions/generate-metadata | Canonical inheritance from layouts is an inference: verify per app |
| V | Angular: per-route `RenderMode.Server`, `Client`, `Prerender`; static route status and headers; prerendered redirects become meta refresh. | https://angular.dev/guide/ssr | v22 |
| V | Nuxt 4: universal rendering by default; `routeRules` include `ssr`, `prerender`, `swr`, `isr`, `redirect`, `headers`, `noScripts`. | https://nuxt.com/docs/4.x/guide/concepts/rendering | |
| V | Vue: use SSR for SEO-critical async content. Gatsby: `Head` export from pages. React: hydration mismatches are bugs and are not patched reliably. | https://vuejs.org/guide/scaling-up/ssr.html, https://www.gatsbyjs.com/docs/reference/built-in-components/gatsby-head/, https://react.dev/reference/react-dom/client/hydrateRoot | |
| S | Webflow: global canonical in site settings, 301 redirects with CSV import. | https://help.webflow.com/hc/en-us/articles/33961263684115 | Page refused automated access; read through a search excerpt |
| V | WooCommerce core prints JSON-LD through `WC_Structured_Data`; an empty array returned to `woocommerce_structured_data_product` suppresses the product. Core adds `Disallow` rules for `add-to-cart=` and its log folders to the virtual robots.txt. | https://github.com/woocommerce/woocommerce/blob/trunk/plugins/woocommerce/includes/class-wc-structured-data.php and https://github.com/woocommerce/woocommerce/blob/trunk/plugins/woocommerce/includes/class-woocommerce.php | Development branch; older versions may differ |
| V | Sitemap addresses: SEOPress `/sitemaps.xml` (redirects the other common names); Rank Math and Yoast SEO `/sitemap_index.xml`. | https://www.seopress.org/support/guides/enable-xml-sitemaps/ | Yoast and Rank Math from observation; robots.txt names the address in use |
| V | WordPress filters: `robots_txt` (text and public flag), `get_canonical_url` (address and post), `document_title_parts`, `wp_sitemaps_posts_query_args` (arguments and post type). | https://developer.wordpress.org/reference/hooks/robots_txt/, https://developer.wordpress.org/reference/hooks/get_canonical_url/, https://developer.wordpress.org/reference/hooks/document_title_parts/, https://developer.wordpress.org/reference/hooks/wp_sitemaps_posts_query_args/ | |
| V | Yoast SEO: `wpseo_robots` filters the robots text and `wpseo_robots_array` the list; the result overrides the core value. Yoast removes the canonical and title output of the core. | https://github.com/Yoast/wordpress-seo/blob/trunk/src/presentations/indexable-presentation.php and https://github.com/Yoast/wordpress-seo/blob/trunk/src/integrations/front-end-integration.php | Development branch; older versions may differ |
| V | Rank Math: filters `rank_math/frontend/title`, `rank_math/frontend/robots` (array), `rank_math/frontend/canonical`. | https://rankmath.com/kb/filters-hooks-api-developer/ | Keys of the robots array are not documented there |
| V | Shopify: `robots.txt.liquid` replaces the generated file. A loop over `robots.default_groups` keeps the default rules. | https://shopify.dev/docs/storefronts/themes/architecture/templates/robots-txt-liquid | |
| V | Next.js: `app/robots.ts` and `app/sitemap.ts` return typed objects; sitemap entries accept `alternates.languages`, `images` and `videos`. | https://nextjs.org/docs/app/api-reference/file-conventions/metadata/sitemap and https://nextjs.org/docs/app/api-reference/file-conventions/metadata/robots | |
| V | Next.js 16: `priority` of `next/image` is deprecated. `preload` keeps the former behaviour; for most main images `loading="eager"` and `fetchPriority="high"` are advised. | https://nextjs.org/docs/app/api-reference/components/image | |
| V | React 19 moves `<title>`, `<meta>` and `<link>` to the head from any component. Several titles at once all stay there. | https://react.dev/reference/react-dom/components/title | |
| V | React Router: `prerender` in `react-router.config.ts` takes a list or a function, also with `ssr: false` for static hosting. | https://github.com/remix-run/react-router/blob/main/docs/how-to/pre-rendering.md | Framework mode only |
| V | Angular: `RESPONSE_INIT` changes the response during server rendering and is null in the browser, in the build and while prerendering. `priority` on `NgOptimizedImage` sets eager loading and high fetch priority. | https://angular.dev/guide/ssr and https://angular.dev/guide/image-optimization | v22 |
| V | Nuxt: `createError({ status, statusText, fatal })`; `fatal` shows the error page also in the browser. | https://nuxt.com/docs/4.x/api/utils/create-error | |
| V | Nginx: values of `map` may combine text and variables (1.11.0); `add_header` is inherited only if the current level has none; `always` since 1.7.5; `rewrite … permanent` sends 301. | https://nginx.org/en/docs/http/ngx_http_map_module.html, https://nginx.org/en/docs/http/ngx_http_headers_module.html, https://nginx.org/en/docs/http/ngx_http_rewrite_module.html | |
| V | Apache 2.4: `R=` with a status outside 300 to 399 drops the target and ends rewriting; `NE` prevents escaping of the target; `Header` accepts a condition with `expr=`. | https://httpd.apache.org/docs/2.4/rewrite/flags.html and https://httpd.apache.org/docs/2.4/mod/mod_headers.html | |

## Retired features and outdated advice

Correct these when a user or an old audit relies on them.

| Outdated advice | Current state | Source |
|---|---|---|
| Add FAQ markup for rich results | FAQ rich results stopped appearing on 2026-05-07; the documentation was removed in June 2026 | https://developers.google.com/search/updates |
| Add HowTo, Course info, Estimated salary, Learning video, Special announcement, Vehicle listing or Practice problem markup for rich results | Retired between 2023 and January 2026 | same |
| Add a sitelinks search box | Retired in November 2024 | same |
| Use `rel=next/prev` so Google understands pagination | Google no longer uses it | pagination source above |
| Ping Google with the sitemap URL | Not a documented submission method; use Search Console, the API or robots.txt | sitemap source above |
| Dynamic rendering for JavaScript sites | A workaround, not recommended | dynamic rendering source above |
| Use the Mobile-Friendly Test or the Mobile Usability report | Retired on 2023-12-01; Google points to Lighthouse | https://developers.google.com/search/blog/2023/04/page-experience-in-search |
| Set a target country in the International Targeting report | The report is deprecated | https://support.google.com/webmasters/answer/12474899 |
| Optimize First Input Delay | Replaced by INP in 2024 | vitals source above |
| Set crawl rate in Search Console | The setting no longer exists; use 429 or 503 briefly, or fix server capacity | reduce-crawl-rate source above |
| Use llms.txt to appear in Google AI features | Google Search does not use it | AI optimization source above |

## Known gaps

These could not be confirmed from a primary source on the verification date. State them as unverified:

- Screaming Frog's user guide and pricing pages refused automated access. The CLI options in `tools/screaming-frog.md` come from third-party examples; confirm with the tool's own `--help`.
- Shopify's default canonical for `/collections/x/products/y` is not stated in the pages read. Inspect the rendered page.
- Which archives each WordPress SEO plugin noindexes by default varies by version and settings. Inspect the output.
- Google does not publish the number of days before a "Crawled - currently not indexed" page is reconsidered.
