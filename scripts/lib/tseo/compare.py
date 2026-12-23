"""Compare two crawls or two finding files: regressions, fixes and neutral changes."""
from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple
from urllib.parse import urlsplit

from .issues import make_issue
from .records import effective_canonical, index_by_url, robots_directives
from .structured_data import is_top_level, parse_page

Rows = List[Dict[str, Any]]

# Losing half the words or half the internal links is far outside normal editing.
LARGE_DROP = 0.5
MINIMUM_WORDS = 100
MINIMUM_INLINKS = 5
CODES = {"state": "regression_indexability", "canonical": "regression_canonical", "title": "regression_metadata", "h1": "regression_metadata",
         "description": "regression_metadata", "hreflang": "regression_hreflang", "structured_data": "regression_schema",
         "words": "regression_content", "inlinks": "regression_links", "missing": "regression_missing"}


def snapshot(record: Dict[str, Any]) -> Dict[str, Any]:
    """Reduce a record to the fields that matter for a comparison."""
    kinds = sorted({name for item in parse_page(record)["items"] if is_top_level(item["path"]) for name in item["types"]}) if record.get("jsonld") else []
    return {"status": record.get("status"), "state": record["indexability"]["state"], "redirect_to": record.get("redirect_to"),
            "canonical": effective_canonical(record), "title": record.get("title"), "description": record.get("description"),
            "h1": (record.get("h1") or [None])[0], "robots": sorted(robots_directives(record)["directives"]),
            "hreflang": len(record.get("hreflang") or []), "structured_data": kinds, "words": record.get("main_word_count"), "inlinks": record.get("inlinks")}


def main_origin(records: Sequence[Dict[str, Any]], meta: Dict[str, Any]) -> Optional[str]:
    """Protocol and host a crawl belongs to: the final home URL, or the most frequent origin in the records."""
    urls = [meta["home_url"]] if meta.get("home_url") else [record["url"] for record in records]
    origins = Counter("{0.scheme}://{0.netloc}".format(urlsplit(url)).lower() for url in urls)
    return origins.most_common(1)[0][0] if origins else None


def compare_crawls(before: Sequence[Dict[str, Any]], after: Sequence[Dict[str, Any]], *, mapping: Optional[Dict[str, str]] = None,
                   after_complete: bool = True, origins: Tuple[Optional[str], Optional[str]] = (None, None)) -> Tuple[Rows, List[Dict[str, Any]], Dict[str, Any]]:
    """Compare page records. ``mapping`` pairs old URLs with new ones after a migration.

    ``origins`` holds protocol and host of both crawls. Where they differ, as for live and
    staging, URLs that the mapping does not name are paired by path.

    Returns (rows, issues, summary). Each row is one changed field on one URL.
    """
    old, new, mapping = index_by_url(before), index_by_url(after), mapping or {}
    first, second = origins

    def partner(url: Optional[str]) -> Optional[str]:
        """Return the address that a URL of the first crawl should have in the second."""
        if url and url not in mapping and first and second and url.startswith(first + "/"):
            return second + url[len(first):]
        return mapping.get(url or "", url)

    rows: Rows = []
    regressions: Dict[str, Rows] = defaultdict(list)
    counts: Counter = Counter()
    pairs = 0

    def change(url: str, field: str, was: Any, now: Any, kind: str) -> None:
        rows.append({"url": url, "field": field, "before": was, "after": now, "change": kind})
        counts[kind] += 1
        if kind == "regression":
            regressions[CODES[field]].append({"url": url, "observed": f"{field}: {_show(now)}", "expected": f"{_show(was)} (previous crawl)"})

    for url, record in old.items():
        target = partner(url)
        current = new.get(target)
        was = snapshot(record)
        if current is None:
            # Only a complete crawl can show that a page is gone, rather than not reached.
            if was["state"] == "indexable":
                change(url, "missing", "found and indexable", "not found", "regression" if after_complete else "not reached")
            continue
        now = snapshot(current)
        pairs += 1
        if target != url:
            was.update(canonical=partner(was["canonical"]), redirect_to=partner(was["redirect_to"]))
        if was["status"] != now["status"]:
            change(target, "status", was["status"], now["status"], "changed")
        if was["state"] != now["state"]:
            kind = "regression" if was["state"] == "indexable" else ("improvement" if now["state"] == "indexable" else "changed")
            change(target, "state", was["state"], now["state"], kind)
        if was["redirect_to"] != now["redirect_to"]:
            change(target, "redirect_to", was["redirect_to"], now["redirect_to"], "changed")
        if now["status"] != 200 or was["status"] != 200:
            continue
        if was["canonical"] != now["canonical"]:
            lost_self = was["canonical"] in (None, url, target) and now["canonical"] not in (None, target)
            # Without a mapping, a canonical on the first origin is a staging copy that names the live address.
            names_live = not mapping and partner(now["canonical"]) == target
            change(target, "canonical", was["canonical"], now["canonical"], "improvement" if now["canonical"] == target else "changed" if names_live else
                   "regression" if lost_self or not now["canonical"] else "changed")
        for field in ("title", "description", "h1"):
            if was[field] != now[field]:
                change(target, field, was[field], now[field], "regression" if was[field] and not now[field] else
                       "improvement" if now[field] and not was[field] else "changed")
        if was["robots"] != now["robots"]:
            change(target, "robots", was["robots"], now["robots"], "changed")
        if now["hreflang"] < was["hreflang"]:
            change(target, "hreflang", was["hreflang"], now["hreflang"], "regression")
        lost = sorted(set(was["structured_data"]) - set(now["structured_data"]))
        if lost:
            change(target, "structured_data", was["structured_data"], now["structured_data"], "regression")
        elif was["structured_data"] != now["structured_data"]:
            change(target, "structured_data", was["structured_data"], now["structured_data"], "changed")
        for field, minimum in (("words", MINIMUM_WORDS), ("inlinks", MINIMUM_INLINKS)):
            if (was[field] or 0) >= minimum and now[field] is not None and now[field] < was[field] * (1 - LARGE_DROP) and \
                    (field != "inlinks" or after_complete):
                change(target, field, was[field], now[field], "regression")
    mapped = {partner(url) for url in old}
    added = [url for url in new if url not in mapped]
    for url in added:
        rows.append({"url": url, "field": "new", "before": None, "after": new[url]["indexability"]["state"], "change": "added"})
    population = list(dict.fromkeys([*mapped, *new]))
    issues = [make_issue(code, [item["url"] for item in items], population=list(old) if code == CODES["missing"] else population, evidence=items, source="crawl comparison")
              for code, items in regressions.items()]
    order = {"regression": 0, "not reached": 1, "changed": 2, "improvement": 3, "added": 4}
    rows.sort(key=lambda row: (order[row["change"]], row["field"], row["url"]))
    summary = {"urls_before": len(old), "urls_after": len(new), "pairs_compared": pairs, "new_urls": len(added), "regressions": counts["regression"],
               "improvements": counts["improvement"], "other_changes": counts["changed"], "not_reached": counts["not reached"]}
    return rows, issues, summary


def _show(value: Any) -> str:
    if value is None or value == []:
        return "none"
    return ", ".join(map(str, value)) if isinstance(value, list) else str(value)[:120]


def compare_findings(before: Sequence[Dict[str, Any]], after: Sequence[Dict[str, Any]], key: Callable[[str], str] = str) -> Rows:
    """Pair issues by code: new, resolved, moved, grown, reduced or unchanged.

    An issue has moved when every URL that showed it is fixed, while other URLs show it now.
    ``key`` turns a URL into what both files have in common, for example its path after a move.
    """
    old = {issue["code"]: issue for issue in before if issue.get("status") != "resolved"}
    new = {issue["code"]: issue for issue in after if issue.get("status") != "resolved"}
    rows = []
    for code in dict.fromkeys([*old, *new]):
        was, now = old.get(code), new.get(code)
        first = (was or now)["affected_count"] if was else 0
        second = now["affected_count"] if now else 0
        known, current = ({key(url) for url in (issue or {}).get("affected_urls") or []} for issue in (was, now))
        # Long lists are cut off, and then a missing URL proves nothing.
        complete = len(known) >= first and len(current) >= second
        change = "new" if not was else "resolved" if not now else "moved" if complete and known.isdisjoint(current) else \
            "grown" if second > first else "reduced" if second < first else "unchanged"
        rows.append({"code": code, "title": (now or was)["title"], "change": change, "before": first, "after": second,
                     "newly_affected": len(current - known) if complete else None, "priority": (now or was).get("priority")})
    order = ("new", "moved", "grown", "unchanged", "reduced", "resolved")
    return sorted(rows, key=lambda row: (order.index(row["change"]), row["code"]))
