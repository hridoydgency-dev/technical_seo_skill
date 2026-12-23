"""Canonical extraction and validation: placement, conflicts, targets, chains and loops."""
from __future__ import annotations

from collections import defaultdict
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple
from urllib.parse import urlsplit

from .issues import make_issue
from .net import REDIRECT_CODES
from .records import effective_canonical, hamming, html_pages, index_by_url
from .urls import bare_host, host_of, variant_key

Rows = List[Dict[str, Any]]

# SimHash distance out of 64. In a test on real pages 99% of unrelated pairs differed in 17 or
# more bits, so a larger distance than this means the texts have little in common.
DIFFERENT_CONTENT_BITS = 16
MANY_TO_ONE_MINIMUM = 5


def canonical_rows(records: Sequence[Dict[str, Any]]) -> Rows:
    """One row per canonical declaration, and one row for pages without any."""
    rows = []
    for record in html_pages(records):
        base = {"url": record["url"], "state": record["indexability"]["state"]}
        declared = record.get("canonicals") or []
        if not declared:
            rows.append({**base, "canonical": None, "source": None, "relation": "missing", "in_head": None, "note": None})
        for item in declared:
            notes = [item["problem"] or ""]
            if item["ignored_attributes"]:
                notes.append("ignored because of attribute " + ", ".join(item["ignored_attributes"]))
            if not item["in_head"]:
                notes.append(f"outside the head (closed early by {record.get('head_closed_by') or 'body content'})")
            if item["fragment"]:
                notes.append("contains a #fragment")
            relation = "invalid" if not item["url"] else (
                "self" if item["url"] == record["url"] else
                "variant" if variant_key(item["url"]) == variant_key(record["url"]) else
                "other page" if bare_host(host_of(item["url"])) == bare_host(host_of(record["url"])) else "other host")
            rows.append({**base, "canonical": item["url"] or item["href"], "source": item["source"], "relation": relation,
                         "in_head": item["in_head"], "note": "; ".join(note for note in notes if note) or None})
    return rows


def follow_canonicals(url: str, by_url: Dict[str, Dict[str, Any]], limit: int = 10) -> Tuple[List[str], str]:
    """Follow declared canonicals. Outcome is "self", "loop" or "unknown" (target not crawled)."""
    path = [url]
    while len(path) <= limit:
        record = by_url.get(path[-1])
        if record is None:
            return path, "unknown"
        target = effective_canonical(record)
        if not target or target == path[-1]:
            return path, "self"
        path.append(target)
        if target in path[:-1]:
            return path, "loop"
    return path, "loop"


def analyze_canonicals(records: Sequence[Dict[str, Any]], targets_only: Sequence[Dict[str, Any]] = ()
                       ) -> Tuple[Rows, List[Dict[str, Any]], List[str]]:
    """Return (rows, issues, canonical targets without a record).

    ``targets_only`` are records of canonical targets fetched afterwards. They are used to
    judge the pages in ``records`` and are not analysed themselves.
    """
    by_url, pages = index_by_url([*targets_only, *records]), html_pages(records)
    urls = [record["url"] for record in pages]
    found: Dict[str, Rows] = defaultdict(list)
    unchecked: Set[str] = set()
    targets: Dict[str, List[Dict[str, Any]]] = defaultdict(list)

    def note(code: str, record: Dict[str, Any], observed: str, expected: str) -> None:
        found[code].append({"url": record["url"], "observed": observed, "expected": expected})

    for record in pages:
        url, declared = record["url"], record.get("canonicals") or []
        if not declared:
            if record["indexability"]["state"] == "indexable" and not record.get("imported"):
                note("canonical_missing", record, "no canonical", f"a self-referencing canonical: {url}")
            continue
        usable = {item["url"] for item in declared if item["url"] and item["in_head"] and not item["ignored_attributes"]}
        if len(usable) > 1:
            note("canonical_multiple", record, " and ".join(sorted(usable)), "exactly one canonical URL")
        for item in declared:
            if item["problem"] or item["fragment"] or item["ignored_attributes"]:
                reason = item["problem"] or ("contains a #fragment" if item["fragment"] else
                                             f"carries the attribute {item['ignored_attributes'][0]}, so Google ignores it")
                note("canonical_invalid", record, f"{item['href'] or '(empty)'}: {reason}", "one absolute URL without a fragment")
            elif not item["in_head"]:
                note("canonical_outside_head", record, f"the head ends early at <{record.get('head_closed_by') or 'body'}>; "
                     f"{item['href']} comes after it", "the canonical inside a valid <head>")
            elif item.get("head_risk"):
                note("canonical_head_risk", record, f"the canonical follows <{item['head_risk']}>",
                     "canonical and hreflang placed before any noscript block")
            elif item["relative"] and item["source"] == "html":
                note("canonical_relative", record, item["href"], item["url"] or "an absolute URL")
        target = effective_canonical(record)
        if not target or target == url:
            continue
        targets[target].append(record)
        if bare_host(host_of(target)) != bare_host(host_of(url)):
            note("canonical_cross_domain", record, target, "a canonical on this site, unless this page is a copy")
        if url.startswith("https://") and target.startswith("http://"):
            note("canonical_to_http", record, target, "the https:// URL")
        _check_target(record, target, by_url, note, unchecked)

    for target, sources in targets.items():
        different = [r for r in sources if variant_key(r["url"]) != variant_key(target)
                     and urlsplit(r["url"]).path != urlsplit(target).path]
        if len(different) >= MANY_TO_ONE_MINIMUM and len(different) >= 0.2 * len(pages):
            for record in different:
                note("canonical_many_to_one", record, f"canonical is {target}, the same on {len(different)} pages",
                     "a self-referencing canonical on every unique page")
    issues = [make_issue(code, [item["url"] for item in items], population=urls, evidence=items) for code, items in found.items()]
    return canonical_rows(records), issues, sorted(unchecked)


def _check_target(record: Dict[str, Any], target: str, by_url: Dict[str, Dict[str, Any]], note: Any, unchecked: Set[str]) -> None:
    """Check that a canonical target can actually be indexed."""
    other: Optional[Dict[str, Any]] = by_url.get(target)
    if other is None:
        unchecked.add(target)
        return
    state, status = other["indexability"]["state"], other.get("status")
    if state in ("client_error", "server_error", "network_error"):
        note("canonical_to_error", record, f"{target} returns {status or 'no response'}", "a canonical that returns 200")
    elif status in REDIRECT_CODES:
        note("canonical_to_redirect", record, f"{target} redirects to {other.get('redirect_to')}", "the final URL")
    elif state == "noindex":
        note("canonical_to_noindex", record, f"{target} is noindex", "an indexable canonical target")
    elif state == "blocked_by_robots":
        note("canonical_to_blocked", record, f"{target} is blocked by robots.txt", "a crawlable canonical target")
    elif state == "canonicalized":
        path, outcome = follow_canonicals(record["url"], by_url)
        if outcome == "loop":
            note("canonical_loop", record, " -> ".join(path), "a canonical that ends at itself")
        else:
            note("canonical_chain", record, " -> ".join(path), f"point straight to {path[-1]}")
    elif record.get("simhash") and other.get("simhash") and hamming(record["simhash"], other["simhash"]) > DIFFERENT_CONTENT_BITS:
        note("canonical_different_content", record, f"content differs clearly from {target}",
             "a canonical only between duplicate or near-duplicate pages")
