"""Audit pipeline: combine every check on one crawl into a scored findings file."""
from __future__ import annotations

from dataclasses import dataclass, field
from statistics import median
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple
from urllib.parse import urlsplit

from .canonical import analyze_canonicals
from .common import log
from .coverage import compare_sitemap, sitemap_file_issues
from .crawler import CrawlConfig, Crawler, CrawlResult
from .hreflang import analyze_hreflang
from .inputs import completeness_notes
from .issues import DEFAULT_BUSINESS_IMPORTANCE, MAX_STORED_URLS, describe_scope, make_issue, rank
from .metadata import analyze_images, analyze_metadata, duplicate_content
from .net import HttpClient
from .records import effective_canonical, html_pages
from .redirects import check_variants
from .reporting import build_findings
from .robots import RobotsState, access_matrix, load_robots
from .sitemaps import SitemapCollection, discover_sitemaps
from .statuses import analyze_indexability, analyze_statuses, indexable_share, state_summary
from .structured_data import analyze_structured_data
from .urlchecks import analyze_links, analyze_security, analyze_urls
from .urls import host_of, top_directory, url_signature

Rows = List[Dict[str, Any]]


@dataclass
class AuditResult:
    """Everything an audit run produced."""

    findings: Dict[str, Any]
    records: Rows
    meta: Dict[str, Any]
    inventory: Rows
    tables: Dict[str, Rows] = field(default_factory=dict)


def merge_issues(issues: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Join issues with the same code that came from different checks."""
    merged: Dict[str, Dict[str, Any]] = {}
    for issue in issues:
        existing = merged.get(issue["code"])
        if existing is None:
            merged[issue["code"]] = dict(issue)
            continue
        known = set(existing["affected_urls"])
        added = [url for url in issue["affected_urls"] if url not in known]
        existing["affected_urls"] = (existing["affected_urls"] + added)[:MAX_STORED_URLS]
        existing["affected_count"] += len(added)
        totals = [value for value in (existing["affected_total"], issue["affected_total"]) if value]
        existing["affected_total"] = max(max(totals), existing["affected_count"]) if totals else None
        existing["evidence"] = (existing["evidence"] + [item for item in issue["evidence"] if item["url"] in set(added)])[:MAX_STORED_URLS]
        existing["sample"] = bool(existing.get("sample")) and bool(issue.get("sample"))
        existing["source"] = " and ".join(dict.fromkeys([existing["source"], issue["source"]]))
        if existing["scope"].get("kind") != "site":
            existing["scope"] = describe_scope(existing["affected_urls"])
        existing["detail"] = " ".join(filter(None, [existing["detail"], issue["detail"]])) or None
    return list(merged.values())


def robots_issues(state: RobotsState, records: Rows, home: str) -> List[Dict[str, Any]]:
    """Judge robots.txt itself, and the scripts and styles it blocks."""
    issues = []
    if state.availability == "unreachable":
        issues.append(make_issue("robots_unreachable", [state.url], source="robots.txt", evidence=[{"url": state.url, "observed": state.detail, "expected": "HTTP 200 or 404"}]))
        return issues
    decision = state.check(home, "Googlebot")
    if not decision.allowed:
        issues.append(make_issue("robots_blocks_site", [home], total=1, source="robots.txt", evidence=[{"url": home, "observed": decision.explain(), "expected": "Googlebot may crawl the home page"}]))
    lines = [finding for finding in state.robots.findings if finding["severity"] in ("high", "medium")]
    if lines:
        issues.append(make_issue("robots_syntax", [state.url], source="robots.txt", evidence=[
            {"url": state.url, "observed": f"line {item['line']}: {item['message']}", "expected": "a line every crawler reads the same way"} for item in lines]))
    blocked: Dict[str, str] = {}
    host = host_of(home)
    for record in html_pages(records):
        for src in [script["src"] for script in record.get("scripts") or [] if script["src"]] + list(record.get("stylesheets") or []):
            parts = urlsplit(src)
            if parts.netloc and parts.netloc.lower() != host:
                continue
            url = src if parts.netloc else f"{home.split('/', 3)[0]}//{host}/{src.lstrip('/')}"
            if url not in blocked and not state.check(url, "Googlebot").allowed:
                blocked[url] = state.check(url, "Googlebot").explain()
    if blocked:
        issues.append(make_issue("robots_blocks_resources", list(blocked), source="robots.txt and crawl", evidence=[
            {"url": url, "observed": reason, "expected": "CSS and JavaScript that pages need are crawlable"} for url, reason in blocked.items()]))
    return issues


def analyze_records(records: Rows, meta: Dict[str, Any], collection: Optional[SitemapCollection] = None,
                    template_hash: Optional[str] = None) -> Tuple[List[Dict[str, Any]], Dict[str, Rows], List[str]]:
    """Run every record-based check. Works on any crawl, live or imported."""
    home = meta.get("home_url") or records[0]["url"]
    imported = any(record.get("imported") for record in records)
    entries = collection.entries if collection else []
    sitemap_urls: Set[str] = {entry.url for entry in entries}
    notes: List[str] = []
    issues = analyze_statuses(records, home) + analyze_indexability(records, template_hash)
    canonical_table, found, unchecked = analyze_canonicals(records)
    issues += found
    if unchecked:
        notes.append(f"{len(unchecked)} canonical target(s) were not crawled, so their status is unknown, for example {unchecked[0]}.")
    issues += analyze_metadata(records) + analyze_urls(records, meta) + analyze_security(records, home)
    tables: Dict[str, Rows] = {"canonicals": canonical_table}
    if not imported:
        issues += analyze_images(records) + analyze_links(records, home, sitemap_urls)
        duplicates, found = duplicate_content(records)
        issues += found
        schema, found = analyze_structured_data(records)
        issues += found
        languages, found, missing = analyze_hreflang(records, entries)
        issues += found
        if missing:
            notes.append(f"{len(missing)} hreflang target(s) were not crawled, so their return links are unknown, for example {missing[0]}.")
        tables.update(duplicates=duplicates, structured_data=schema, hreflang=languages)
    if entries and collection:
        coverage, found = compare_sitemap(records, collection, home, meta.get("complete", True))
        issues += found
        tables["sitemap_coverage"] = coverage
    return issues, tables, notes


def build_inventory(records: Rows, sitemap_urls: Set[str], importance: Dict[str, int]) -> Rows:
    """One row per URL with the fields used to segment and prioritise."""
    return [{
        "url": record["url"], "status": record.get("status"), "indexability": record["indexability"]["state"], "reason": "; ".join(record["indexability"]["reasons"]),
        "canonical": effective_canonical(record), "in_sitemap": record["url"] in sitemap_urls if sitemap_urls else None, "depth": record.get("depth"), "inlinks": record.get("inlinks"),
        "content_type": record.get("content_type"), "directory": top_directory(record["url"]), "template": url_signature(record["url"]), "title": record.get("title"),
        "words": record.get("main_word_count", record.get("word_count")), "response_ms": record.get("elapsed_ms"), "importance": importance.get(record["url"], DEFAULT_BUSINESS_IMPORTANCE),
    } for record in records]


def summarize_crawl(records: Rows, meta: Dict[str, Any]) -> Dict[str, Any]:
    indexable, pages = indexable_share(records)
    times = [record["elapsed_ms"] for record in records if record.get("status") == 200 and record.get("elapsed_ms")]
    return {"urls_crawled": len(records), "crawl_complete": meta.get("complete", True), "html_pages": pages, "indexable_pages": indexable, "states": state_summary(records),
            "median_response_ms": int(median(times)) if times else None}


def run_audit(client: HttpClient, start_url: str, config: CrawlConfig, *, weights: Optional[Dict[str, float]] = None, importance: Optional[Dict[str, int]] = None,
              use_sitemaps: bool = True, audit_type: str = "full") -> AuditResult:
    """Run the full live pipeline: host variants, robots.txt, sitemaps, crawl, checks, scoring."""
    supplied = len(importance or {})
    importance = dict(importance or {})
    log.info("checking host variants")
    variants, issues, template_hash = check_variants(client, start_url)
    home_probe = client.fetch_follow(start_url)
    home = home_probe.url
    robots = load_robots(client, home)
    log.info("reading sitemaps")
    collection = discover_sitemaps(client, home, robots) if use_sitemaps and robots.availability != "unreachable" else SitemapCollection()
    log.info("crawling up to %d pages", config.max_pages)
    crawl: CrawlResult = Crawler(client, config, progress=lambda done, waiting: log.debug("%d crawled, %d queued", done, waiting)).crawl(start_url, collection.urls)
    records, meta = crawl.records, crawl.meta
    importance.setdefault(meta["home_url"], 5)
    issues += robots_issues(robots, records, meta["home_url"])
    if use_sitemaps:
        issues += sitemap_file_issues(collection)
        if not collection.files:
            issues.append(make_issue("sitemap_missing", [meta["home_url"]], source="robots.txt and common sitemap addresses", evidence=[
                {"url": meta["home_url"], "observed": "no Sitemap line in robots.txt and nothing at the usual addresses", "expected": "a sitemap of canonical URLs"}]))
        elif not collection.declared_in_robots:
            issues.append(make_issue("sitemap_undeclared", [collection.files[0].url], source="robots.txt", evidence=[
                {"url": collection.files[0].url, "observed": "not mentioned in robots.txt", "expected": f"Sitemap: {collection.files[0].url}"}]))
    found, tables, notes = analyze_records(records, meta, collection, template_hash)
    ranked = rank(merge_issues(issues + found), weights, importance)
    sample = [record["url"] for record in html_pages(records)][:50] or [meta["home_url"]]
    tables.update(host_checks=variants, crawler_access=access_matrix(robots, sample))
    limitations = completeness_notes(records, meta) + notes
    skipped = meta.get("skipped") or {}
    if skipped:
        limitations.append("Not requested on purpose: " + ", ".join(f"{reason} ({count})" for reason, count in skipped.items()) + ".")
    sources = [
        {"name": "Crawl", "status": "used", "detail": f"{len(records)} URLs, raw HTML" + ("" if meta["complete"] else ", incomplete")},
        {"name": "robots.txt", "status": {"unreachable": "failed", "absent": "not found"}.get(robots.availability, "used"), "detail": robots.detail if str(robots.status) in robots.detail else f"HTTP {robots.status or 'none'}: {robots.detail}"},
        {"name": "XML sitemaps", "status": "used" if collection.files else ("not found" if use_sitemaps else "skipped"), "detail": f"{len(collection.files)} file(s), {len(collection.urls)} URLs"},
        {"name": "Page importance", "status": "used" if supplied else "not supplied", "detail": f"{supplied} page(s) rated by business value or clicks" if supplied else "needed to weigh issues by business value"},
        {"name": "Search Console", "status": "not supplied", "detail": "needed for indexing status and Google-selected canonicals"},
        {"name": "Field performance data", "status": "not supplied", "detail": "needed for Core Web Vitals"},
        {"name": "Access logs", "status": "not supplied", "detail": "needed to see what Googlebot requests"}]
    findings = build_findings(meta["home_url"], audit_type, ranked, summary=summarize_crawl(records, meta), data_sources=sources, limitations=limitations,
                              errors=[{"subject": record["url"], "message": f"{record['error']['type']}: {record['error']['message']}"} for record in records if record.get("error")])
    in_sitemap = set(collection.urls)
    for record in records:
        record["in_sitemap"] = record["url"] in in_sitemap if in_sitemap else None
    return AuditResult(findings, records, meta, build_inventory(records, in_sitemap, importance), tables)


def importance_from_clicks(performance: Dict[str, Dict[str, Any]]) -> Dict[str, int]:
    """Derive page importance (1-5) from clicks: 5 for the pages behind the first half, 4 up to 80%, 3 for any clicks."""
    clicks = {url: values.get("clicks") or 0 for url, values in performance.items()}
    total, running = sum(clicks.values()), 0.0
    importance: Dict[str, int] = {}
    for url, count in sorted(clicks.items(), key=lambda item: -item[1]) if total else ():
        importance[url] = 5 if running < 0.5 * total else 4 if running < 0.8 * total else 3 if count else 2
        running += count
    return importance
