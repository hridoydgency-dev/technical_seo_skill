"""Compare what a site declares (sitemap), what a crawl finds and what Google reports."""
from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .gsc import INDEXED_VERDICTS
from .issues import make_issue
from .links import internal_edges
from .records import index_by_url, indexable_pages
from .sitemaps import SitemapCollection
from .urls import param_categories, top_directory

Rows = List[Dict[str, Any]]

# Page indexing reasons that name a technical cause. An indexable page with one of these has
# either been fixed since, or answers Googlebot differently. Matching uses lower-case fragments
# because the wording in Search Console has changed over the years.
TECHNICAL_REASONS = ("noindex", "not found (404)", "page with redirect", "redirect error", "blocked by robots.txt", "server error",
                     "alternate page with proper canonical", "blocked due to")
# Crawl states in which a page cannot stay in the index. A redirect is left out: it can be the right answer.
LOST_STATES = ("noindex", "client_error", "server_error", "network_error", "blocked_by_robots")
# Indexable URLs with these parameters are normally kept out of a sitemap on purpose.
UNLISTED_PARAMETERS = {"tracking", "session", "sort", "view", "search", "action", "filter", "pagination"}
ELIGIBLE_BUT_EXCLUDED = ("crawled - currently not indexed", "discovered - currently not indexed", "duplicate without user-selected canonical",
                         "duplicate, google chose different canonical than user", "soft 404")


def normalize_reason(text: str) -> str:
    """Lower-case a reason and use plain hyphens, so exports with typographic dashes match."""
    return " ".join(text.replace("\u2013", "-").replace("\u2014", "-").lower().split())


# --------------------------------------------------------------------------- sitemap and crawl

def compare_sitemap(records: Sequence[Dict[str, Any]], collection: SitemapCollection, home: Optional[str] = None,
                    crawl_complete: bool = True) -> Tuple[Rows, List[Dict[str, Any]]]:
    """Classify sitemap URLs by crawl result and list indexable pages the sitemaps leave out."""
    by_url = index_by_url(records)
    linked = {target for targets in internal_edges(records).values() for target in targets}
    listed = collection.urls
    source_of = {entry.url: entry.sitemap for entry in reversed(collection.entries)}
    rows: Rows = []
    bad_status, not_indexable = [], []
    for url in listed:
        record = by_url.get(url)
        if record is None:
            rows.append({"url": url, "in_sitemap": True, "in_crawl": False, "status": None, "state": "not checked", "linked": url in linked,
                         "finding": "not reached by the crawl; request it to check its status", "sitemap": source_of.get(url)})
            continue
        state, status = record["indexability"]["state"], record.get("status")
        finding = "ok"
        if state in ("redirect", "client_error", "server_error", "network_error", "other_status"):
            finding = f"does not return 200 ({state.replace('_', ' ')})"
            bad_status.append({"url": url, "observed": f"HTTP {status}" + (f" to {record['redirect_to']}" if record.get("redirect_to") else "")
                               if status else record["error"]["message"], "expected": "HTTP 200"})
        elif state != "indexable":
            finding = f"not indexable ({state.replace('_', ' ')})"
            not_indexable.append({"url": url, "observed": "; ".join(record["indexability"]["reasons"]), "expected": "only canonical, indexable URLs in the sitemap"})
        elif url not in linked and url != home:
            finding = "no internal link found (orphan candidate)"
        rows.append({"url": url, "in_sitemap": True, "in_crawl": True, "status": status, "state": state, "linked": url in linked,
                     "finding": finding, "sitemap": source_of.get(url)})
    listed_set = set(listed)
    missing = []
    for record in indexable_pages(records):
        url = record["url"]
        if url in listed_set:
            continue
        unlisted = not UNLISTED_PARAMETERS.isdisjoint(param_categories(url).values())
        if not unlisted:
            missing.append(url)
        rows.append({"url": url, "in_sitemap": False, "in_crawl": True, "status": 200, "state": "indexable", "linked": url in linked,
                     "finding": "parameter URL, rightly absent if it should not rank" if unlisted else "indexable but missing from the sitemaps", "sitemap": None})
    issues = []
    if bad_status:
        issues.append(make_issue("sitemap_non_200", [item["url"] for item in bad_status], population=listed, evidence=bad_status, source="sitemap and crawl"))
    if not_indexable:
        issues.append(make_issue("sitemap_not_indexable", [item["url"] for item in not_indexable], population=listed, evidence=not_indexable,
                                 source="sitemap and crawl"))
    if missing and listed:
        issues.append(make_issue("sitemap_missing_pages", missing, total=len(indexable_pages(records)), source="sitemap and crawl",
                                 evidence=[{"url": url, "observed": "indexable, not in any sitemap", "expected": "listed, if it should rank"} for url in missing]))
    order = {"ok": 1}
    rows.sort(key=lambda row: (order.get(row["finding"], 0), row["finding"], row["url"]))
    return rows, issues


def sitemap_file_issues(collection: SitemapCollection) -> List[Dict[str, Any]]:
    """Turn structural sitemap findings into issues: unusable files, and defects in usable ones."""
    broken, defects = [], []
    for item in collection.files:
        for finding in item.findings:
            if finding["severity"] != "low":
                target = broken if item.kind == "invalid" else defects
                target.append({"url": item.url, "observed": finding["message"], "expected": "a file that follows the sitemap protocol"})
    urls = [item.url for item in collection.files]
    issues = []
    for code, rows in (("sitemap_invalid", broken), ("sitemap_defect", defects)):
        if rows:
            issues.append(make_issue(code, [row["url"] for row in rows], population=urls, evidence=rows, source="sitemap"))
    return issues


# --------------------------------------------------------------------------- Search Console

def gsc_inventory(records: Sequence[Dict[str, Any]], *, indexed: Optional[Dict[str, Any]] = None,
                  excluded: Optional[Dict[str, Dict[str, Any]]] = None, performance: Optional[Dict[str, Dict[str, Any]]] = None,
                  inspections: Optional[Dict[str, Dict[str, Any]]] = None, sitemap_urls: Sequence[str] = (),
                  landing: Optional[Dict[str, Optional[float]]] = None) -> Rows:
    """Join crawl, sitemap, Search Console and analytics landing pages into one row per URL."""
    by_url, in_sitemap = index_by_url(records), set(sitemap_urls)
    reasons = {url: reason for reason, urls in (excluded or {}).items() for url in urls}
    every = dict.fromkeys([*by_url, *(indexed or {}), *reasons, *(performance or {}), *(inspections or {}), *(landing or {}), *in_sitemap])
    rows = []
    for url in every:
        record, inspection = by_url.get(url), (inspections or {}).get(url)
        numbers = (performance or {}).get(url) or {}
        if inspection and inspection.get("verdict"):
            status = "indexed" if inspection["verdict"] in INDEXED_VERDICTS else "not indexed"
            reason, source = inspection.get("coverage_state"), "URL Inspection"
        elif url in reasons:
            status, reason, source = "not indexed", reasons[url], "Page indexing export"
        elif url in (indexed or {}):
            status, reason, source = "indexed", None, "Page indexing export"
        elif numbers.get("impressions"):
            # A URL that earned impressions was shown in results during the exported period.
            status, reason, source = "shown in search", None, "Performance export"
        else:
            status, reason, source = "not in the supplied data", None, None
        rows.append({
            "url": url, "directory": top_directory(url), "in_crawl": record is not None, "in_sitemap": url in in_sitemap if in_sitemap else None,
            "http_status": record.get("status") if record else None, "crawl_state": record["indexability"]["state"] if record else None,
            "depth": record.get("depth") if record else None, "inlinks": record.get("inlinks") if record else None,
            "gsc_status": status, "gsc_reason": reason, "gsc_source": source, "clicks": numbers.get("clicks"), "impressions": numbers.get("impressions"),
            "sessions": (landing or {}).get(url),
            "google_canonical": (inspection or {}).get("google_canonical"), "user_canonical": (inspection or {}).get("user_canonical"),
            "last_crawl": (inspection or {}).get("last_crawl_time")})
    return rows


def analyze_gsc(rows: Rows) -> Tuple[Rows, List[Dict[str, Any]]]:
    """Add a finding to each inventory row and collect issues where the sources disagree."""
    found: Dict[str, Rows] = defaultdict(list)
    crawled = [row["url"] for row in rows if row["in_crawl"]]

    def note(code: str, row: Dict[str, Any], finding: str, observed: str, expected: str) -> None:
        row["finding"] = row["finding"] or finding
        found[code].append({"url": row["url"], "observed": observed, "expected": expected})

    for row in rows:
        row["finding"] = None
        state, status, reason = row["crawl_state"], row["gsc_status"], normalize_reason(row["gsc_reason"] or "")
        known = status in ("indexed", "shown in search")
        google, user = row["google_canonical"], row["user_canonical"]
        if google and user and google != user:
            note("gsc_canonical_differs", row, "Google chose another canonical", f"declared {user}, Google selected {google}",
                 "agreement, unless Google's choice is the better page")
        if row["clicks"] and state in LOST_STATES:
            note("gsc_traffic_lost", row, "earns clicks but cannot stay indexed", f"{row['clicks']:g} clicks in the export, now {state.replace('_', ' ')}",
                 "an indexable page, or a redirect to its replacement")
        elif status == "not indexed" and state == "indexable":
            if reason in ELIGIBLE_BUT_EXCLUDED or not any(text in reason for text in TECHNICAL_REASONS):
                note("gsc_eligible_not_indexed", row, "technically eligible, not indexed", row["gsc_reason"] or "not indexed", "indexed, if the page deserves it")
            else:
                note("gsc_reason_outdated", row, "Google's reason does not match the page today", f"Google: {row['gsc_reason']}; crawl: indexable",
                     "a recrawl by Google, or an explanation why Googlebot sees something else")
        elif known and state in ("noindex", "client_error", "blocked_by_robots", "server_error"):
            note("gsc_indexed_not_indexable", row, "in search, but not indexable now", f"{status}; crawl: {state.replace('_', ' ')}", "consistent signals")
        elif known and not row["in_crawl"]:
            note("gsc_indexed_not_in_crawl", row, "in search, not found by the crawl", "known to Google, no internal path found", "linked, redirected or removed on purpose")
        elif row["sessions"] and not row["in_crawl"]:
            row["finding"] = "receives visits, not found by the crawl"
        elif known and state == "canonicalized":
            row["finding"] = "in search, although it names another page as canonical"
        elif row["clicks"] and state == "redirect":
            row["finding"] = "earned clicks, now redirects: check that the target is the replacement"
    issues = [make_issue(code, [item["url"] for item in items], total=max(len(crawled), len(items)), evidence=items,
                         source="Search Console and crawl", detail=_reason_detail(code, items, rows)) for code, items in found.items()]
    rows.sort(key=lambda row: (row["finding"] is None, row["finding"] or "", -(row["clicks"] or 0), row["url"]))
    return rows, issues


def _reason_detail(code: str, items: Rows, rows: Rows) -> Optional[str]:
    if code != "gsc_eligible_not_indexed":
        return None
    chosen = {item["url"] for item in items}
    counts = Counter(row["gsc_reason"] or "no reason given" for row in rows if row["url"] in chosen)
    return "Reasons: " + ", ".join(f"{reason} ({count})" for reason, count in counts.most_common())


def segment(rows: Rows, field: str) -> Rows:
    """Count statuses per directory or crawl state, to see whether a problem sits in one section."""
    groups: Dict[Any, Counter] = defaultdict(Counter)
    for row in rows:
        groups[row[field]][row["gsc_status"]] += 1
    return sorted(({field: key, "urls": sum(counts.values()), **dict(counts)} for key, counts in groups.items()), key=lambda row: -row["urls"])
