#!/usr/bin/env python3
"""Find canonical faults: conflicts, wrong placement, bad targets, chains and loops.

A canonical can only be judged together with its target. Targets missing from the input are
listed as unchecked, or requested with --fetch-targets.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

from tseo.canonical import analyze_canonicals  # noqa: E402
from tseo.common import emit, make_parser, run, setup_logging  # noqa: E402
from tseo.crawler import fetch_records  # noqa: E402
from tseo.inputs import add_source_args, load_source, spread  # noqa: E402
from tseo.issues import add_priority_args, issue_rows, rank_for  # noqa: E402
from tseo.net import client_from_args  # noqa: E402

EXAMPLES = """  check_canonicals.py --crawl crawl --fetch-targets 50
  check_canonicals.py --url-file pages.txt --fetch-targets 50 --fail-on high"""


def main(argv=None) -> int:
    parser = make_parser("check_canonicals.py", "Find canonical conflicts and bad canonical targets.", EXAMPLES)
    parser.add_argument("--fetch-targets", type=int, default=0, metavar="N", help="request up to N canonical targets missing from the input")
    add_source_args(parser)
    add_priority_args(parser)
    args = parser.parse_args(argv)
    setup_logging(args)
    source = load_source(args)
    rows, issues, unchecked = analyze_canonicals(source.records)
    if unchecked and args.fetch_targets:
        extra = fetch_records(client_from_args(args, source.home), spread(unchecked, args.fetch_targets), concurrency=args.concurrency)
        # Targets are only looked up. Their own canonicals are not part of the question.
        rows, issues, unchecked = analyze_canonicals(source.records, extra)
    report = source.report("check_canonicals", summary={"pages": len(source.records), "canonicals": sum(1 for row in rows if row["canonical"]),
                                                         "issue_types": len(issues), "targets_not_checked": len(unchecked)},
                           rows=issue_rows(issues), issues=rank_for(args, issues))
    if unchecked:
        report.limitations.append(f"{len(unchecked)} canonical target(s) are not in the input, for example {unchecked[0]}. Add --fetch-targets N to request them.")
    report.limitations.append("A declared canonical is a hint. Compare with the Google-selected canonical in Search Console before calling it wrong.")
    return emit(report, args)


if __name__ == "__main__":
    run(main)
