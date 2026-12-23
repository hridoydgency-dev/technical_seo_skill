#!/usr/bin/env python3
"""Compare the XML sitemaps with a crawl.

Shows sitemap URLs that redirect, fail or decline indexing, sitemap URLs no page links to,
and indexable pages the sitemaps leave out. Needs a crawl folder from crawl_site.py.
"""
from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

from tseo.common import Report, emit, make_parser, run, setup_logging  # noqa: E402
from tseo.coverage import compare_sitemap  # noqa: E402
from tseo.crawler import fetch_records  # noqa: E402
from tseo.inputs import add_sitemap_args, completeness_notes, load_sitemaps, spread  # noqa: E402
from tseo.issues import add_priority_args, rank_for  # noqa: E402
from tseo.records import index_by_url, read_meta, read_records  # noqa: E402

EXAMPLES = """  compare_sitemap_crawl.py --crawl crawl --site https://example.com
  compare_sitemap_crawl.py --crawl crawl --sitemap https://example.com/sitemap.xml --check-missing 100"""


def main(argv=None) -> int:
    parser = make_parser("compare_sitemap_crawl.py", "Compare XML sitemaps with a crawl.", EXAMPLES)
    parser.add_argument("--crawl", required=True, metavar="PATH", help="crawl folder, pages.jsonl or crawler CSV export")
    parser.add_argument("--check-missing", type=int, default=0, metavar="N", help="request up to N sitemap URLs the crawl did not reach")
    add_sitemap_args(parser)
    add_priority_args(parser)
    args = parser.parse_args(argv)
    setup_logging(args)
    records, meta = read_records(args.crawl), read_meta(args.crawl)
    if not (args.site or args.sitemap or args.file):
        args.site = meta.get("home_url")
    collection, inputs, client = load_sitemaps(args)
    unseen = [url for url in collection.urls if url not in index_by_url(records)]
    if args.check_missing and unseen:
        records = records + fetch_records(client, spread(unseen, args.check_missing), concurrency=args.concurrency)
    rows, issues = compare_sitemap(records, collection, meta.get("home_url"), meta.get("complete", True))
    counts = Counter(row["finding"] for row in rows)
    report = Report("compare_sitemap_crawl", {**inputs, "crawl": args.crawl}, {"sitemap_urls": len(collection.urls), "crawled_urls": len(records), **counts},
                    rows=[row for row in rows if row["finding"] != "ok"], columns=["url", "finding", "status", "state", "linked", "sitemap"],
                    issues=rank_for(args, issues), limitations=completeness_notes(records, meta))
    for item in collection.files:
        if item.error:
            report.add_error(item.url, item.error)
    if not collection.files:
        report.add_error("sitemap", "no sitemap found, so nothing could be compared")
    if counts["not reached by the crawl; request it to check its status"]:
        report.limitations.append("Some sitemap URLs were not crawled. Use --check-missing N to request them, or crawl with --sitemap.")
    return emit(report, args)


if __name__ == "__main__":
    run(main)
