"""Search Console exports, URL Inspection API and Search Analytics API.

Credentials come only from the environment. The token needs the read-only scope
https://www.googleapis.com/auth/webmasters.readonly. Nothing here can change a property.
"""
from __future__ import annotations

import csv
import json
import os
import re
import time
import urllib.error
import urllib.request
from datetime import date, timedelta
from typing import Any, Dict, Iterator, List, Optional, Sequence, Tuple
from urllib.parse import quote

from .common import InputError, ToolError, find_column, log, read_csv_rows, read_text_file
from .urls import UrlError, normalize_url

TOKEN_VARIABLE = "GSC_ACCESS_TOKEN"
INSPECTION_ENDPOINT = "https://searchconsole.googleapis.com/v1/urlInspection/index:inspect"
ANALYTICS_ENDPOINT = "https://www.googleapis.com/webmasters/v3/sites/{site}/searchAnalytics/query"
# Documented per-property quota for URL Inspection.
INSPECTIONS_PER_DAY = 2000
ROWS_PER_REQUEST = 25_000
INDEXED_VERDICTS = {"PASS", "PARTIAL"}


# --------------------------------------------------------------------------- exports

def parse_number(text: str) -> Optional[float]:
    """Parse 1,234 / 1.234,5 / 3.4% as exported in different locales."""
    cleaned = re.sub(r"[%\s\u00a0]", "", text or "")
    if not cleaned or cleaned in ("-", "--"):
        return None
    if re.fullmatch(r"-?\d{1,3}(,\d{3})+(\.\d+)?", cleaned):
        cleaned = cleaned.replace(",", "")
    elif re.fullmatch(r"-?\d{1,3}(\.\d{3})+(,\d+)?", cleaned) or re.fullmatch(r"-?\d+,\d+", cleaned):
        cleaned = cleaned.replace(".", "").replace(",", ".")
    try:
        return float(cleaned)
    except ValueError:
        return None


def read_performance(path: str) -> Dict[str, Dict[str, Optional[float]]]:
    """Read a Performance export (Pages table) or the output of fetch_search_analytics.py."""
    rows = read_csv_rows(path)
    if not rows:
        raise InputError(f"{path} has a header but no rows")
    url_column = find_column(rows[0].keys(), ("top pages", "page", "pages", "url", "landing page", "address"))
    if not url_column:
        raise InputError(f"{path}: no page column. Export the Pages table from the Performance report (columns: {', '.join(rows[0])})")
    columns = {name: find_column(rows[0].keys(), (name,)) for name in ("clicks", "impressions", "ctr", "position")}
    if not columns["clicks"] and not columns["impressions"]:
        raise InputError(f"{path}: no Clicks or Impressions column")
    pages: Dict[str, Dict[str, Optional[float]]] = {}
    skipped = 0
    for row in rows:
        try:
            url = normalize_url(row[url_column])
        except UrlError:
            skipped += 1
            continue
        values = {name: parse_number(row[column]) if column else None for name, column in columns.items()}
        if url in pages:  # several rows per page occur when the export has more dimensions
            for name in ("clicks", "impressions"):
                pages[url][name] = (pages[url][name] or 0) + (values[name] or 0)
        else:
            pages[url] = values
    if skipped:
        log.warning("%s: %d row(s) without a usable URL were skipped", path, skipped)
    if not pages:
        raise InputError(f"{path}: no usable URLs")
    return pages


def read_landing_pages(path: str, base: str) -> Dict[str, Optional[float]]:
    """Read an analytics landing page export. Returns {url: sessions}.

    GA4 exports paths, not URLs, and starts the file with comment lines, so ``base`` supplies
    the host and lines beginning with # are skipped.
    """
    lines = [line for line in read_text_file(path).splitlines() if line.strip() and not line.startswith("#")]
    rows = list(csv.DictReader(lines))
    page = find_column(rows[0].keys(), ("landing page + query string", "landing page", "page path and screen class", "page path", "url", "page")) if rows else None
    if not page:
        raise InputError(f"{path}: no landing page column found")
    count = find_column(rows[0].keys(), ("sessions", "entrances", "visits", "active users", "total users", "users"))
    found: Dict[str, Optional[float]] = {}
    for row in rows:
        text = (row.get(page) or "").strip()
        if not text.startswith(("/", "http")):
            continue  # "(not set)" and the totals row
        try:
            url = normalize_url(text, base)
        except UrlError as exc:
            log.warning("%s: skipped a row: %s", path, exc)
            continue
        found[url] = (found.get(url) or 0) + (parse_number(row.get(count) or "") or 0) if count else None
    if not found:
        raise InputError(f"{path}: no usable landing pages")
    return found


def read_url_export(path: str) -> Dict[str, Optional[str]]:
    """Read a Page indexing export for one reason. Returns {url: last crawled}."""
    rows = read_csv_rows(path)
    column = find_column(rows[0].keys(), ("url", "page", "address")) if rows else None
    if not column:
        raise InputError(f"{path}: no URL column. Open one reason in the Page indexing report and export its examples.")
    crawled = find_column(rows[0].keys(), ("last crawled",))
    found: Dict[str, Optional[str]] = {}
    for row in rows:
        try:
            found[normalize_url(row[column])] = (row[crawled] or None) if crawled else None
        except UrlError as exc:
            log.warning("%s: skipped a row: %s", path, exc)
    if not found:
        raise InputError(f"{path}: no usable URLs")
    return found


def read_inspections(path: str) -> Dict[str, Dict[str, Any]]:
    """Read the JSON written by inspect_urls.py, or raw API responses saved as a list."""
    try:
        with open(path, encoding="utf-8-sig") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise InputError(f"cannot read {path}: {exc}") from exc
    rows = data.get("rows") if isinstance(data, dict) else data
    if not isinstance(rows, list):
        raise InputError(f"{path}: expected the JSON output of inspect_urls.py")
    found = {}
    for row in rows:
        if isinstance(row, dict) and row.get("url"):
            found[normalize_url(row["url"])] = row
    if not found:
        raise InputError(f"{path} contains no inspected URLs")
    return found


# --------------------------------------------------------------------------- API

def access_token() -> str:
    token = os.environ.get(TOKEN_VARIABLE, "").strip()
    if not token:
        raise InputError(
            f"set the environment variable {TOKEN_VARIABLE} to an OAuth 2.0 access token with the scope "
            "https://www.googleapis.com/auth/webmasters.readonly (see tools/google-search-console.md). "
            "Without API access, export the reports as CSV and use compare_crawl_gsc.py.")
    return token


def check_property(site: str) -> str:
    """Validate a property name: sc-domain:example.com or a URL prefix ending in a slash."""
    if re.fullmatch(r"sc-domain:[A-Za-z0-9.-]+", site):
        return site
    if re.match(r"^https?://", site) and site.endswith("/"):
        return site
    raise InputError(f"{site!r} is not a property name. Use sc-domain:example.com, or a URL prefix that ends with a slash.")


def in_property(url: str, site: str) -> bool:
    if site.startswith("sc-domain:"):
        host = re.sub(r"^https?://([^/:]+).*$", r"\1", url)
        domain = site.split(":", 1)[1].lower()
        return host == domain or host.endswith("." + domain)
    return url.startswith(site)


def post_json(url: str, body: Dict[str, Any], token: Optional[str] = None, timeout: float = 60,
              headers: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    """POST JSON and return the decoded reply. API errors become ToolError with Google's own message."""
    request = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), method="POST")
    request.add_header("Content-Type", "application/json")
    for name, value in (headers or {}).items():
        request.add_header(name, value)
    if token:
        request.add_unredirected_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise ApiError(exc.code, api_message(exc.read())) from exc
    except (OSError, ValueError) as exc:
        raise ToolError(f"request to {url.split('?')[0]} failed: {exc}") from exc


class ApiError(ToolError):
    """An error response from a Google API."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(f"API returned HTTP {status}: {message}")
        self.status = status


def api_message(body: bytes) -> str:
    try:
        return str(json.loads(body.decode("utf-8", "replace"))["error"]["message"])
    except (ValueError, KeyError, TypeError):
        return body.decode("utf-8", "replace")[:200] or "no details"


def flatten_inspection(url: str, response: Dict[str, Any]) -> Dict[str, Any]:
    """Reduce an inspection response to one row. Absent fields stay None and are never guessed."""
    result = response.get("inspectionResult") or {}
    index = result.get("indexStatusResult") or {}
    rich = result.get("richResultsResult") or {}
    return {
        "url": url, "verdict": index.get("verdict"), "coverage_state": index.get("coverageState"),
        "robots_txt_state": index.get("robotsTxtState"), "indexing_state": index.get("indexingState"),
        "page_fetch_state": index.get("pageFetchState"), "crawled_as": index.get("crawledAs"), "last_crawl_time": index.get("lastCrawlTime"),
        "google_canonical": index.get("googleCanonical"), "user_canonical": index.get("userCanonical"),
        "sitemaps": index.get("sitemap") or [], "referring_urls": index.get("referringUrls") or [], "rich_results_verdict": rich.get("verdict"),
        "rich_result_types": [item.get("richResultType") for item in rich.get("detectedItems") or []],
        "report_link": result.get("inspectionResultLink"),
    }


def inspect_urls(site: str, urls: Sequence[str], token: str, delay: float = 0.15) -> Tuple[List[Dict[str, Any]], List[Tuple[str, str]]]:
    """Inspect URLs one by one. Returns (rows, failures). Stops early when access or quota is refused."""
    rows, failures = [], []
    for number, url in enumerate(urls):
        if number:
            time.sleep(delay)
        try:
            rows.append(flatten_inspection(url, post_json(INSPECTION_ENDPOINT, {"inspectionUrl": url, "siteUrl": site}, token)))
        except ApiError as exc:
            failures.append((url, str(exc)))
            if exc.status in (401, 403, 429):
                failures.extend((rest, "not requested: stopped after the error above") for rest in urls[number + 1:])
                break
        except ToolError as exc:
            failures.append((url, str(exc)))
    return rows, failures


def date_range(start: Optional[str], end: Optional[str], days: int = 28) -> Tuple[date, date]:
    """Resolve a date range. The default ends three days ago because newer data is incomplete."""
    try:
        last = date.fromisoformat(end) if end else date.today() - timedelta(days=3)
        first = date.fromisoformat(start) if start else last - timedelta(days=days - 1)
    except ValueError as exc:
        raise InputError(f"dates must look like 2026-05-31: {exc}") from exc
    if first > last:
        raise InputError(f"the start date {first} is after the end date {last}")
    return first, last


def search_analytics(site: str, body: Dict[str, Any], token: str, max_rows: int = 100_000) -> Iterator[Dict[str, Any]]:
    """Yield Search Analytics rows, following pagination until the API returns no more."""
    url, start = ANALYTICS_ENDPOINT.format(site=quote(site, safe="")), 0
    while start < max_rows:
        limit = min(ROWS_PER_REQUEST, max_rows - start)
        rows = post_json(url, {**body, "rowLimit": limit, "startRow": start}, token).get("rows") or []
        for row in rows:
            yield {**dict(zip(body.get("dimensions") or [], row.get("keys") or [])),
                   **{name: row.get(name) for name in ("clicks", "impressions", "ctr", "position")}}
        if len(rows) < limit:
            return
        start += len(rows)
    log.warning("stopped at %d rows; raise --max-rows or narrow the date range", max_rows)


def compare_periods(before: Sequence[Dict[str, Any]], after: Sequence[Dict[str, Any]], dimensions: Sequence[str]) -> List[Dict[str, Any]]:
    """Join two result sets on their dimensions, largest loss of clicks first."""
    def key(row: Dict[str, Any]) -> Tuple[Any, ...]:
        return tuple(row.get(name) for name in dimensions)

    old, new = {key(row): row for row in before}, {key(row): row for row in after}
    rows = []
    for item in dict.fromkeys([*old, *new]):
        was, now = old.get(item) or {}, new.get(item) or {}
        row = dict(zip(dimensions, item))
        for name in ("clicks", "impressions"):
            first, second = was.get(name) or 0, now.get(name) or 0
            row.update({f"{name}_before": first, name: second, f"{name}_change": second - first})
        row.update(position_before=was.get("position"), position=now.get("position"))
        rows.append(row)
    return sorted(rows, key=lambda row: (row["clicks_change"], row["impressions_change"]))
