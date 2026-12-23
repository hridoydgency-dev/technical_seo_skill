#!/usr/bin/env python3
"""Join a crawl with Search Console and analytics exports, and explain where they disagree.

Accepts any combination of: indexed pages, one export per "not indexed" reason, the
Performance report, URL Inspection results and analytics landing pages. No API access needed;
all of these can be exported as CSV from the reports.
"""
from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

from tseo.common import InputError, Report, emit, make_parser, run, setup_logging  # noqa: E402
from tseo.coverage import analyze_gsc, gsc_inventory, segment  # noqa: E402
from tseo.gsc import read_inspections, read_landing_pages, read_performance, read_url_export  # noqa: E402
from tseo.inputs import completeness_notes  # noqa: E402
from tseo.issues import add_priority_args, rank_for  # noqa: E402
from tseo.records import read_meta, read_records  # noqa: E402

EXAMPLES = """  compare_crawl_gsc.py --crawl crawl --indexed indexed.csv --performance pages.csv
  compare_crawl_gsc.py --crawl crawl --not-indexed "Crawled - currently not indexed=crawled.csv" --out inventory.csv
  compare_crawl_gsc.py --crawl crawl --inspection inspections.json --by directory"""


def main(argv=None) -> int:
    parser = make_parser("compare_crawl_gsc.py", "Compare a crawl with Search Console data.", EXAMPLES)
    parser.add_argument("--crawl", required=True, metavar="PATH", help="crawl folder, pages.jsonl or crawler CSV export")
    parser.add_argument("--indexed", action="append", default=[], metavar="FILE", help="Page indexing export of indexed pages")
    parser.add_argument("--not-indexed", action="append", default=[], metavar="REASON=FILE", help="export of one reason, with the reason as shown in the report; repeatable")
    parser.add_argument("--performance", metavar="FILE", help="Performance report, Pages table")
    parser.add_argument("--inspection", metavar="FILE", help="JSON written by inspect_urls.py")
    parser.add_argument("--landing-pages", metavar="FILE", help="analytics landing page export (GA4 CSV)")
    parser.add_argument("--by", choices=("directory", "crawl_state", "in_sitemap"), help="count index states per group instead of listing URLs")
    add_priority_args(parser)
    args = parser.parse_args(argv)
    setup_logging(args)
    records, meta = read_records(args.crawl), read_meta(args.crawl)
    indexed = {}
    for path in args.indexed:
        indexed.update(read_url_export(path))
    excluded = {}
    for item in args.not_indexed:
        reason, separator, path = item.rpartition("=")
        if not separator or not reason.strip() or not path:
            raise InputError(f"--not-indexed expects REASON=FILE, got {item!r}")
        excluded.setdefault(reason.strip(), {}).update(read_url_export(path))
    performance = read_performance(args.performance) if args.performance else {}
    inspections = read_inspections(args.inspection) if args.inspection else {}
    landing = read_landing_pages(args.landing_pages, meta.get("home_url") or records[0]["url"]) if args.landing_pages else {}
    if not (indexed or excluded or performance or inspections or landing):
        raise InputError("give at least one of --indexed, --not-indexed, --performance, --inspection or --landing-pages")
    in_sitemap = [record["url"] for record in records if record.get("in_sitemap") or "sitemap" in (record.get("sources") or [])]
    rows, issues = analyze_gsc(gsc_inventory(records, indexed=indexed, excluded=excluded, performance=performance, inspections=inspections,
                                             sitemap_urls=in_sitemap, landing=landing))
    report = Report("compare_crawl_gsc", {"crawl": args.crawl, "sources": [name for name, data in (
        ("indexed", indexed), ("not indexed", excluded), ("performance", performance), ("inspection", inspections), ("landing pages", landing)) if data]},
        {"urls": len(rows), **{f"gsc_{status.replace(' ', '_')}": count for status, count in Counter(row["gsc_status"] for row in rows).most_common()},
         **Counter(row["finding"] for row in rows if row["finding"])},
        segment(rows, args.by) if args.by else rows, issues=rank_for(args, issues), limitations=completeness_notes(records, meta))
    if not args.by and not args.out:
        report.columns = ["url", "finding", "gsc_status", "gsc_reason", "crawl_state", "clicks", "impressions", "inlinks", "depth", "google_canonical"]
    if any(len(urls) >= 1000 for urls in [indexed, *excluded.values()]):
        report.limitations.append("Page indexing exports stop at 1,000 examples, so absence from the export proves nothing. Use smaller URL-prefix properties to see more.")
    if meta.get("limit_reached"):
        report.limitations.append("The crawl was cut short, so 'not found by the crawl' may only mean 'not reached yet'.")
    return emit(report, args)


if __name__ == "__main__":
    run(main)
