# AI search and discoverability

Read this for AI Overviews and AI Mode, AI crawlers in robots.txt and logs, llms.txt, and questions such as "how do we appear in ChatGPT".

This field changes monthly. If more than three months have passed since the verification date in [sources.md](sources.md), re-read the linked vendor pages before you rely on names or rules.

## Contents

- [Concept](#concept)
- [How it works](#how-it-works): Google, other systems, who crawls for what
- [SEO implications](#seo-implications)
- [Common problems](#common-problems)
- [Diagnostic method](#diagnostic-method)
- [Tools](#tools)
- [Implementation](#implementation)
- [Validation](#validation)
- [Troubleshooting](#troubleshooting)
- [Prevention](#prevention)

## Concept

"AI search" covers several systems with different crawlers, indexes and rules. Statements about one do not hold for another. Two boundaries keep the advice honest:

- **What is documented:** crawler names, robots.txt behaviour, IP lists, Google's requirements for its AI features.
- **What is not documented:** how a system chooses its sources, weights pages or builds its index. Do not claim that a particular system uses a particular index or ranking method unless the operator says so. "Nobody outside the company knows" is a valid answer.

## How it works

### Google

- AI Overviews and AI Mode use the normal Google index. A page qualifies when it is indexed and may be shown with a snippet, and when the site is not excluded in Search Console.
- No special markup, no special files, no rewriting into "chunks" is needed. That is Google's own statement.
- **Controls:** `nosnippet`, `max-snippet` and `data-nosnippet` also limit use in these features. Search Console has the setting "Search generative AI" (include, exclude, inherit). Default is include. Excluding has no effect on normal rankings.
- **`Google-Extended`** is a token in robots.txt, not a crawler. It governs training and grounding for Gemini products outside Search. It has no influence on Search or on AI Overviews.

### Other systems

| Operator | Token | Purpose | robots.txt |
|---|---|---|---|
| OpenAI | `OAI-SearchBot` | Search in ChatGPT | Respected |
| OpenAI | `GPTBot` | Training | Respected |
| OpenAI | `ChatGPT-User` | Visits on behalf of a user | May not apply |
| Anthropic | `ClaudeBot` | Training | Respected, including `Crawl-delay` |
| Anthropic | `Claude-SearchBot` | Search quality | Respected |
| Anthropic | `Claude-User` | Visits on behalf of a user | Respected |
| Perplexity | `PerplexityBot` | Search results | Respected |
| Perplexity | `Perplexity-User` | Visits on behalf of a user | Generally ignored |
| Apple | `Applebot` | Siri, Spotlight, Safari | Respected. Without an own group it follows the Googlebot group |
| Apple | `Applebot-Extended` | Training only, does not crawl | Token |
| Microsoft | `Bingbot` | Bing index. Microsoft documents that Microsoft Copilot takes its web results from the Bing search service | Respected |

**The distinction that matters most:** training, search and visits on request are separate. A company can block training and still allow search. Blocking everything with "bot" in the name also removes the site from those searches.

### Rendering

Google renders JavaScript. Apple states that its crawler may do so. OpenAI, Anthropic and Perplexity do not document it. Working assumption, marked as such: only what is in the HTML response is safe.

## SEO implications

- The basis is ordinary technical SEO: crawlable, indexable, fast, content in the HTML, clear entities, consistent facts.
- There is no documented method that guarantees a mention. Do not sell one.
- Visits from these systems are measurable. Reach within the answers is measurable only in part. Google's generative AI report shows pages, countries, dates and devices, but no queries.
- `llms.txt` is a proposal by third parties. Google does not use it. For others there is no confirmation of an effect. It does no harm and costs maintenance.

## Common problems

| Problem | Evidence | Root causes to test |
|---|---|---|
| AI search crawler blocked without intent | `run_audit.py`, table "crawler_access" | Rule against AI training that also names search bots, CDN default "block AI bots" |
| Blocked in the firewall although robots.txt allows it | 403 in the log for verified IPs | Bot management |
| Content only after JavaScript | `content_requires_js` | Client-side rendering |
| Facts contradict each other | Name, address, prices differ between pages, markup, profiles | No single source of truth |
| Site does not appear in Google's AI features | Snippet rules, exclusion in Search Console, not indexed | Old `nosnippet`, setting changed |
| High load from crawlers | Log | One operator, wrong IPs, endless URLs |

## Diagnostic method

1. **Clarify the goal.** Visibility, protection of content from training, less load? The answers contradict each other in part.
2. **Read the current access** per crawler.
   ```
   scripts/robots/parse_robots.py --site https://example.com --test https://example.com/guides/boot-care
   ```
3. **Compare with reality:** CDN settings and the log, with verified IPs.
   ```
   scripts/logs/analyze_logs.py access.log --site https://example.com --fetch-ranges --view crawlers
   ```
4. **Check Google's requirements** for a sample: indexed, no `nosnippet`, setting in Search Console.
5. **Read the raw HTML** of important pages: is the answer to the main question in the text, together with name, place, price, date?
   ```
   scripts/rendering/compare_rendered.py --url https://example.com/guides/boot-care
   ```
6. **Compare entity facts:** company name, address, opening hours, people, prices in page, markup, business profile and important directories.
7. **Measure** with referrers in analytics and the generative AI report. Single test questions in a chat are anecdotes: answers vary by user, place and time.

## Tools

| Tool | Use |
|---|---|
| `parse_robots.py`, `run_audit.py` | Access per search and AI crawler |
| `analyze_logs.py --fetch-ranges` | Real visits, verified with the operators' IP lists |
| Search Console: generative AI report and setting | Google only |
| Analytics by referrer | Visits from `chatgpt.com`, `perplexity.ai` and others |

Commercial "AI visibility" tools run sample questions. Treat their figures as samples, and ask for number, dates and wording of the questions.

## Implementation

**Allow search, refuse training.** Whether a company wants this is a business decision. Present both sides and let the owner decide:

```robots
# Training: refused
User-agent: GPTBot
User-agent: ClaudeBot
User-agent: Google-Extended
User-agent: Applebot-Extended
Disallow: /

# Search and everything else: the general rules
User-agent: *
Disallow: /search
Disallow: /cart

Sitemap: https://www.example.com/sitemap.xml
```

A crawler with its own group ignores the `*` group. If you add a group for `OAI-SearchBot`, repeat the general rules in it.

robots.txt is a request. Operators that ignore it must be handled in the firewall, based on verified addresses.

**Content that can be quoted correctly** is the same content that helps people:

- Answer the question of the page early, in complete sentences that make sense alone.
- Name things: product, place, unit, date. "It costs 45 euros" is weaker than "Resoling a hiking boot costs 45 euros (as of December 2026)".
- Tables with header cells and units. Headings that say what follows.
- Author, date and sources visible.
- One canonical page per topic instead of five similar ones.

**Entity clarity:** an about page with verifiable facts, `Organization` markup with `sameAs` links to real profiles, the same spelling everywhere. This is orderly data, not a ranking trick.

## Validation

- `parse_robots.py --proposed` shows the intended access per crawler before the change, and `--site` after it. Operators name up to 24 hours for changes to take effect.
- Logs show the search crawlers with status 200, and refused crawlers only fetching robots.txt.
- Googlebot access is unchanged.

## Troubleshooting

| Observation | Likely cause | Check |
|---|---|---|
| Blocked crawler still appears in the log | Forged user agent, visits on request, not yet reread | Verify IP, compare token and time |
| Site excluded from Google AI features, still visible in one | Change takes days, or a normal result with a snippet | Setting, date |
| Site mentioned with wrong facts | Old copies, other sources, invention by the model | Correct own and prominent sources. There is no direct correction channel in most systems |
| Traffic falls while impressions remain | Answers on the results page, position, season | Compare queries, positions, devices. Do not blame AI without evidence |

## Prevention

- Review the list of crawlers and the decision about them twice a year, with an owner.
- After CDN updates, check whether new default rules block AI or search crawlers.
- Announced for 2027: a common opt-out token for training in robots.txt. Do not deploy it before the operators support it.

Sources: [sources.md](sources.md), section "AI search and AI crawlers".
