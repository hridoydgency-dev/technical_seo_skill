# Bing Webmaster Tools

Read this when Bing traffic, Microsoft Copilot citations or IndexNow matter, or when a second opinion next to Search Console is useful.

## Overview

**Purpose.** Microsoft's record of how Bing crawls, indexes and shows a site. Microsoft documents that Copilot sends its web queries to the Bing search service, so a page missing from Bing cannot be found that way.

**Best for.** Checking whether a problem affects only Google, finding Bingbot blocks, notifying Bing of changed URLs, seeing citations in AI answers.

**Key features.** Search performance, URL Inspection, Site Explorer, Site Scan (a crawler with an issue list), sitemaps, crawl control by hour, Verify Bingbot, robots.txt tester, backlinks, IndexNow insights, and "AI Performance" (preview since February 2026).

**Data.** Clicks, impressions and queries from Bing; index state and discovered markup per URL; crawl errors; cited pages, citation counts and sample "grounding queries" from Copilot and Bing's AI answers.

**Limits.** Much smaller volume than Google in most markets, so small changes are noise. AI Performance shows a sample and aggregates several products; it says nothing about position or about clicks. Site Scan has a monthly page limit (10,000 were reported in 2020; look up the current value in the tool).

**Access.** A verified site. Verification can be imported from Google Search Console, which asks for access to that account: let the user decide this.

**Workflow.**
1. Compare the trend with Search Console. Both fall: suspect the site or the demand. Only Google falls: suspect a Google-specific cause.
2. Inspect the affected URLs. Look for "blocked" states and the last crawl.
3. Check that Bingbot gets the same answer as a browser: `scripts/rendering/compare_user_agents.py --url https://example.com`
4. Verify suspicious "Bingbot" visitors: `verify_bots.py`, or the Verify Bingbot tool. The host name must end in `search.msn.com`.
5. Read crawl control before blaming the server: a `crawl-delay` in robots.txt slows Bingbot and overrides the setting here.

**Export.** Tables can be downloaded as CSV.

**Automation.** The Webmaster API (key from the settings) offers traffic, crawl and URL submission calls. For notifying search engines of changes prefer IndexNow, an open protocol that needs only a key file on the host.

## IndexNow

```bash
curl -s -X POST "https://api.indexnow.org/indexnow" -H "Content-Type: application/json; charset=utf-8" \
  -d '{"host":"www.example.com","key":"0123456789abcdef","keyLocation":"https://www.example.com/0123456789abcdef.txt","urlList":["https://www.example.com/new-page"]}'
```

- Submit only URLs that were added, changed or deleted, right after the change. Up to 10,000 per request.
- `200` and `202` mean received, not indexed. `403` means that the key was not found, `422` that URLs do not belong to the host, `429` too many requests.
- **Google does not take part.** IndexNow changes nothing in Google Search.
- Sending notifications acts on behalf of the site: ask first, and let the CMS or the deployment do it regularly.

## Differences from Google worth checking

| Topic | Bing | Google |
|---|---|---|
| `crawl-delay` | Honoured | Ignored |
| Crawl rate setting | Available, per hour | Gone since 2024 |
| IndexNow | Yes | No |
| `noarchive`, `nocache` | May still be read | Not used any more |
