#!/usr/bin/env python3
"""Ask Search Console how Google sees specific URLs (URL Inspection API, read-only).

Returns index status, reason, last crawl, and the declared and Google-selected canonical. It
reads the index, runs no live test, and cannot request indexing. Needs GSC_ACCESS_TOKEN with
the scope webmasters.readonly. Quota: 2,000 URLs per day and property.
"""
from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

from tseo.common import InputError, Report, ToolError, emit, make_parser, positive_int, read_url_list, run, setup_logging  # noqa: E402
from tseo.gsc import INSPECTIONS_PER_DAY, access_token, check_property, in_property, inspect_urls  # noqa: E402
from tseo.inputs import normalize_all, spread  # noqa: E402

EXAMPLES = """  inspect_urls.py --site sc-domain:example.com --url https://example.com/page
  inspect_urls.py --site https://example.com/ --url-file pages.txt --max 200 --out inspections.json"""


def main(argv=None) -> int:
    parser = make_parser("inspect_urls.py", "Read index status through the URL Inspection API.", EXAMPLES)
    parser.add_argument("--site", required=True, metavar="PROPERTY", help="sc-domain:example.com, or a URL prefix with a trailing slash")
    parser.add_argument("--url", action="append", default=[], metavar="URL", help="URL to inspect; repeatable")
    parser.add_argument("--url-file", metavar="FILE", help="URLs from a text or CSV file")
    parser.add_argument("--max", type=positive_int, default=50, metavar="N", help="inspect at most N URLs, spread over the list (default: 50)")
    args = parser.parse_args(argv)
    setup_logging(args)
    site = check_property(args.site)
    urls = normalize_all(args.url + (read_url_list(args.url_file) if args.url_file else []), "--url")
    if not urls:
        raise InputError("give at least one --url or a --url-file")
    if args.max > INSPECTIONS_PER_DAY:
        raise InputError(f"--max is limited to {INSPECTIONS_PER_DAY}, the daily quota per property")
    outside = [url for url in urls if not in_property(url, site)]
    if outside:
        raise InputError(f"{len(outside)} URL(s) are outside {site}, for example {outside[0]}")
    chosen = spread(urls, args.max)
    rows, failures = inspect_urls(site, chosen, access_token())
    if not rows:
        raise ToolError(f"no URL could be inspected. {failures[0][1]}")
    report = Report("inspect_urls", {"site": site, "urls": len(chosen)}, {"inspected": len(rows), **Counter(row["coverage_state"] or "no state" for row in rows)}, rows)
    if not args.out:
        report.columns = ["url", "verdict", "coverage_state", "last_crawl_time", "google_canonical", "user_canonical", "page_fetch_state", "robots_txt_state", "indexing_state"]
    for url, message in failures:
        report.add_error(url, message)
    if len(chosen) < len(urls):
        report.limitations.append(f"Inspected {len(chosen)} of {len(urls)} URLs, spread evenly. Raise --max for more.")
    report.limitations.append("Shows the last indexed version, not the live page. Changes since the last crawl are not reflected.")
    return emit(report, args)


if __name__ == "__main__":
    run(main)
