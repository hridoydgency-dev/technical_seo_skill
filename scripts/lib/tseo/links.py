"""Internal link graph: inlinks, click depth, relative link score, broken links and orphan candidates."""
from __future__ import annotations

from collections import defaultdict, deque
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set, Tuple

from .net import REDIRECT_CODES
from .records import effective_canonical

# The usual PageRank damping value. Only the relative order of results is meaningful here.
DAMPING = 0.85
ITERATIONS = 30


def internal_edges(records: Iterable[Dict[str, Any]], follow_only: bool = False) -> Dict[str, List[str]]:
    """Return {source: [unique internal targets]} from crawlable links outside <noscript>."""
    edges: Dict[str, List[str]] = {}
    for record in records:
        if (record.get("indexability") or {}).get("state") in ("redirect", "client_error", "server_error"):
            continue
        targets: Dict[str, None] = {}
        for link in record.get("links") or []:
            if link["url"] and link.get("internal") and not link["noscript"] and link["url"] != record["url"] \
                    and not (follow_only and link["nofollow"]):
                targets.setdefault(link["url"], None)
        edges[record["url"]] = list(targets)
    return edges


def count_inlinks(records: Sequence[Dict[str, Any]]) -> Dict[str, int]:
    """Number of distinct internal pages linking to each URL."""
    counts: Dict[str, int] = defaultdict(int)
    for targets in internal_edges(records).values():
        for target in targets:
            counts[target] += 1
    return dict(counts)


def compute_depths(records: Sequence[Dict[str, Any]], home: str) -> Dict[str, int]:
    """Clicks from the home page. A redirect hop costs nothing; unreachable URLs are absent."""
    edges = internal_edges(records)
    redirects = {record["url"]: record["redirect_to"] for record in records
                 if record.get("status") in REDIRECT_CODES and record.get("redirect_to")}
    depths = {home: 0}
    queue = deque([home])
    while queue:
        url = queue.popleft()
        steps = [(redirects[url], 0)] if url in redirects else [(target, 1) for target in edges.get(url, [])]
        for target, cost in steps:
            depth = depths[url] + cost
            if target not in depths or depth < depths[target]:
                depths[target] = depth
                (queue.appendleft if cost == 0 else queue.append)(target)
    return depths


def link_scores(records: Sequence[Dict[str, Any]]) -> Dict[str, float]:
    """Relative internal link score from 0 to 100, computed like PageRank on the crawled pages.

    This is a diagnostic for comparing pages within one crawl. It is not a Google metric.
    """
    edges = internal_edges(records, follow_only=True)
    nodes = list(edges)
    if not nodes:
        return {}
    known = set(nodes)
    graph = {source: [target for target in targets if target in known] for source, targets in edges.items()}
    score = {node: 1.0 / len(nodes) for node in nodes}
    for _ in range(ITERATIONS):
        dangling = sum(score[node] for node in nodes if not graph[node])
        updated = {node: (1 - DAMPING + DAMPING * dangling) / len(nodes) for node in nodes}
        for source, targets in graph.items():
            if targets:
                share = DAMPING * score[source] / len(targets)
                for target in targets:
                    updated[target] += share
        score = updated
    top = max(score.values())
    return {node: round(100 * value / top, 2) for node, value in score.items()}


def link_rows(records: Sequence[Dict[str, Any]], internal: Optional[bool] = True) -> List[Dict[str, Any]]:
    """One row per link. ``internal`` True or False filters; None returns both."""
    rows = []
    for record in records:
        for link in record.get("links") or []:
            if internal is not None and link["url"] and bool(link.get("internal")) != internal:
                continue
            if internal is not None and not link["url"]:
                continue
            rows.append({"source": record["url"], "target": link["url"], "anchor": link["text"],
                         "region": link["region"], "nofollow": link["nofollow"], "noscript": link["noscript"]})
    return rows


def uncrawlable_links(records: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Links that look like navigation to a user but give a crawler no URL to follow."""
    problems = {"scripted-only": "no href, only a script handler", "javascript": "href is javascript:",
                "hash-route": "href is a #/ route", "empty-href": "href is empty", "invalid": "href is malformed"}
    rows = []
    for record in records:
        for link in record.get("links") or []:
            if link["problem"] in problems:
                rows.append({"source": record["url"], "href": link["raw"], "anchor": link["text"],
                             "problem": problems[link["problem"]]})
        for element in record.get("scripted_links") or []:
            rows.append({"source": record["url"], "href": None, "anchor": element,
                         "problem": "script navigation on a non-link element"})
    return rows


def broken_links(records: Sequence[Dict[str, Any]], statuses: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    """Links whose target failed. ``statuses`` adds results for URLs outside the crawl."""
    known: Dict[str, Any] = {}
    for record in records:
        if record.get("status") is not None:
            known[record["url"]] = record["status"]
        elif record.get("error"):
            known[record["url"]] = record["error"]["type"]
    known.update(statuses or {})
    rows = []
    for record in records:
        seen: Set[Tuple[str, str]] = set()
        for link in record.get("links") or []:
            status = known.get(link["url"]) if link["url"] else None
            failed = isinstance(status, str) or (isinstance(status, int) and status >= 400)
            if failed and (link["url"], link["text"]) not in seen:
                seen.add((link["url"], link["text"]))
                rows.append({"source": record["url"], "target": link["url"], "status": status,
                             "anchor": link["text"], "region": link["region"], "internal": bool(link.get("internal"))})
    return rows


def orphan_candidates(records: Sequence[Dict[str, Any]], known_urls: Dict[str, Set[str]],
                      home: Optional[str] = None) -> List[Dict[str, Any]]:
    """URLs known from another source that no crawled page links to.

    ``known_urls`` maps a source name, such as "sitemap" or "gsc", to its URLs. The result
    lists candidates only: a crawl that stopped early, or links added by JavaScript, can
    make a well-linked page look like an orphan.
    """
    linked = {target for targets in internal_edges(records).values() for target in targets}
    redirect_targets = {record["redirect_to"] for record in records if record.get("redirect_to")}
    by_url = {record["url"]: record for record in records}
    # A link to a tracking or parameter version still leads to the page its canonical names.
    linked |= {effective_canonical(by_url[url]) for url in linked if url in by_url} - {None}
    sources: Dict[str, List[str]] = defaultdict(list)
    for name, urls in known_urls.items():
        for url in urls:
            sources[url].append(name)
    rows = []
    for url, names in sorted(sources.items()):
        if url in linked or url == home:
            continue
        record = by_url.get(url)
        rows.append({"url": url, "known_from": sorted(names), "crawled": record is not None,
                     "status": record.get("status") if record else None,
                     "indexability": record["indexability"]["state"] if record and record.get("indexability") else "unknown",
                     "reached_only_by_redirect": url in redirect_targets})
    return rows
