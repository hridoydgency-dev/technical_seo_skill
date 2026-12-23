#!/usr/bin/env python3
"""Find pages that share a title, meta description, H1 or main content.

Only indexable pages count by default: a canonicalized or noindexed page may repeat a title
without harm. Duplicate content is the more important finding, because repeated titles are
often just its symptom.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

from tseo.common import emit, make_parser, run, setup_logging  # noqa: E402
from tseo.inputs import add_source_args, load_source  # noqa: E402
from tseo.issues import add_priority_args, rank_for  # noqa: E402
from tseo.metadata import analyze_metadata, duplicate_content, duplicate_groups  # noqa: E402
from tseo.records import html_pages, indexable_pages  # noqa: E402
from tseo.urls import url_signature  # noqa: E402

EXAMPLES = """  find_duplicates.py --crawl crawl
  find_duplicates.py --crawl crawl --field title --out duplicate-titles.csv
  find_duplicates.py --crawl crawl --field content"""
FIELDS = ("title", "description", "h1", "content")


def main(argv=None) -> int:
    parser = make_parser("find_duplicates.py", "Find duplicate titles, descriptions, H1s and content.", EXAMPLES)
    parser.add_argument("--field", action="append", choices=FIELDS, help="what to compare; repeatable (default: all)")
    parser.add_argument("--all-pages", action="store_true", help="include pages that are not indexable")
    add_source_args(parser)
    add_priority_args(parser)
    args = parser.parse_args(argv)
    setup_logging(args)
    source = load_source(args)
    fields = args.field or list(FIELDS)
    pages = html_pages(source.records) if args.all_pages else indexable_pages(source.records)
    rows, summary = [], {"pages_compared": len(pages)}
    for field in fields:
        if field == "content":
            groups, _ = duplicate_content(source.records)
            found = [{"field": f"content ({group['kind']})", "pages": group["pages"], "value": None, "urls": group["urls"], "patterns": group["patterns"]}
                     for group in groups]
        else:
            found = [{"field": field, "pages": len(urls), "value": text, "urls": urls, "patterns": sorted({url_signature(url) for url in urls})[:5]}
                     for text, urls in duplicate_groups(pages, field)]
        rows += found
        summary[f"{field}_groups"] = len(found)
    codes = {"title": "title_duplicate", "description": "description_duplicate"}
    issues = [issue for issue in analyze_metadata(source.records) if issue["code"] in {codes.get(field) for field in fields}]
    if "content" in fields:
        issues += duplicate_content(source.records)[1]
    report = source.report("find_duplicates", summary=summary, rows=rows, columns=["field", "pages", "value", "patterns", "urls"], issues=rank_for(args, issues))
    if any(record.get("imported") for record in source.records) and "content" in fields:
        report.limitations.append("Content could not be compared, because a crawler export holds no page text.")
    return emit(report, args)


if __name__ == "__main__":
    run(main)
