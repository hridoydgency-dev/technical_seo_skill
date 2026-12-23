#!/usr/bin/env python3
"""Download Search Console performance data (Search Analytics API, read-only).

Clicks, impressions, CTR and position by page, query, date, device, country or search
appearance. With --compare-previous it adds the period before, for traffic drop analysis.
Needs GSC_ACCESS_TOKEN with the scope webmasters.readonly.
"""
from __future__ import annotations

import sys
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

from tseo.common import InputError, Report, emit, make_parser, positive_int, run, setup_logging  # noqa: E402
from tseo.gsc import access_token, check_property, compare_periods, date_range, search_analytics  # noqa: E402

EXAMPLES = """  fetch_search_analytics.py --site sc-domain:example.com --out gsc-pages.csv
  fetch_search_analytics.py --site sc-domain:example.com --dimensions date --start 2026-01-01 --end 2026-11-30
  fetch_search_analytics.py --site sc-domain:example.com --compare-previous --out change.csv"""
DIMENSIONS = ("page", "query", "date", "device", "country", "searchAppearance")


def main(argv=None) -> int:
    parser = make_parser("fetch_search_analytics.py", "Download Search Console performance data.", EXAMPLES)
    parser.add_argument("--site", required=True, metavar="PROPERTY", help="sc-domain:example.com, or a URL prefix with a trailing slash")
    parser.add_argument("--dimensions", default="page", metavar="LIST", help=f"comma-separated: {', '.join(DIMENSIONS)} (default: page)")
    parser.add_argument("--start", metavar="DATE", help="first day, YYYY-MM-DD (default: 28 days before the end)")
    parser.add_argument("--end", metavar="DATE", help="last day, YYYY-MM-DD (default: three days ago)")
    parser.add_argument("--type", choices=("web", "image", "video", "news", "discover", "googleNews"), default="web", help="search type (default: web)")
    parser.add_argument("--page-contains", metavar="TEXT", help="only pages whose URL contains TEXT")
    parser.add_argument("--max-rows", type=positive_int, default=100_000, metavar="N", help="stop after N rows (default: 100000)")
    parser.add_argument("--compare-previous", action="store_true", help="add the period of equal length before --start")
    args = parser.parse_args(argv)
    setup_logging(args)
    site, dimensions = check_property(args.site), [name.strip() for name in args.dimensions.split(",") if name.strip()]
    unknown = [name for name in dimensions if name not in DIMENSIONS]
    if unknown or not dimensions:
        raise InputError(f"--dimensions accepts {', '.join(DIMENSIONS)}; got {args.dimensions!r}")
    if args.compare_previous and "date" in dimensions:
        raise InputError("--compare-previous cannot be combined with the date dimension")
    first, last = date_range(args.start, args.end)
    token = access_token()
    body = {"dimensions": dimensions, "type": args.type}
    if args.page_contains:
        body["dimensionFilterGroups"] = [{"filters": [{"dimension": "page", "operator": "contains", "expression": args.page_contains}]}]

    def load(start, end):
        return list(search_analytics(site, {**body, "startDate": start.isoformat(), "endDate": end.isoformat()}, token, args.max_rows))
    rows = load(first, last)
    summary = {"site": site, "period": f"{first} to {last}", "rows": len(rows), "clicks": sum(row["clicks"] or 0 for row in rows), "impressions": sum(row["impressions"] or 0 for row in rows)}
    if args.compare_previous:
        length = (last - first).days + 1
        before = load(first - timedelta(days=length), first - timedelta(days=1))
        rows = compare_periods(before, rows, dimensions)
        summary.update(previous_period=f"{first - timedelta(days=length)} to {first - timedelta(days=1)}", clicks_before=sum(row["clicks"] or 0 for row in before))
    report = Report("fetch_search_analytics", {"site": site, "dimensions": dimensions, "type": args.type}, summary, rows)
    if "query" in dimensions:
        report.limitations.append("Rare queries are anonymized and missing from these rows, so row totals are lower than the totals in Search Console.")
    if len(rows) >= args.max_rows:
        report.limitations.append(f"Stopped at {args.max_rows} rows. Totals are incomplete.")
    report.limitations.append("The API returns top rows, up to 50,000 per day and search type. Dates use Pacific time.")
    return emit(report, args)


if __name__ == "__main__":
    run(main)
