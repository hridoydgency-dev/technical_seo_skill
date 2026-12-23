"""Issue records, evidence classes and priority scoring.

Every finding in the toolkit is built with ``make_issue`` from an entry in
data/issue_catalog.json, so titles, recommendations and references stay consistent. The
scoring model is a documented working rule, not a search engine metric. It is explained in
references/evidence-and-prioritization.md and can be changed with --weights.
"""
from __future__ import annotations

import argparse
import json
from collections import Counter
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from .common import PRIORITY_ORDER, InputError, find_column, read_csv_rows, read_text_file, read_url_list
from .urls import try_normalize, top_directory, url_signature

DATA = Path(__file__).resolve().parent / "data"

# Confidence multiplies the score, so a guess can never outrank a verified fault of the same size.
EVIDENCE_CLASSES: Dict[str, Dict[str, Any]] = {
    "verified": {"label": "Verified issue", "confidence": 1.0},
    "strongly_supported": {"label": "Strongly supported diagnosis", "confidence": 0.85},
    "potential": {"label": "Potential issue", "confidence": 0.5},
    "recommendation": {"label": "Recommendation", "confidence": 0.7},
    "unknown": {"label": "Unknown - requires additional data", "confidence": 0.0},
}
PRIORITIES = (*PRIORITY_ORDER, "needs_data")
LEVELS = {"low": 1, "medium": 2, "high": 3}
SEVERITY = {5: "critical", 4: "high", 3: "medium", 2: "low", 1: "low"}

# Fix the listed issues first: they cause part of the later one, or hide whether its fix works.
PREREQUISITES: Dict[str, Tuple[str, ...]] = {
    **{code: ("host_not_consolidated",) for code in ("url_variants", "canonical_to_redirect", "canonical_to_http", "redirect_chain")},
    "canonical_different_content": ("canonical_many_to_one", "canonical_multiple"),
    "link_to_redirect": ("host_not_consolidated", "redirect_loop", "redirect_chain", "redirect_to_error"),
    "broken_internal_link": ("server_error", "client_error"),
    "content_duplicate": ("host_not_consolidated", "url_variants", "url_session_id", "url_parameters_indexable"),
    "content_near_duplicate": ("content_duplicate",),
    "title_duplicate": ("content_duplicate", "url_variants", "url_parameters_indexable"),
    "description_duplicate": ("content_duplicate", "url_variants", "url_parameters_indexable"),
    "sitemap_non_200": ("server_error", "client_error", "host_not_consolidated"),
    "sitemap_not_indexable": ("noindex_present", "canonical_many_to_one", "canonical_multiple"),
    "sitemap_missing_pages": ("url_crawl_trap", "url_parameters_indexable", "url_variants"),
    "hreflang_no_return": ("hreflang_outside_head", "hreflang_invalid_url", "hreflang_bad_target"),
    "hreflang_bad_target": ("hreflang_canonical_conflict",),
    "schema_missing_required": ("schema_invalid_json",),
    "log_crawl_waste": ("url_crawl_trap", "url_session_id", "url_parameters_indexable"),
    "gsc_eligible_not_indexed": ("content_requires_js", "content_duplicate", "soft_404", "orphan_candidate"),
    "gsc_canonical_differs": ("canonical_multiple", "canonical_chain", "content_duplicate"),
}
# While one of these is open, Google cannot see any other change on the site.
SITE_BLOCKERS = ("robots_unreachable", "robots_blocks_site")

DEFAULT_WEIGHTS: Dict[str, float] = {
    # How impact is composed. These three add up to 1.
    "search_impact": 0.50, "crawl_index": 0.25, "severity": 0.25,
    # The larger of reach and business importance counts most: one broken home page matters
    # as much as a fault spread over many minor pages.
    "exposure_main": 0.7, "exposure_other": 0.3,
    # A serious fault on one average page still has a floor of 30% of its impact.
    "exposure_floor": 0.3,
    "critical": 70, "high": 45, "medium": 20,
}
# Business importance on a 1-5 scale when nobody has said which pages matter.
DEFAULT_BUSINESS_IMPORTANCE = 2
MAX_STORED_URLS = 1000


@lru_cache(maxsize=1)
def catalog() -> Dict[str, Dict[str, Any]]:
    """Load the issue catalog."""
    return json.loads((DATA / "issue_catalog.json").read_text(encoding="utf-8"))


# Highest reach given to findings about pages somebody picked by hand. How much of the site
# shares the fault is unknown then, so it may not count as widespread.
SAMPLE_REACH = 3


def reach_level(affected: int, total: Optional[int]) -> int:
    """Convert a share of affected pages (or requests) to 1-5."""
    if not total or affected <= 0:
        return 1
    share = affected / total
    for level, limit in ((5, 0.50), (4, 0.20), (3, 0.05), (2, 0.01)):
        if share >= limit and (affected >= 3 or level <= 3 or total <= 5):
            return level
    return 1


def describe_scope(urls: Sequence[str], population: Optional[Sequence[str]] = None) -> Dict[str, Any]:
    """Say whether affected URLs share a template or directory, which points at where the cause is."""
    unique = list(dict.fromkeys(urls))
    count = len(unique)
    if count < 2:
        return {"kind": "single" if count else "none", "text": ""}
    total = len(set(population)) if population else None
    if total and count >= 5 and count / total >= 0.8:
        return {"kind": "sitewide", "share": round(count / total, 2),
                "text": "Almost every checked URL is affected: look for a sitewide cause (server, CDN, global template)."}
    if count >= 5:
        for kind, key, where in (("template", url_signature, "template or route"), ("directory", top_directory, "section")):
            value, hits = Counter(key(url) for url in unique).most_common(1)[0]
            if hits / count >= 0.8 and value != "/":
                return {"kind": kind, "pattern": value, "share": round(hits / count, 2),
                        "text": f"{hits} of {count} affected URLs match {value}: look for a cause in that {where}."}
    return {"kind": "scattered", "text": "The affected URLs share no pattern: check them individually."}


def make_issue(
    code: str,
    urls: Iterable[str],
    *,
    total: Optional[int] = None,
    population: Optional[Sequence[str]] = None,
    evidence: Optional[Sequence[Dict[str, Any]]] = None,
    evidence_class: Optional[str] = None,
    source: str = "crawl",
    detail: Optional[str] = None,
    root_cause: Optional[str] = None,
    reach_basis: Optional[Tuple[int, int]] = None,
) -> Dict[str, Any]:
    """Create an issue. ``evidence`` items hold url, observed and expected values.

    ``reach_basis`` replaces the share of affected URLs where another count says more, for
    example (failed requests, all requests) in access logs.

    ``root_cause`` is stored as a hypothesis. Only a person or an agent that has confirmed
    it with a further check should change its status to "confirmed".
    """
    try:
        entry = catalog()[code]
    except KeyError:
        raise ValueError(f"unknown issue code {code!r}; add it to issue_catalog.json") from None
    affected = list(dict.fromkeys(urls))
    kind = evidence_class or entry.get("evidence_class", "verified")
    if kind not in EVIDENCE_CLASSES:
        raise ValueError(f"unknown evidence class {kind!r}")
    if population is not None and total is None:
        total = len(set(population))
    return {
        "code": code,
        "title": entry["title"],
        "category": entry["category"],
        "evidence_class": kind,
        "detail": detail,
        "affected_count": len(affected),
        "affected_total": total,
        "affected_urls": affected[:MAX_STORED_URLS],
        "scope": {"kind": "site", "text": "This concerns the whole site."} if entry.get("site_level") else describe_scope(affected, population),
        "evidence": list(evidence or [])[:MAX_STORED_URLS],
        "source": source,
        "why": entry["why"],
        "root_cause": {"status": "hypothesis", "text": root_cause, "candidates": entry.get("causes", [])},
        "recommendation": entry["fix"],
        "validation": entry["validate"],
        "effort": entry["effort"],
        "risk": entry["risk"],
        "reference": entry["reference"],
        "playbook": entry.get("playbook"),
        "factors": {"search_impact": entry["impact"][0], "crawl_index": entry["impact"][1], "severity": entry["impact"][2]},
        "max_priority": entry.get("max_priority"),
        "reach_basis": list(reach_basis) if reach_basis else None,
        "status": "open",
    }


def issue_rows(issues: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """One row per affected URL and issue, for complete CSV output."""
    return [{"url": item["url"], "issue": issue["title"], "observed": item.get("observed"), "expected": item.get("expected")}
            for issue in issues for item in issue["evidence"]]


# --------------------------------------------------------------------------- scoring

def load_weights(path: Optional[str]) -> Dict[str, float]:
    """Return the default weights, updated from a JSON file when given."""
    weights = dict(DEFAULT_WEIGHTS)
    if not path:
        return weights
    try:
        custom = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise InputError(f"cannot read weights from {path}: {exc}") from exc
    if not isinstance(custom, dict):
        raise InputError(f"{path} must contain a JSON object")
    unknown = sorted(set(custom) - set(weights))
    if unknown:
        raise InputError(f"unknown weight(s): {', '.join(unknown)}. Known: {', '.join(weights)}")
    for name, value in custom.items():
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
            raise InputError(f"weight {name} must be a number of at least 0")
    weights.update(custom)
    return weights


def business_importance(issue: Dict[str, Any], importance: Optional[Dict[str, int]]) -> Tuple[int, bool]:
    """Return (highest importance among affected URLs, whether it is known).

    A fault of the whole site always includes its most important pages.
    """
    if (issue.get("scope") or {}).get("kind") == "site":
        return 5, True
    levels = [importance[url] for url in issue.get("affected_urls", []) if importance and url in importance]
    if levels:
        return max(levels), True
    if issue.get("business_importance") and issue.get("importance_known", True):
        return int(issue["business_importance"]), True
    return DEFAULT_BUSINESS_IMPORTANCE, False


def score_issue(issue: Dict[str, Any], weights: Optional[Dict[str, float]] = None,
                importance: Optional[Dict[str, int]] = None) -> Dict[str, Any]:
    """Return a copy of the issue with score, priority and the reasoning behind them."""
    weights = weights or DEFAULT_WEIGHTS
    kind = issue.get("evidence_class")
    if kind not in EVIDENCE_CLASSES:
        raise InputError(f"issue {issue.get('code') or issue.get('title')!r} has evidence class {kind!r}. "
                         f"Use one of: {', '.join(EVIDENCE_CLASSES)}")
    scored = dict(issue)
    if kind == "unknown":
        scored.update(score=None, priority="needs_data", severity=None, priority_reason="Not ranked: the evidence needed to judge it is missing.")
        return scored
    factors = issue.get("factors") or {}

    def unit(value: Any) -> float:
        try:
            return (min(5.0, max(1.0, float(value))) - 1) / 4
        except (TypeError, ValueError):
            raise InputError(f"issue {issue.get('code')!r} has a factor that is not a number from 1 to 5: {value!r}") from None

    impact = sum(weights[name] * unit(factors.get(name, 3)) for name in ("search_impact", "crawl_index", "severity"))
    whole_site = (issue.get("scope") or {}).get("kind") == "site"
    affected, total = issue.get("reach_basis") or (issue.get("affected_count") or 0, issue.get("affected_total"))
    reach = 5 if whole_site else reach_level(int(affected), total)
    assumed = bool(issue.get("sample")) and not whole_site
    if assumed:
        reach = min(reach, SAMPLE_REACH)
    business, known = business_importance(issue, importance)
    first, second = sorted((unit(reach), unit(business)), reverse=True)
    exposure = weights["exposure_main"] * first + weights["exposure_other"] * second
    confidence = EVIDENCE_CLASSES[kind]["confidence"]
    floor = weights["exposure_floor"]
    score = round(100 * impact * (floor + (1 - floor) * exposure) * confidence, 1)
    priority = next((name for name in ("critical", "high", "medium") if score >= weights[name]), "low")
    reason = (f"impact {impact:.2f}, reach {reach}/5{' (unknown, only selected pages were checked)' if assumed else ''}, "
              f"business importance {business}/5, confidence {confidence:.2f}")
    caps = [cap for cap in (issue.get("max_priority"), {"potential": "high", "recommendation": "medium"}.get(kind)) if cap]
    for cap in caps:
        if PRIORITIES.index(priority) < PRIORITIES.index(cap):
            priority = cap
            reason += f"; capped at {cap}"
    scored.update(score=score, priority=priority, severity=SEVERITY[round(1 + 4 * unit(factors.get("severity", 3)))], priority_reason=reason, reach=reach,
                  business_importance=business, importance_known=known, confidence=confidence)
    return scored


def rank(issues: Iterable[Dict[str, Any]], weights: Optional[Dict[str, float]] = None,
         importance: Optional[Dict[str, int]] = None) -> List[Dict[str, Any]]:
    """Score issues and order them by priority, score, then cheaper and safer fixes first."""
    scored = [score_issue(issue, weights, importance) for issue in issues]
    present = {issue.get("code") for issue in scored}
    for issue in scored:
        needed = SITE_BLOCKERS + PREREQUISITES.get(issue.get("code") or "", ())
        found = [code for code in needed if code in present and code != issue.get("code")]
        issue["dependencies"] = list(dict.fromkeys([*(issue.get("dependencies") or []), *found]))
    return sorted(scored, key=lambda issue: (
        PRIORITIES.index(issue["priority"]), -(issue["score"] or 0), LEVELS.get(issue.get("effort"), 2),
        LEVELS.get(issue.get("risk"), 2), issue.get("code") or issue.get("title") or ""))


def load_importance(path: Optional[str]) -> Dict[str, int]:
    """Read page importance from a CSV with url and importance (1-5), or a plain URL list (all 5)."""
    if not path:
        return {}
    importance: Dict[str, int] = {}
    first = next((line for line in read_text_file(path).splitlines() if line.strip()), "")
    if first.lower().startswith("http"):
        pairs = [(url, "5") for url in read_url_list(path)]
    else:
        rows = read_csv_rows(path)
        url_column = find_column(rows[0].keys(), ("url", "address", "page")) if rows else None
        level_column = find_column(rows[0].keys(), ("importance", "business_importance", "priority")) if rows else None
        if not url_column or not level_column:
            raise InputError(f"{path} needs the columns url and importance (1-5)")
        pairs = [(row[url_column], row[level_column]) for row in rows]
    for raw, level in pairs:
        url = try_normalize(raw)
        if url is None or level not in ("1", "2", "3", "4", "5"):
            raise InputError(f"{path}: expected a full URL and an importance from 1 to 5, found {raw!r}, {level!r}")
        importance[url] = int(level)
    return importance


# --------------------------------------------------------------------------- CLI options

def add_priority_args(parser: argparse.ArgumentParser) -> None:
    """Add the options that steer ranking and the exit code."""
    group = parser.add_argument_group("priorities")
    group.add_argument("--important", metavar="FILE",
                       help="pages that matter most: a URL list, or a CSV with the columns url and importance (1-5)")
    group.add_argument("--weights", metavar="FILE", help="JSON file with changed scoring weights")
    group.add_argument("--fail-on", choices=PRIORITY_ORDER,
                       help="exit with code 1 when an issue of this priority or higher is found (monitoring, CI)")


# Options with which a user picks single pages instead of a crawl or a complete list.
PAGE_OPTIONS = ("url", "url_file", "html", "raw_file", "rendered_file", "input")


def rank_for(args: argparse.Namespace, issues: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Rank issues with the options from add_priority_args."""
    if any(getattr(args, name, None) for name in PAGE_OPTIONS):
        issues = [{**issue, "sample": True} for issue in issues]
    return rank(issues, load_weights(args.weights), load_importance(args.important))
