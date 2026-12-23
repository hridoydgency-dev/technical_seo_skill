#!/usr/bin/env python3
"""Validate sitemap files and, on request, the URLs they list.

Always checks the files: XML, size and URL limits, namespace, absolute URLs, lastmod format,
duplicates and nesting. With --check-urls it also requests the listed URLs and reports every
one that does not return an indexable 200 page.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

from tseo.common import Report, emit, make_parser, positive_int, run, setup_logging  # noqa: E402
from tseo.coverage import compare_sitemap, sitemap_file_issues  # noqa: E402
from tseo.crawler import fetch_records  # noqa: E402
from tseo.inputs import add_sitemap_args, load_sitemaps, spread  # noqa: E402
from tseo.issues import add_priority_args, make_issue, rank_for  # noqa: E402

EXAMPLES = """  validate_sitemap.py --site https://example.com
  validate_sitemap.py --site https://example.com --check-urls --sample 200
  validate_sitemap.py --file new-sitemap.xml --base-url https://example.com/sitemap.xml"""


def main(argv=None) -> int:
    parser = make_parser("validate_sitemap.py", "Validate XML sitemaps and the URLs they list.", EXAMPLES)
    parser.add_argument("--check-urls", action="store_true", help="request the listed URLs (one GET each)")
    parser.add_argument("--sample", type=positive_int, default=100, metavar="N",
                        help="URLs to request, spread evenly over the list (default: 100)")
    add_sitemap_args(parser)
    add_priority_args(parser)
    args = parser.parse_args(argv)
    setup_logging(args)
    collection, inputs, client = load_sitemaps(args)
    issues = sitemap_file_issues(collection)
    if not collection.files:
        issues.append(make_issue("sitemap_missing", [inputs["site"]], source="robots.txt and common sitemap addresses",
                                 evidence=[{"url": inputs["site"], "observed": "no sitemap found", "expected": "a sitemap of canonical URLs"}]))
    rows = [{"sitemap": item.url, "type": item.kind, "status": item.status, "urls": len(item.entries), "children": len(item.children), "bytes": item.bytes,
             "lastmod_share": f"{sum(1 for entry in item.entries if entry.lastmod) / len(item.entries):.0%}" if item.entries else None,
             "findings": [f"{finding['severity']}: {finding['message']}" for finding in item.findings] or ["none"]} for item in collection.files]
    summary = {"sitemap_files": len(collection.files), "unique_urls": len(collection.urls)}
    report = Report("validate_sitemap", inputs, summary, rows)
    if args.check_urls and collection.urls:
        chosen = spread(collection.urls, args.sample)
        records = fetch_records(client, chosen, concurrency=args.concurrency)
        checked, found = compare_sitemap(records, collection)
        # Without a crawl nothing is known about links or about pages outside the sitemap.
        issues += [{**issue, "affected_total": len(records)} for issue in found if issue["code"] in ("sitemap_non_200", "sitemap_not_indexable")]
        report.rows = [{"url": row["url"], "status": row["status"], "state": row["state"],
                        "result": "ok" if row["state"] == "indexable" else row["finding"], "sitemap": row["sitemap"]} for row in checked if row["in_crawl"]]
        report.summary.update(urls_checked=len(records), urls_ok=sum(1 for row in report.rows if row["result"] == "ok"),
                              files=[f"{row['sitemap']} ({row['type']}, {row['urls']} URLs)" for row in rows])
        if len(chosen) < len(collection.urls):
            report.limitations.append(f"Requested {len(chosen)} of {len(collection.urls)} URLs, spread evenly. Raise --sample for more.")
    elif collection.urls:
        report.limitations.append("The listed URLs were not requested. Add --check-urls to test status and indexability.")
    report.issues = rank_for(args, issues)
    return emit(report, args)


if __name__ == "__main__":
    run(main)
