#!/usr/bin/env python3
"""Classify whether URLs are technically able to be indexed, and why not.

Combines status, robots.txt, meta robots, X-Robots-Tag and canonical into one state per URL.
"indexable" means eligible. Whether Google has indexed a page is only visible in Search
Console.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

from tseo.common import EXIT_THRESHOLD, emit, make_parser, run, setup_logging  # noqa: E402
from tseo.inputs import add_source_args, load_source  # noqa: E402
from tseo.issues import add_priority_args, rank_for  # noqa: E402
from tseo.records import effective_canonical  # noqa: E402
from tseo.statuses import analyze_indexability, state_summary  # noqa: E402
from tseo.urlchecks import directory_summary  # noqa: E402

EXAMPLES = """  classify_indexability.py --url https://example.com/page
  classify_indexability.py --url-file not-indexed.csv --out states.csv
  classify_indexability.py --crawl crawl --by-directory
  classify_indexability.py --url-file key-pages.txt --expect-indexable"""


def main(argv=None) -> int:
    parser = make_parser("classify_indexability.py", "Classify technical indexability.", EXAMPLES)
    parser.add_argument("--by-directory", action="store_true", help="count states per top-level directory")
    parser.add_argument("--expect-indexable", action="store_true", help="exit with code 1 if any URL is not indexable; for automated checks")
    add_source_args(parser)
    add_priority_args(parser)
    args = parser.parse_args(argv)
    setup_logging(args)
    source = load_source(args, need_response=False)
    if args.by_directory:
        rows = directory_summary(source.records)
    else:
        rows = [{"url": record["url"], "state": record["indexability"]["state"], "reasons": record["indexability"]["reasons"],
                 "conflicts": record["indexability"]["conflicts"], "warnings": record["indexability"]["warnings"], "status": record.get("status"),
                 "canonical": effective_canonical(record), "robots_txt": (record.get("robots") or {}).get("explanation")} for record in source.records]
        rows.sort(key=lambda row: (row["state"] == "indexable" and not row["warnings"], row["state"], row["url"]))
    report = source.report("classify_indexability", summary={"urls": len(source.records), **state_summary(source.records)}, rows=rows,
                           issues=rank_for(args, analyze_indexability(source.records)))
    report.limitations.append("'indexable' means technically eligible, not indexed. Use Search Console to see what Google indexed.")
    code = emit(report, args)
    wrong = [record["url"] for record in source.records if record["indexability"]["state"] != "indexable"]
    if args.expect_indexable and wrong:
        print(f"{len(wrong)} of {len(source.records)} URL(s) are not indexable, for example {wrong[0]}", file=sys.stderr)
        return EXIT_THRESHOLD
    return code


if __name__ == "__main__":
    run(main)
