#!/usr/bin/env python3
"""Generate a Markdown report from a findings file.

Types: executive, detailed, developer, validation and monthly. The last two compare two
findings files. The validation report calls an issue passed only if its URLs were visited
again. A file with an unsupported claim (a verified issue without evidence, a
confirmed cause without proof) is refused, so a report cannot state more than the data shows.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

from tseo import reporting  # noqa: E402
from tseo.common import PRIORITY_ORDER, InputError, make_parser, read_csv_rows, run, setup_logging, write_text  # noqa: E402
from tseo.records import read_records  # noqa: E402

EXAMPLES = """  generate_report.py --findings audit/findings.json --type executive --out summary.md
  generate_report.py --findings audit/findings.json --type developer --min-priority high --out tickets.md
  generate_report.py --findings after/findings.json --previous before/findings.json --type validation --changes changes.csv
  generate_report.py --findings december.json --previous november.json --type monthly --changes changes.csv --performance-table cwv.csv"""


def main(argv=None) -> int:
    parser = make_parser("generate_report.py", "Generate a report from findings.", EXAMPLES)
    parser.add_argument("--findings", required=True, metavar="FILE", help="findings.json, for comparisons the later one")
    parser.add_argument("--type", required=True, choices=("executive", "detailed", "developer", "validation", "monthly"), help="report type")
    parser.add_argument("--previous", metavar="FILE", help="earlier findings.json (validation and monthly)")
    parser.add_argument("--changes", metavar="FILE", help="CSV from compare_crawls.py, for the validation and monthly reports")
    parser.add_argument("--crawl", metavar="PATH", help="later crawl, for the validation report (default: the crawl in the folder of --findings)")
    parser.add_argument("--performance-table", metavar="FILE", help="CSV with performance figures, for the monthly report")
    parser.add_argument("--min-priority", choices=PRIORITY_ORDER, default="low", help="lowest priority in the developer report (default: low)")
    args = parser.parse_args(argv)
    setup_logging(args)
    findings = reporting.load_findings(args.findings)
    if args.type in ("validation", "monthly"):
        if not args.previous:
            raise InputError(f"a {args.type} report compares two findings files: add --previous")
        previous = reporting.load_findings(args.previous)
        changes = read_csv_rows(args.changes) if args.changes else None
        if args.type == "validation":
            folder = Path(args.findings).parent
            crawl = args.crawl or (folder if (folder / "crawl.json").is_file() else None)
            visited = {record["url"] for record in read_records(str(crawl))} if crawl else None
            text = reporting.validation(previous, findings, changes, visited)
        else:
            text = reporting.monthly(previous, findings, read_csv_rows(args.performance_table) if args.performance_table else None, changes)
    elif args.type == "developer":
        text = reporting.developer(findings, args.min_priority)
    else:
        text = (reporting.executive if args.type == "executive" else reporting.detailed)(findings)
    if args.out:
        write_text(Path(args.out), text)
        print(f"Wrote the {args.type} report to {args.out} ({len(findings['issues'])} issues in the findings file)")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    run(main)
