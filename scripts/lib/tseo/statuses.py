"""HTTP status, redirect and indexability analysis on page records."""
from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .issues import make_issue
from .links import broken_links, link_rows
from .net import REDIRECT_CODES
from .records import index_by_url, indexable_pages, is_html, resolve_chain, robots_directives, soft_404_signals
from .robots import UNREACHABLE as ROBOTS_UNREACHABLE
from .urls import bare_host, host_of

Rows = List[Dict[str, Any]]

# web.dev calls a time to first byte above 1.8 s poor. This is measured from wherever the tool runs.
SLOW_RESPONSE_MS = 1800
# Fewer than this many different old URLs sent to the home page can be deliberate.
HOME_REDIRECT_MINIMUM = 5


def is_downgrade(url: str, target: str) -> bool:
    """True when a redirect leaves https for http on the same site."""
    return url.startswith("https://") and target.startswith("http://") and bare_host(host_of(url)) == bare_host(host_of(target))


def status_rows(records: Sequence[Dict[str, Any]]) -> Rows:
    """One row per URL with its status and where a redirect ends."""
    by_url, rows = index_by_url(records), []
    for record in records:
        chain, outcome = resolve_chain(record["url"], by_url)
        final = by_url.get(chain[-1])
        rows.append({
            "url": record["url"], "status": record.get("status"),
            "result": record["indexability"]["state"] if record.get("indexability") else None,
            "redirect_to": record.get("redirect_to"), "hops": len(chain) - 1,
            "final_url": chain[-1] if len(chain) > 1 else None,
            "final_status": final.get("status") if final and len(chain) > 1 else None, "outcome": outcome,
            "elapsed_ms": record.get("elapsed_ms"), "inlinks": record.get("inlinks"),
            "error": (record.get("error") or {}).get("message"),
        })
    return rows


def analyze_statuses(records: Sequence[Dict[str, Any]], home: Optional[str] = None) -> List[Dict[str, Any]]:
    """Find error responses, broken links and redirect faults."""
    issues: List[Dict[str, Any]] = []
    by_url = index_by_url(records)
    urls = [record["url"] for record in records]

    def add(code: str, found: Rows, **options: Any) -> None:
        if found:
            issues.append(make_issue(code, [item["url"] for item in found], population=urls, evidence=found, **options))

    add("server_error", [
        {"url": r["url"], "observed": f"HTTP {r['status']}", "expected": "HTTP 200, or 404/410 if the page is gone"}
        for r in records if (r.get("status") or 0) >= 500])
    failed = [r for r in records if r.get("error") and r["error"]["type"] not in ("blocked_address", "invalid_url", "parser_error")]
    # An unknown certificate issuer can be the fault of this computer, so alone it proves nothing about the site.
    proven = [r for r in failed if r["error"]["type"] != "tls_unverified"]
    add("network_error", [{"url": r["url"], "observed": f"{r['error']['type']}: {r['error']['message']}", "expected": "an HTTP response"}
                          for r in proven or failed], evidence_class="verified" if proven else "potential")

    broken: Dict[str, Rows] = defaultdict(list)
    for row in broken_links(records):
        if row["internal"]:
            broken[row["target"]].append(row)
    if broken:
        issues.append(make_issue(
            "broken_internal_link", list(broken), population=urls,
            detail=f"{sum(len(rows) for rows in broken.values())} link(s) point at {len(broken)} URL(s) that return an error.",
            evidence=[{"url": target, "observed": f"{rows[0]['status']}, linked from {rows[0]['source']}"
                       + (f" and {len(rows) - 1} more" if len(rows) > 1 else ""),
                       "expected": "a link to a URL that returns 200"} for target, rows in broken.items()]))

    chains, loops, to_error, temporary, bad, insecure = [], [], [], [], [], []
    for record in records:
        if record.get("status") not in REDIRECT_CODES:
            continue
        url = record["url"]
        if not record.get("redirect_to"):
            bad.append({"url": url, "observed": f"HTTP {record['status']} without a usable Location header",
                        "expected": "a Location header with a valid URL"})
            continue
        if is_downgrade(url, record["redirect_to"]):
            insecure.append({"url": url, "observed": f"redirects to {record['redirect_to']}", "expected": "a target on https"})
        chain, outcome = resolve_chain(url, by_url)
        path = " -> ".join(chain)
        if outcome == "loop":
            loops.append({"url": url, "observed": path, "expected": "a redirect that ends at a 200 page"})
            continue
        final = by_url.get(chain[-1]) or {}
        if len(chain) > 2:
            chains.append({"url": url, "observed": f"{len(chain) - 1} hops: {path}", "expected": f"one hop to {chain[-1]}"})
        if outcome == "end" and (final.get("status") or 0) >= 400:
            to_error.append({"url": url, "observed": f"{path} (HTTP {final['status']})", "expected": "a relevant page that returns 200"})
        if record["status"] in (302, 303, 307):
            temporary.append({"url": url, "observed": f"HTTP {record['status']} to {record['redirect_to']}",
                              "expected": "301 or 308 if the move is permanent"})
    add("redirect_loop", loops)
    add("redirect_bad_location", bad)
    add("redirect_to_error", to_error)
    add("redirect_chain", chains)
    add("redirect_temporary", temporary)
    add("redirect_https_to_http", insecure)
    add("redirect_meta_refresh", [
        {"url": r["url"], "observed": f"meta refresh to {r['meta_refresh']['url']} after {r['meta_refresh']['delay']:g}s",
         "expected": "a server-side 301 or 308"}
        for r in records if (r.get("meta_refresh") or {}).get("url") and r["meta_refresh"]["url"] != r["url"]
        and r["meta_refresh"].get("delay") is not None])

    if home:
        homes = {home, *(r["url"] for r in records if r.get("redirect_to") == home and r["url"].rstrip("/") == home.rstrip("/"))}
        to_home = [r for r in records if r.get("status") in REDIRECT_CODES and r["url"] not in homes
                   and resolve_chain(r["url"], by_url)[0][-1] == home and r["url"].split("://")[-1].strip("/").count("/")]
        if len(to_home) >= HOME_REDIRECT_MINIMUM:
            add("redirect_to_home", [{"url": r["url"], "observed": f"redirects to the home page {home}",
                                      "expected": "the closest equivalent page, or 404/410 when none exists"} for r in to_home])

    redirecting = {r["url"]: r for r in records if r.get("status") in REDIRECT_CODES}
    linked: Dict[str, List[str]] = defaultdict(list)
    for row in link_rows(records):
        if row["target"] in redirecting:
            linked[row["target"]].append(row["source"])
    if linked:
        def final_address(target: str, source: str) -> str:
            end = resolve_chain(target, by_url)[0][-1]
            # A redirect that drops https is a fault of its own, not an address to link to.
            return "https" + end[4:] if is_downgrade(source, end) else end
        issues.append(make_issue(
            "link_to_redirect", list(linked), population=urls,
            detail=f"{sum(len(sources) for sources in linked.values())} internal link(s) go through a redirect.",
            evidence=[{"url": target, "observed": f"linked from {sources[0]}" + (f" and {len(sources) - 1} more" if len(sources) > 1 else ""),
                       "expected": f"link straight to {final_address(target, sources[0])}"} for target, sources in linked.items()]))

    slow = [r for r in records if r.get("status") == 200 and (r.get("elapsed_ms") or 0) > SLOW_RESPONSE_MS]
    if len(slow) >= 3:
        add("slow_response", [{"url": r["url"], "observed": f"{r['elapsed_ms']} ms until the response started",
                               "expected": "800 ms or less"} for r in slow])
    return issues


def analyze_indexability(records: Sequence[Dict[str, Any]], template_hash: Optional[str] = None) -> List[Dict[str, Any]]:
    """Find directives and page states that keep URLs out of the index, and contradictions between them."""
    issues: List[Dict[str, Any]] = []
    urls = [record["url"] for record in records]

    def add(code: str, found: Rows, **options: Any) -> None:
        if found:
            issues.append(make_issue(code, [item["url"] for item in found], population=urls, evidence=found, **options))

    noindex, unknown, nofollow, contradictions, unseen = [], [], [], [], []
    for record in records:
        directives = robots_directives(record)
        state = record["indexability"]["state"]
        if state == "noindex":
            noindex.append({"url": record["url"], "observed": record["indexability"]["reasons"][0],
                            "expected": "no noindex, if this page should appear in search"})
        if directives["unknown"] and is_html(record):
            unknown.append({"url": record["url"], "observed": ", ".join(directives["unknown"])[:200],
                            "expected": "documented directives such as noindex or nosnippet"})
        if directives["nofollow"] and state == "indexable":
            nofollow.append({"url": record["url"], "observed": "page-level nofollow on an indexable page",
                             "expected": "no nofollow, so links on the page can be followed"})
        for text in record["indexability"]["conflicts"]:
            if "cannot be seen" in text:
                unseen.append({"url": record["url"], "observed": text, "expected": "crawling allowed until the directive is processed"})
            elif "mixed signals" in text:
                contradictions.append({"url": record["url"], "observed": text, "expected": "one clear signal"})
    add("noindex_present", noindex)
    add("directive_unseen", unseen)
    add("directive_conflict", contradictions)
    add("robots_meta_unknown", unknown)
    add("page_nofollow", nofollow)

    # An unreadable robots.txt is a fault of the server (robots_unreachable), not a rule that blocks pages.
    blocked = [(r["url"], (r.get("robots") or {}).get("explanation")) for r in records
               if r["indexability"]["state"] == "blocked_by_robots" and (r.get("inlinks") or r.get("in_sitemap"))]
    add("robots_blocked_linked", [{"url": url, "observed": reason, "expected": "crawlable, if this URL should rank"}
                                  for url, reason in blocked if reason != ROBOTS_UNREACHABLE])
    soft = []
    for record in records:
        if record["indexability"]["state"] == "indexable":
            signals = soft_404_signals(record, template_hash)
            if signals:
                soft.append({"url": record["url"], "observed": "HTTP 200 but " + "; ".join(signals),
                             "expected": "404 or 410 for missing content, or a page with real content"})
    add("soft_404", soft)
    add("html_too_large", [{"url": r["url"], "observed": f"{r['bytes'] / 1048576:.1f} MB of HTML", "expected": "under 2 MB"}
                           for r in records if is_html(r) and r.get("bytes", 0) > 2 * 1024 * 1024])
    add("content_requires_js", [
        {"url": r["url"], "observed": f"{r.get('word_count')} words in the raw HTML, empty app container #{r['app_roots'][0]}",
         "expected": "main content in the server response"}
        for r in records if r.get("status") == 200 and r.get("app_roots") and (r.get("word_count") or 0) < 30])
    return issues


def state_summary(records: Sequence[Dict[str, Any]]) -> Dict[str, int]:
    """Count records per indexability state, most common first."""
    return dict(Counter(record["indexability"]["state"] for record in records).most_common())


def indexable_share(records: Sequence[Dict[str, Any]]) -> Tuple[int, int]:
    """Return (indexable HTML pages, all HTML pages with status 200)."""
    pages = [record for record in records if record.get("status") == 200 and "titles" in record]
    return len(indexable_pages(records)), len(pages)
