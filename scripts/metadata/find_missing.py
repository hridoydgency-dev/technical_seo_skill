#!/usr/bin/env python3
"""Find indexable pages without a title, description, H1, language or viewport.

A missing element is a fact; its importance depends on the page. A missing meta description
is rated low on purpose, because Google writes snippets itself.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

from tseo.common import emit, make_parser, run, setup_logging  # noqa: E402
from tseo.inputs import add_source_args, load_source  # noqa: E402
from tseo.issues import add_priority_args, issue_rows, rank_for  # noqa: E402
from tseo.metadata import analyze_metadata  # noqa: E402
from tseo.records import indexable_pages  # noqa: E402

EXAMPLES = """  find_missing.py --crawl crawl
  find_missing.py --url-file landing-pages.txt --out missing.csv"""
CODES = ("title_missing", "title_multiple", "description_missing", "h1_missing", "lang_missing", "viewport_missing")


def main(argv=None) -> int:
    parser = make_parser("find_missing.py", "Find indexable pages with missing metadata.", EXAMPLES)
    add_source_args(parser)
    add_priority_args(parser)
    args = parser.parse_args(argv)
    setup_logging(args)
    source = load_source(args)
    pages = indexable_pages(source.records)
    issues = [issue for issue in analyze_metadata(source.records) if issue["code"] in CODES]
    report = source.report("find_missing", summary={"indexable_pages": len(pages), **{issue["code"]: issue["affected_count"] for issue in issues}},
                           rows=issue_rows(issues), issues=rank_for(args, issues))
    if len(pages) < len(source.records):
        report.limitations.append(f"{len(source.records) - len(pages)} URL(s) that are not indexable HTML pages were left out.")
    return emit(report, args)


if __name__ == "__main__":
    run(main)
