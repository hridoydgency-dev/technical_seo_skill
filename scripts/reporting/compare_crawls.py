#!/usr/bin/env python3
"""Compare two crawls: regressions, fixes and neutral changes per URL.

For monitoring, use the same crawl settings both times. For a migration, pass the redirect
map so that each old URL is compared with its new address. If the crawls have different
hosts, for example live and staging, the other URLs are paired by path. --fail-on turns the
comparison into an automated check for deployments.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

from tseo.common import InputError, Report, emit, make_parser, run, setup_logging  # noqa: E402
from tseo.compare import compare_crawls, main_origin  # noqa: E402
from tseo.inputs import completeness_notes  # noqa: E402
from tseo.issues import add_priority_args, rank_for  # noqa: E402
from tseo.records import read_meta, read_records  # noqa: E402
from tseo.redirects import read_redirect_map  # noqa: E402

EXAMPLES = """  compare_crawls.py --before crawl-november --after crawl-december --out changes.csv
  compare_crawls.py --before old-site --after new-site --map redirect-map.csv
  compare_crawls.py --before live --after staging --fail-on high"""


def main(argv=None) -> int:
    parser = make_parser("compare_crawls.py", "Compare two crawls and report regressions.", EXAMPLES)
    parser.add_argument("--before", required=True, metavar="PATH", help="earlier crawl folder")
    parser.add_argument("--after", required=True, metavar="PATH", help="later crawl folder")
    parser.add_argument("--map", metavar="FILE", help="redirect map (old_url, new_url) for migrations")
    parser.add_argument("--changes", choices=("all", "regression", "improvement", "changed", "added"), default="all", help="rows to output (default: all)")
    add_priority_args(parser)
    args = parser.parse_args(argv)
    setup_logging(args)
    before, after = read_records(args.before), read_records(args.after)
    before_meta, after_meta = read_meta(args.before), read_meta(args.after)
    mapping = {}
    if args.map:
        entries = read_redirect_map(args.map)
        bad = [entry for entry in entries if entry["error"]]
        if bad:
            raise InputError(f"{args.map} line {bad[0]['line']}: {bad[0]['error']}")
        mapping = {entry["old"]: entry["new"] for entry in entries if entry["new"]}
    origins = main_origin(before, before_meta), main_origin(after, after_meta)
    rows, issues, summary = compare_crawls(before, after, mapping=mapping, after_complete=after_meta.get("complete", True), origins=origins)
    if args.changes != "all":
        rows = [row for row in rows if row["change"] == args.changes]
    report = Report("compare_crawls", {"before": args.before, "after": args.after, "map": args.map}, summary, rows,
                    ["url", "field", "before", "after", "change"], rank_for(args, issues),
                    limitations=[f"Later crawl: {note}" for note in completeness_notes(after, after_meta)])
    settings = ("max_pages", "max_depth", "max_per_pattern", "include", "exclude", "ignore_robots", "user_agent", "include_subdomains")
    first, second = before_meta.get("config") or {}, after_meta.get("config") or {}
    different = [name for name in settings if first and second and first.get(name) != second.get(name)]
    if different:
        report.limitations.append(f"The crawls used different settings ({', '.join(different)}), so some differences come from the crawl, not the site.")
    if origins[0] != origins[1]:
        report.limitations.append(f"The crawls cover different addresses ({origins[0]} and {origins[1]}). " + ("URLs that the map does not name" if mapping else "URLs") + " were paired by path.")
    if not summary["pairs_compared"]:
        report.limitations.append("No URL of the first crawl has a partner in the second. If addresses changed, pass --map with the redirect map.")
    return emit(report, args)


if __name__ == "__main__":
    run(main)
