#!/usr/bin/env python3
"""Check the HTTP status of URLs, or list statuses from a saved crawl.

Live URLs are requested once each without following redirects, so the reported status is the
one a crawler gets first. Timeouts, DNS and TLS errors are results too and appear as rows.
"""
from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

from tseo.common import emit, make_parser, run, setup_logging  # noqa: E402
from tseo.inputs import add_source_args, load_source  # noqa: E402
from tseo.issues import add_priority_args, rank_for  # noqa: E402
from tseo.statuses import analyze_statuses, status_rows  # noqa: E402

EXAMPLES = """  check_status.py --url https://example.com/a --url https://example.com/b
  check_status.py --url-file urls.txt --out statuses.csv
  check_status.py --crawl crawl --fail-on high"""


def main(argv=None) -> int:
    parser = make_parser("check_status.py", "Check HTTP status codes.", EXAMPLES)
    add_source_args(parser)
    add_priority_args(parser)
    args = parser.parse_args(argv)
    setup_logging(args)
    source = load_source(args, need_response=False)
    rows = status_rows(source.records)
    counts = Counter(str(row["status"] or "no response") for row in rows)
    issues = analyze_statuses(source.records, source.home if source.meta else None)
    columns = ["url", "status", "result", "redirect_to", "elapsed_ms", "error"] + (["inlinks"] if source.meta else [])
    report = source.report("check_status", summary={"urls": len(rows), **{f"status_{code}": count for code, count in counts.most_common()}}, rows=rows,
                           columns=columns, issues=rank_for(args, issues))
    return emit(report, args)


if __name__ == "__main__":
    run(main)
