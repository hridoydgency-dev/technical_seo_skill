#!/usr/bin/env python3
"""List every query parameter in a set of URLs, classify it and say how to treat it.

Categories: tracking, session, sort, filter, search, pagination, view, action, language and
unknown. The name suggests a category; only the page shows what the parameter really does, so
check one example URL per parameter before acting.
"""
from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

from tseo.common import InputError, Report, emit, make_parser, read_url_list, run, setup_logging  # noqa: E402
from tseo.inputs import completeness_notes, normalize_all  # noqa: E402
from tseo.issues import add_priority_args, rank_for  # noqa: E402
from tseo.records import read_meta, read_records  # noqa: E402
from tseo.urlchecks import analyze_urls, known_urls, parameter_rows  # noqa: E402

EXAMPLES = """  detect_parameters.py --crawl crawl
  detect_parameters.py --file urls-from-logs.txt --out parameters.csv"""


def main(argv=None) -> int:
    parser = make_parser("detect_parameters.py", "Inventory and classify URL parameters.", EXAMPLES)
    parser.add_argument("--crawl", metavar="PATH", help="crawl folder; also finds parameter URLs that were linked but skipped")
    parser.add_argument("--file", metavar="FILE", help="URLs from a text or CSV file, for example a log or Search Console export")
    add_priority_args(parser)
    args = parser.parse_args(argv)
    setup_logging(args)
    if bool(args.crawl) == bool(args.file):
        raise InputError("choose either --crawl or --file")
    issues, limitations = [], []
    if args.crawl:
        records, meta = read_records(args.crawl), read_meta(args.crawl)
        urls, limitations = known_urls(records, meta), completeness_notes(records, meta)
        wanted = ("url_session_id", "url_parameters_indexable", "url_crawl_trap", "internal_tracking_links")
        issues = [issue for issue in analyze_urls(records, meta) if issue["code"] in wanted]
    else:
        urls = normalize_all(read_url_list(args.file), args.file)
    rows = parameter_rows(urls)
    with_query = sum(1 for url in urls if "?" in url)
    report = Report("detect_parameters", {"crawl": args.crawl, "file": args.file}, {
        "urls": len(urls), "urls_with_parameters": with_query, "parameters": len(rows), **Counter(row["category"] for row in rows)}, rows,
        ["parameter", "category", "urls", "distinct_values", "example_values", "example_url", "guidance"], rank_for(args, issues), limitations=limitations)
    return emit(report, args)


if __name__ == "__main__":
    run(main)
