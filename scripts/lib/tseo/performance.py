"""PageSpeed Insights and Chrome UX Report: requests, parsing and Core Web Vitals assessment.

Field data (real Chrome users, 28 days) and lab data (one simulated load) answer different
questions, so they are never mixed: only field data decides whether Core Web Vitals pass.
"""
from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from typing import Any, Dict, Iterator, List, Optional, Sequence, Tuple
from urllib.parse import urlencode

from .common import InputError, ToolError
from .gsc import ApiError, api_message, post_json
from .issues import make_issue

Rows = List[Dict[str, Any]]

PSI_ENDPOINT = "https://www.googleapis.com/pagespeedonline/v5/runPagespeed"
CRUX_ENDPOINT = "https://chromeuxreport.googleapis.com/v1/records:queryRecord"
CRUX_HISTORY_ENDPOINT = "https://chromeuxreport.googleapis.com/v1/records:queryHistoryRecord"

# label: (PSI key, CrUX key, good up to, poor above, unit). Thresholds: web.dev/articles/vitals and the PSI documentation.
FIELD_METRICS: Dict[str, Tuple[str, str, float, float, str]] = {
    "LCP": ("LARGEST_CONTENTFUL_PAINT_MS", "largest_contentful_paint", 2500, 4000, "ms"),
    "INP": ("INTERACTION_TO_NEXT_PAINT", "interaction_to_next_paint", 200, 500, "ms"),
    "CLS": ("CUMULATIVE_LAYOUT_SHIFT_SCORE", "cumulative_layout_shift", 0.1, 0.25, ""),
    "FCP": ("FIRST_CONTENTFUL_PAINT_MS", "first_contentful_paint", 1800, 3000, "ms"),
    "TTFB": ("EXPERIMENTAL_TIME_TO_FIRST_BYTE", "experimental_time_to_first_byte", 800, 1800, "ms"),
}
CORE = ("LCP", "INP", "CLS")
# label: (Lighthouse audit, mobile limits, desktop limits)
LAB_METRICS: Dict[str, Tuple[str, Tuple[float, float], Tuple[float, float]]] = {
    "LCP": ("largest-contentful-paint", (2500, 4000), (1200, 2400)),
    "TBT": ("total-blocking-time", (200, 600), (150, 350)),
    "CLS": ("cumulative-layout-shift", (0.1, 0.25), (0.1, 0.25)),
    "FCP": ("first-contentful-paint", (1800, 3000), (900, 1600)),
    "Speed Index": ("speed-index", (3400, 5800), (1300, 2300)),
}


def rate(value: Optional[float], good: float, poor: float) -> Optional[str]:
    """Rate a value as good, needs improvement or poor."""
    if value is None:
        return None
    return "good" if value <= good else "needs improvement" if value <= poor else "poor"


def assess(metrics: Dict[str, Optional[str]]) -> str:
    """Apply the documented rule: all three good at p75; INP may be missing, LCP and CLS may not."""
    if not metrics.get("LCP") or not metrics.get("CLS"):
        return "cannot be assessed"
    return "passed" if all(metrics.get(name) in ("good", None if name == "INP" else "good") for name in CORE) else "failed"


# --------------------------------------------------------------------------- parsing

def parse_field(experience: Optional[Dict[str, Any]], scope: str) -> Optional[Dict[str, Any]]:
    """Read loadingExperience or originLoadingExperience."""
    data = (experience or {}).get("metrics") or {}
    if not data:
        return None
    values = {}
    for label, (key, _, good, poor, unit) in FIELD_METRICS.items():
        raw = (data.get(key) or {}).get("percentile")
        if raw is None:
            continue
        # The API reports CLS as an integer: 5 means 0.05.
        value = raw / 100 if label == "CLS" else float(raw)
        values[label] = {"p75": value, "unit": unit, "rating": rate(value, good, poor)}
    if (experience or {}).get("origin_fallback"):
        scope = "origin"
    return {"scope": scope, "metrics": values, "assessment": assess({name: item["rating"] for name, item in values.items()})}


def _walk(value: Any) -> Iterator[Dict[str, Any]]:
    if isinstance(value, dict):
        yield value
        for item in value.values():
            yield from _walk(item)
    elif isinstance(value, list):
        for item in value:
            yield from _walk(item)


def lcp_breakdown(audits: Dict[str, Any]) -> Dict[str, float]:
    """Return LCP subparts in milliseconds. Audit names changed between Lighthouse versions, so search by shape."""
    for name, audit in audits.items():
        if not re.match(r"(lcp-(breakdown|phases)|largest-contentful-paint-element)", name):
            continue
        parts = {}
        for item in _walk(audit.get("details")):
            label = item.get("label") or item.get("phase") or item.get("subpart")
            value = item.get("duration", item.get("timing"))
            if isinstance(label, str) and isinstance(value, (int, float)):
                parts[label] = round(float(value), 1)
        if parts:
            return parts
    return {}


def parse_psi(data: Dict[str, Any], strategy: str = "mobile") -> Dict[str, Any]:
    """Reduce a PSI response to field data, lab data and failing audits."""
    if not isinstance(data, dict) or ("lighthouseResult" not in data and "loadingExperience" not in data):
        raise InputError("this is not a PageSpeed Insights API v5 response")
    lab = data.get("lighthouseResult") or {}
    audits = lab.get("audits") or {}
    error = (lab.get("runtimeError") or {}).get("message")
    form = (lab.get("configSettings") or {}).get("formFactor") or strategy
    metrics = {}
    for label, (audit, mobile, desktop) in LAB_METRICS.items():
        value = (audits.get(audit) or {}).get("numericValue")
        if value is not None:
            limits = desktop if form == "desktop" else mobile
            metrics[label] = {"value": round(value, 3), "rating": rate(value, *limits)}
    findings = []
    for name, audit in audits.items():
        score, savings = audit.get("score"), {key: value for key, value in (audit.get("metricSavings") or {}).items() if value}
        if score is not None and score < 0.9 and (savings or (audit.get("details") or {}).get("type") == "opportunity"):
            findings.append({"audit": name, "title": audit.get("title"), "value": audit.get("displayValue"), "savings": savings})
    # Largest estimated effect on LCP, blocking time and layout shift first.
    findings.sort(key=lambda item: -(item["savings"].get("LCP", 0) + item["savings"].get("TBT", item["savings"].get("INP", 0)) + 1000 * item["savings"].get("CLS", 0)))
    score = ((lab.get("categories") or {}).get("performance") or {}).get("score")
    return {
        "url": lab.get("requestedUrl") or data.get("id"), "final_url": lab.get("finalDisplayedUrl") or lab.get("finalUrl"), "strategy": form,
        "field": parse_field(data.get("loadingExperience"), "url"), "origin_field": parse_field(data.get("originLoadingExperience"), "origin"),
        "lab_score": round(score * 100) if score is not None else None, "lab": metrics, "lcp_breakdown": lcp_breakdown(audits), "findings": findings,
        "lighthouse_version": lab.get("lighthouseVersion"), "error": error, "warnings": lab.get("runWarnings") or [],
    }


def parse_crux(data: Dict[str, Any]) -> Dict[str, Any]:
    """Reduce a CrUX API record. Percentiles arrive as numbers or, for CLS, as text."""
    record = data.get("record") if isinstance(data, dict) else None
    if not isinstance(record, dict) or "metrics" not in record:
        raise InputError("this is not a Chrome UX Report API response")
    values = {}
    for label, (_, key, good, poor, unit) in FIELD_METRICS.items():
        metric = record["metrics"].get(key) or {}
        raw = (metric.get("percentiles") or {}).get("p75")
        if raw is None:
            continue
        shares = [item.get("density") for item in metric.get("histogram") or []]
        values[label] = {"p75": float(raw), "unit": unit, "rating": rate(float(raw), good, poor),
                         "good_share": round(shares[0], 3) if shares and shares[0] is not None else None}
    period, key = record.get("collectionPeriod") or {}, record.get("key") or {}
    return {"target": key.get("url") or key.get("origin"), "scope": "url" if key.get("url") else "origin", "form_factor": key.get("formFactor") or "all",
            "metrics": values, "assessment": assess({name: item["rating"] for name, item in values.items()}),
            "period": [_iso(period.get("firstDate")), _iso(period.get("lastDate"))]}


def parse_crux_history(data: Dict[str, Any]) -> Rows:
    """Return one row per collection period with p75 values (milliseconds; CLS has no unit)."""
    record = data.get("record") if isinstance(data, dict) else None
    if not isinstance(record, dict) or "collectionPeriods" not in record:
        raise InputError("this is not a CrUX History API response")
    about = record.get("key") or {}
    rows = [{"target": about.get("url") or about.get("origin"), "period_end": _iso(item.get("lastDate"))} for item in record["collectionPeriods"]]
    for label, (_, key, _, _, _) in FIELD_METRICS.items():
        series = (((record.get("metrics") or {}).get(key) or {}).get("percentilesTimeseries") or {}).get("p75s") or []
        for row, value in zip(rows, series):
            # A period without enough data is null or the text "NaN".
            row[label] = (float(value) if label == "CLS" else round(float(value))) if value not in (None, "NaN") else None
    return rows


def _iso(value: Optional[Dict[str, int]]) -> Optional[str]:
    return f"{value['year']:04d}-{value['month']:02d}-{value['day']:02d}" if value else None


# --------------------------------------------------------------------------- requests

def api_key(variable: str, required: bool) -> Optional[str]:
    key = os.environ.get(variable, "").strip()
    if required and not key:
        raise InputError(f"set the environment variable {variable} to a Google API key with this API enabled (see tools/pagespeed-insights.md)")
    return key or None


def fetch_psi(url: str, strategy: str, key: Optional[str], timeout: float = 120) -> Dict[str, Any]:
    """Run PageSpeed Insights. The key travels in a header so it cannot end up in URL logs."""
    query = urlencode({"url": url, "strategy": strategy.upper(), "category": "PERFORMANCE"})
    request = urllib.request.Request(f"{PSI_ENDPOINT}?{query}")
    if key:
        request.add_header("X-Goog-Api-Key", key)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        message = api_message(exc.read())
        if exc.code == 429 and not key:
            message += " Requests without a key share a small quota; set PSI_API_KEY."
        raise ApiError(exc.code, message) from exc
    except (OSError, ValueError) as exc:
        raise ToolError(f"PageSpeed Insights request failed: {exc}") from exc


def fetch_crux(target: str, scope: str, form_factor: Optional[str], key: str, history: bool = False) -> Optional[Dict[str, Any]]:
    """Query CrUX. Returns None when Chrome has too little data for the target (HTTP 404)."""
    body: Dict[str, Any] = {scope: target}
    if form_factor:
        body["formFactor"] = form_factor
    try:
        return post_json(CRUX_HISTORY_ENDPOINT if history else CRUX_ENDPOINT, body, headers={"X-Goog-Api-Key": key})
    except ApiError as exc:
        if exc.status == 404:
            return None
        raise


# --------------------------------------------------------------------------- issues

def show(label: str, value: float) -> str:
    """Format a metric for people: 2.8 s, 210 ms, 0.12."""
    if label == "CLS":
        return f"{value:.2f}"
    return f"{value / 1000:.1f} s" if value >= 1000 else f"{value:.0f} ms"


def performance_issues(results: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Build issues from parsed PSI or CrUX results. Lab data alone never yields a verified issue."""
    urls = [item.get("url") or item.get("target") for item in results]
    groups: Dict[str, Rows] = {"cwv_poor": [], "cwv_needs_improvement": [], "cwv_no_field_data": [], "lab_performance": []}
    for item, url in zip(results, urls):
        field = item.get("field") if "field" in item else item
        metrics = (field or {}).get("metrics") or {}
        rated = {name: metrics[name] for name in CORE if name in metrics}
        scope = {"url": " (this page)", "origin": " (whole origin)"}.get((field or {}).get("scope") or "", "")
        worst = [name for name, value in rated.items() if value["rating"] == "poor"]
        middling = [name for name, value in rated.items() if value["rating"] == "needs improvement"]
        if worst or middling:
            names = worst or middling
            groups["cwv_poor" if worst else "cwv_needs_improvement"].append({
                "url": url, "observed": ", ".join(f"{name} {show(name, rated[name]['p75'])}" for name in names) + f" at the 75th percentile of real users{scope}",
                "expected": ", ".join(f"{name} {show(name, FIELD_METRICS[name][2])} or less" for name in names)})
        elif not rated:
            groups["cwv_no_field_data"].append({"url": url, "observed": "no Chrome UX Report data for this URL or origin", "expected": "field data, or your own real user monitoring"})
            slow = [f"{name} {show(name, value['value'])}" for name, value in (item.get("lab") or {}).items() if value["rating"] == "poor"]
            if slow:
                groups["lab_performance"].append({"url": url, "observed": "one simulated load: " + ", ".join(slow), "expected": "good lab values, confirmed by field data"})
    return [make_issue(code, [row["url"] for row in rows], population=urls, evidence=rows, source="Chrome UX Report" if code != "lab_performance" else "Lighthouse")
            for code, rows in groups.items() if rows]
