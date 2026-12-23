"""Parameter inventory, crawl trap signals, duplicate URL variants and structural URL findings."""
from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any, Dict, Iterable, List, Sequence, Set, Tuple
from urllib.parse import urlsplit

from .issues import make_issue
from .links import link_rows, orphan_candidates, uncrawlable_links
from .records import html_pages, indexable_pages
from .urls import (PARAM_GUIDANCE, classify_param, has_repeated_segments, is_local_host, param_categories, query_params, top_directory, url_findings,
                   url_signature, variant_key)

Rows = List[Dict[str, Any]]

# Parameters in these groups rarely deserve an indexable URL of their own.
RARELY_INDEXABLE = {"tracking", "session", "sort", "view", "search", "action"}
# One path with this many parameter combinations is worth a look even on a small crawl.
TRAP_VARIATIONS = 50
STRUCTURE_LABELS = {"uppercase": "upper-case letters", "underscore": "underscores", "double_slash": "double slashes", "space_in_path": "spaces",
                    "long": "more than 200 characters", "deep_path": "more than 6 folders", "param_without_value": "a parameter without a value",
                    "many_params": "more than 3 parameters", "repeated_param": "a repeated parameter"}
# More clicks than this from the home page makes discovery slower on most sites.
DEEP_CLICKS = 4


def parameter_rows(urls: Iterable[str]) -> Rows:
    """Summarise every query parameter found in a set of URLs."""
    usage: Dict[Tuple[str, str], Dict[str, Any]] = {}
    for url in dict.fromkeys(urls):
        path = urlsplit(url).path
        for name, value in query_params(url):
            item = usage.setdefault((name, classify_param(name, path)), {"urls": set(), "values": Counter(), "paths": Counter()})
            item["urls"].add(url)
            item["values"][value] += 1
            item["paths"][path] += 1
    rows = [{"parameter": name, "category": category, "urls": len(item["urls"]), "distinct_values": len(item["values"]),
             "example_values": [value for value, _ in item["values"].most_common(3)], "top_path": item["paths"].most_common(1)[0][0],
             "example_url": next(iter(sorted(item["urls"]))), "guidance": PARAM_GUIDANCE[category]}
            for (name, category), item in usage.items()]
    return sorted(rows, key=lambda row: (-row["urls"], row["parameter"]))


def known_urls(records: Sequence[Dict[str, Any]], meta: Dict[str, Any]) -> List[str]:
    """Every internal URL seen: crawled, linked, or skipped by the crawler's safety rules."""
    urls: Dict[str, None] = {record["url"]: None for record in records}
    for row in link_rows(records):
        urls.setdefault(row["target"], None)
    for examples in (meta.get("skipped_examples") or {}).values():
        for url in examples:
            urls.setdefault(url, None)
    return list(urls)


def analyze_urls(records: Sequence[Dict[str, Any]], meta: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Report URL patterns that create duplicates, waste crawling or trap crawlers."""
    issues: List[Dict[str, Any]] = []
    every = known_urls(records, meta)
    pages = indexable_pages(records)
    indexable = [record["url"] for record in pages]

    def add(code: str, found: Rows, population: Sequence[str], **options: Any) -> None:
        if found:
            issues.append(make_issue(code, [item["url"] for item in found], population=population, evidence=found, **options))

    session = [url for url in every if "session" in param_categories(url).values() or "session_in_path" in url_findings(url)]
    add("url_session_id", [{"url": url, "observed": "session identifier in the URL", "expected": "session state in a cookie"} for url in session], every)
    found = []
    for url in indexable:
        weak = {name: kind for name, kind in param_categories(url).items() if kind in RARELY_INDEXABLE}
        if weak and url not in session:
            found.append({"url": url, "observed": ", ".join(f"{name} ({kind})" for name, kind in weak.items()) + " on an indexable page",
                          "expected": "a canonical to the clean URL, or no crawlable link to it"})
    add("url_parameters_indexable", found, indexable)

    traps = [{"url": url, "observed": "path segments repeat", "expected": "a relative link fixed to an absolute one"}
             for url in every if has_repeated_segments(urlsplit(url).path)]
    patterns: Dict[str, List[str]] = defaultdict(list)
    for url in every:
        if urlsplit(url).query:
            patterns[urlsplit(url).path + "?" + url_signature(url).partition("?")[2]].append(url)
    for pattern, urls in patterns.items():
        if len(urls) >= TRAP_VARIATIONS:
            traps.append({"url": urls[0], "observed": f"{len(urls)} variations of {pattern}", "expected": "a limited set of crawlable combinations"})
    add("url_crawl_trap", traps, every)

    variants: Dict[str, List[str]] = defaultdict(list)
    for url in indexable:
        variants[variant_key(url)].append(url)
    groups = [urls for urls in variants.values() if len(urls) > 1]
    if groups:
        issues.append(make_issue("url_variants", [url for urls in groups for url in urls], population=indexable,
                                 evidence=[{"url": urls[0], "observed": "also answers 200 at " + ", ".join(urls[1:4]),
                                            "expected": "one address; the others redirect to it"} for urls in groups]))
    structure = []
    for url in indexable:
        labels = [STRUCTURE_LABELS[code] for code in url_findings(url) if code in STRUCTURE_LABELS]
        if labels:
            structure.append({"url": url, "observed": "contains " + ", ".join(labels), "expected": "short, lower-case, hyphenated paths for new URLs"})
    add("url_structure", structure, indexable)

    tracked: Dict[str, List[str]] = defaultdict(list)
    for row in link_rows(records):
        if "tracking" in param_categories(row["target"]).values():
            tracked[row["target"]].append(row["source"])
    add("internal_tracking_links", [{"url": target, "observed": f"linked from {sources[0]}" + (f" and {len(sources) - 1} more" if len(sources) > 1 else ""),
                                     "expected": "internal links without campaign parameters"} for target, sources in tracked.items()], every)
    return issues


def analyze_links(records: Sequence[Dict[str, Any]], home: str, sitemap_urls: Set[str] = frozenset()) -> List[Dict[str, Any]]:
    """Report uncrawlable navigation, orphan candidates, deep pages and links without a name."""
    issues: List[Dict[str, Any]] = []
    pages = html_pages(records)
    urls = [record["url"] for record in pages]
    if any(record.get("imported") for record in records):
        return issues
    by_page: Dict[str, Rows] = defaultdict(list)
    for row in uncrawlable_links(pages):
        by_page[row["source"]].append(row)
    if by_page:
        issues.append(make_issue("link_uncrawlable", list(by_page), population=urls, evidence=[
            {"url": url, "observed": f"{len(rows)} element(s), for example {rows[0]['anchor'] or rows[0]['href']!r}: {rows[0]['problem']}",
             "expected": "<a href> with a real URL"} for url, rows in by_page.items()]))
    if sitemap_urls:
        orphans = [row for row in orphan_candidates(records, {"sitemap": sitemap_urls}, home) if row["indexability"] in ("indexable", "unknown")]
        if orphans:
            issues.append(make_issue("orphan_candidate", [row["url"] for row in orphans], total=len(sitemap_urls), source="crawl and sitemap", evidence=[
                {"url": row["url"], "observed": "in the sitemap, no internal link found", "expected": "at least one crawlable internal link"} for row in orphans]))
    deep = sorted((record for record in indexable_pages(records) if (record.get("depth") or 0) > DEEP_CLICKS), key=lambda record: -record["depth"])
    if deep:
        issues.append(make_issue("deep_page", [record["url"] for record in deep], population=urls, evidence=[
            {"url": record["url"], "observed": f"{record['depth']} clicks from the home page", "expected": f"{DEEP_CLICKS} clicks or fewer for important pages"}
            for record in deep]))
    nameless: Dict[str, int] = {}
    for record in pages:
        count = sum(1 for link in record.get("links") or [] if link["url"] and link.get("internal") and not link["text"] and not link["noscript"])
        if count:
            nameless[record["url"]] = count
    if nameless:
        issues.append(make_issue("link_without_text", list(nameless), population=urls, evidence=[
            {"url": url, "observed": f"{count} internal link(s) without text, image alt or label", "expected": "descriptive anchor text"}
            for url, count in nameless.items()]))
    return issues


def analyze_security(records: Sequence[Dict[str, Any]], home: str) -> List[Dict[str, Any]]:
    """Report insecure delivery that affects canonical choice, page experience or trust."""
    issues: List[Dict[str, Any]] = []
    pages = html_pages(records)
    urls = [record["url"] for record in pages]
    mixed = [{"url": record["url"], "observed": f"{len(record['insecure_resources'])} http:// resource(s), for example "
              f"{record['insecure_resources'][0][1][:100]}", "expected": "https:// for every resource"} for record in pages if record.get("insecure_resources")]
    if mixed:
        issues.append(make_issue("mixed_content", [item["url"] for item in mixed], population=urls, evidence=mixed))
    insecure = [{"url": record["url"], "observed": "page served over http:// without a redirect", "expected": "a 301 to the https:// URL"}
                for record in pages if record["url"].startswith("http://") and not is_local_host(record["url"])]
    if insecure:
        issues.append(make_issue("http_page", [item["url"] for item in insecure], population=urls, evidence=insecure))
    front = next((record for record in pages if record["url"] == home), None)
    if front and home.startswith("https://") and not front.get("imported") and "strict-transport-security" not in front.get("headers", {}):
        issues.append(make_issue("hsts_missing", [home], total=len(urls), evidence=[
            {"url": home, "observed": "no Strict-Transport-Security header", "expected": "HSTS once every host works over HTTPS"}]))
    return issues


def directory_summary(records: Sequence[Dict[str, Any]]) -> Rows:
    """Pages, indexable share and average depth per top-level directory."""
    groups: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for record in records:
        groups[top_directory(record["url"])].append(record)
    rows = []
    for directory, members in groups.items():
        depths = [record["depth"] for record in members if record.get("depth") is not None]
        rows.append({"directory": directory, "urls": len(members),
                     "indexable": sum(1 for record in members if record["indexability"]["state"] == "indexable"),
                     "average_depth": round(sum(depths) / len(depths), 1) if depths else None,
                     "states": ", ".join(f"{state} {count}" for state, count in
                                         Counter(record["indexability"]["state"] for record in members).most_common(4))})
    return sorted(rows, key=lambda row: -row["urls"])
