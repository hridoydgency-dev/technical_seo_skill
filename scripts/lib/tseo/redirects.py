"""Live redirect checks: chains and loops, host variants, error handling and migration maps."""
from __future__ import annotations

import concurrent.futures
import secrets
from collections import Counter
from typing import Any, Dict, List, Optional, Sequence, Tuple
from urllib.parse import urlsplit

from .common import InputError, find_column, read_csv_rows
from .issues import make_issue
from .net import FetchResult, HttpClient
from .records import NEAR_DUPLICATE_BITS, build_record, classify, effective_canonical, hamming, soft_404_signals
from .statuses import is_downgrade
from .urls import UrlError, bare_host, host_of, normalize_url

Rows = List[Dict[str, Any]]

PERMANENT = {301, 308}
OLD_COLUMNS = ("old url", "old_url", "source", "source url", "source_url", "from", "redirect from", "old")
NEW_COLUMNS = ("new url", "new_url", "target", "target url", "target_url", "to", "redirect to", "destination", "new")


def trace_row(result: FetchResult) -> Dict[str, Any]:
    """Summarise one followed request."""
    codes = [str(hop.status or "-") for hop in result.hops]
    kinds = {hop.status for hop in result.hops if hop.next_url}
    if result.error_type:
        verdict = {"redirect_loop": "loop", "too_many_redirects": "too many redirects", "bad_redirect": "broken redirect"}.get(result.error_type, "request failed")
    elif not result.redirect_count:
        verdict = "no redirect" if (result.status or 0) < 400 else "error, no redirect"
    elif (result.status or 0) >= 400:
        verdict = "ends in an error"
    elif result.redirect_count > 1:
        verdict = "chain"
    else:
        verdict = "single redirect" if kinds <= PERMANENT else "single temporary redirect"
    return {"url": result.requested_url, "verdict": verdict, "hops": result.redirect_count, "statuses": " > ".join(codes), "final_url": result.url,
            "final_status": result.status, "path": [hop.url for hop in result.hops], "elapsed_ms": sum(hop.elapsed_ms for hop in result.hops), "error": result.error}


def trace_many(client: HttpClient, urls: Sequence[str], concurrency: int = 4, max_hops: int = 10) -> List[FetchResult]:
    """Follow every URL. Order is preserved."""
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, concurrency)) as pool:
        return list(pool.map(lambda url: client.fetch_follow(url, max_hops=max_hops), urls))


def trace_issues(results: Sequence[FetchResult]) -> List[Dict[str, Any]]:
    """Build issues from followed requests."""
    rows = [trace_row(result) for result in results]
    urls = [row["url"] for row in rows]
    groups: Dict[str, Rows] = {}
    for row, result in zip(rows, results):
        path = " -> ".join(row["path"])
        code, expected = None, "one permanent redirect to a page that returns 200"
        if row["verdict"] in ("loop", "too many redirects"):
            code = "redirect_loop"
        elif row["verdict"] == "broken redirect":
            code = "redirect_bad_location"
        elif row["verdict"] == "ends in an error":
            code = "redirect_to_error"
        elif row["verdict"] == "chain":
            code = "redirect_chain"
        elif row["verdict"] == "single temporary redirect":
            code, expected = "redirect_temporary", "301 or 308 if the move is permanent"
        elif row["verdict"] == "request failed":
            code, expected = "network_error", "an HTTP response"
        elif row["verdict"] == "error, no redirect":
            code, expected = ("server_error" if (result.status or 0) >= 500 else "client_error"), "HTTP 200, or a redirect if the page moved"
        if code:
            groups.setdefault(code, []).append({"url": row["url"], "observed": f"{row['statuses']}: {row['error'] or path}", "expected": expected})
        if any(hop.next_url and is_downgrade(hop.url, hop.next_url) for hop in result.hops):
            groups.setdefault("redirect_https_to_http", []).append({"url": row["url"], "observed": path, "expected": "https on every hop"})
    doubtful = all(result.error_type == "tls_unverified" for row, result in zip(rows, results) if row["verdict"] == "request failed")
    return [make_issue(code, [item["url"] for item in items], population=urls, evidence=items, source="live requests",
                       evidence_class="potential" if code == "network_error" and doubtful else None) for code, items in groups.items()]


# --------------------------------------------------------------------------- host variants and error handling

def check_variants(client: HttpClient, site_url: str, sample_path: Optional[str] = None) -> Tuple[Rows, List[Dict[str, Any]], Optional[str]]:
    """Check that one address wins and that missing pages return an error.

    Tests http/https with and without www, a trailing slash and an upper-case variant of a
    sample page, and a URL that cannot exist. Returns (rows, issues, hash of the page served
    for the missing URL when it answers 200).
    """
    home = client.fetch_follow(site_url)
    if home.status is None:
        raise InputError(f"cannot reach {site_url}: {home.error}")
    final = home.url
    parts = urlsplit(final)
    host, bare = host_of(final), bare_host(host_of(final))
    rows: Rows = []
    # A variant host only makes sense for a plain domain, not for shop.example.com, an IP address or a port.
    hosts = [bare, "www." + bare] if bare.count(".") == 1 or host.startswith("www.") else [host]
    for scheme in ("https", "http"):
        for name in hosts:
            start = f"{scheme}://{name}/"
            result = client.fetch_follow(start)
            row = trace_row(result)
            # No answer at all is harmless. A certificate that does not cover the host shows visitors a warning.
            silent = result.status is None and result.error_type != "certificate"
            rows.append({"check": "host variant", **row, "ok": result.url == final and result.status == 200 or silent, "note":
                         "canonical address" if start == final else "does not answer" if silent else "certificate error" if result.status is None else None})
    path = sample_path or "/"
    if path != "/":
        slash = path.rstrip("/") if path.endswith("/") else path + "/"
        sample = client.fetch_follow(f"{parts.scheme}://{host}{path}")
        for label, variant in (("trailing slash", slash), ("letter case", path.upper())):
            result = client.fetch_follow(f"{parts.scheme}://{host}{variant}")
            same = result.status == 200 and result.url != sample.url
            record = build_record(result) if same else None
            safe = not same or effective_canonical(record or {}) == sample.url
            rows.append({"check": label, **trace_row(result), "ok": safe, "note": "answers 200 at a second address" if not safe else
                         ("second address, canonical points to the first" if same else None)})
    probe = f"{parts.scheme}://{host}/tseo-check-{secrets.token_hex(6)}"
    missing = client.fetch_follow(probe)
    handled = missing.status in (404, 410)
    template_hash = None
    signals: List[str] = []
    if missing.status == 200:
        record = build_record(missing)
        record["indexability"] = classify(record)
        template_hash, signals = record.get("simhash"), soft_404_signals(record)
        front = build_record(home).get("simhash")
        if template_hash and front and hamming(template_hash, front) <= NEAR_DUPLICATE_BITS:
            # The home page stands in for missing pages. Its hash must not brand the real home page as an error page.
            template_hash, signals = None, ["it shows the home page"]
    rows.append({"check": "missing page", **trace_row(missing), "ok": handled,
                 "note": None if handled else "a URL that cannot exist should return 404 or 410" + (f" ({signals[0]})" if signals else "")})

    issues = []
    loose = [row for row in rows if row["check"] == "host variant" and not row["ok"]]
    if loose:
        issues.append(make_issue("host_not_consolidated", [row["url"] for row in loose], total=len(hosts) * 2, source="live requests", evidence=[
            {"url": row["url"], "observed": row["error"] or f"{row['statuses']} at {row['final_url']}", "expected": f"a permanent redirect to {final}"} for row in loose]))
    double = [row for row in rows if row["check"] in ("trailing slash", "letter case") and not row["ok"]]
    if double:
        issues.append(make_issue("url_variants", [row["url"] for row in double], source="live requests", evidence=[
            {"url": row["url"], "observed": row["note"], "expected": "a redirect or canonical to the preferred address"} for row in double]))
    if not handled:
        issues.append(make_issue("missing_page_not_404", [probe], source="live requests", evidence=[
            {"url": probe, "observed": f"HTTP {missing.status or 'no response'}" + (f" at {missing.url}" if missing.redirect_count else ""), "expected": "HTTP 404 or 410"}]))
    return rows, issues, template_hash


# --------------------------------------------------------------------------- migration maps

def read_redirect_map(path: str) -> List[Dict[str, Any]]:
    """Read old and new URLs from a CSV. Unusable rows are returned with an error, not dropped."""
    rows = read_csv_rows(path)
    old_column = find_column(rows[0].keys(), OLD_COLUMNS) if rows else None
    new_column = find_column(rows[0].keys(), NEW_COLUMNS) if rows else None
    if not old_column or not new_column:
        raise InputError(f"{path} needs an old_url and a new_url column (found: {', '.join(rows[0]) if rows else 'no rows'})")
    entries = []
    for number, row in enumerate(rows, start=2):
        entry: Dict[str, Any] = {"line": number, "old": row[old_column], "new": row[new_column], "error": None}
        try:
            entry["old"] = normalize_url(row[old_column])
            # An empty target is a decision too: the page is meant to be gone.
            entry["new"] = normalize_url(row[new_column]) if row[new_column] else None
        except UrlError as exc:
            entry["error"] = str(exc)
        entries.append(entry)
    return entries


def map_problems(entries: Sequence[Dict[str, Any]]) -> Dict[int, List[str]]:
    """Check a map without network access: duplicates, chains, self-redirects and home page dumping."""
    problems: Dict[int, List[str]] = {entry["line"]: [entry["error"]] if entry["error"] else [] for entry in entries}
    usable = [entry for entry in entries if not entry["error"]]
    count = Counter(entry["old"] for entry in usable)
    targets: Dict[str, Optional[str]] = {entry["old"]: entry["new"] for entry in usable}
    for entry in usable:
        notes = problems[entry["line"]]
        if count[entry["old"]] > 1:
            notes.append("old URL appears more than once")
        if entry["new"] is None:
            continue
        if entry["new"] == entry["old"]:
            notes.append("redirects to itself")
        elif entry["new"] in targets and targets[entry["new"]] != entry["new"]:
            end, seen = entry["new"], {entry["old"]}
            while end in targets and targets[end] and end not in seen:
                seen.add(end)
                end = str(targets[end])
            notes.append("forms a loop inside the map" if end in seen else f"chains inside the map; point it to {end}")
        if urlsplit(entry["new"]).path == "/" and urlsplit(entry["old"]).path not in ("/", ""):
            notes.append("inner page mapped to a home page; Google may treat that as a soft 404")
    return problems


def check_map(client: HttpClient, entries: Sequence[Dict[str, Any]], concurrency: int = 4) -> Tuple[Rows, List[Dict[str, Any]]]:
    """Request every old URL and compare the outcome with the map."""
    problems = map_problems(entries)
    usable = [entry for entry in entries if not entry["error"]]
    results = dict(zip((entry["line"] for entry in usable), trace_many(client, [entry["old"] for entry in usable], concurrency)))
    rows: Rows = []
    failed: Rows = []
    for entry in entries:
        result = results.get(entry["line"])
        notes = list(problems[entry["line"]])
        verdict = "invalid row"
        if result is not None:
            trace = trace_row(result)
            if entry["new"] is None:
                verdict = "ok" if result.status in (404, 410) and not result.redirect_count else "should return 404 or 410"
            elif trace["verdict"] == "no redirect":
                verdict = "not redirected"
            elif result.error_type:
                verdict = trace["verdict"]
            elif result.url != entry["new"]:
                verdict = "wrong target"
            elif result.status != 200:
                verdict = "target does not return 200"
            elif trace["hops"] > 1:
                verdict = "chain"
            elif result.hops[0].status not in PERMANENT:
                verdict = "temporary redirect"
            else:
                record = build_record(result)
                canonical = effective_canonical(record)
                state = classify(record)
                verdict = "ok"
                if not state["indexable"]:
                    verdict = f"target is not indexable ({state['state'].replace('_', ' ')})"
                elif canonical and canonical != entry["new"]:
                    verdict = "target canonical points elsewhere"
        rows.append({"line": entry["line"], "old_url": entry["old"], "new_url": entry["new"], "result": verdict, "hops": result.redirect_count if result else None,
                     "statuses": trace_row(result)["statuses"] if result else None, "final_url": result.url if result else None, "notes": notes})
        if verdict != "ok" or notes:
            failed.append({"url": entry["old"] or f"line {entry['line']}", "observed": "; ".join(filter(None, [verdict if verdict != "ok" else "", *notes]))
                           + (f" (ends at {result.url})" if result and verdict == "wrong target" else ""), "expected": f"one permanent redirect to {entry['new']}" if entry["new"] else "404 or 410"})
    issues = [make_issue("redirect_map_failure", [item["url"] for item in failed], total=len(entries), evidence=failed, source="redirect map check")] if failed else []
    return rows, issues
