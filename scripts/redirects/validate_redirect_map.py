#!/usr/bin/env python3
"""Validate a migration redirect map, before launch on paper and after launch for real.

The map is a CSV with old_url and new_url. An empty new_url means the page should return 404
or 410. With --offline only the map itself is checked: duplicates, chains, loops, self
redirects and inner pages sent to the home page. Otherwise every old URL is requested and must
reach its target in one permanent redirect, and the target must be indexable.
"""
from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

from tseo.common import InputError, Report, emit, make_parser, run, setup_logging  # noqa: E402
from tseo.inputs import normalize_all  # noqa: E402
from tseo.issues import add_priority_args, rank_for  # noqa: E402
from tseo.net import add_http_args, client_from_args  # noqa: E402
from tseo.redirects import check_map, map_problems, read_redirect_map  # noqa: E402

EXAMPLES = """  validate_redirect_map.py --map redirect-map.csv --offline
  validate_redirect_map.py --map redirect-map.csv --out results.csv --fail-on high
  validate_redirect_map.py --map redirect-map.csv --staging-host https://staging.example.com"""


def main(argv=None) -> int:
    parser = make_parser("validate_redirect_map.py", "Validate a redirect map (CSV with old_url and new_url).", EXAMPLES)
    parser.add_argument("--map", required=True, metavar="FILE", help="CSV with old_url and new_url")
    parser.add_argument("--offline", action="store_true", help="check the map only, send no requests")
    parser.add_argument("--staging-host", metavar="HOST", help="test the rules on this host before launch, for example staging.example.com: replaces the host of old and new URLs")
    add_priority_args(parser)
    add_http_args(parser)
    args = parser.parse_args(argv)
    setup_logging(args)
    entries = read_redirect_map(args.map)
    limitations = []
    if args.offline:
        problems = map_problems(entries)
        rows = [{"line": entry["line"], "old_url": entry["old"], "new_url": entry["new"], "result": "problem" if problems[entry["line"]] else "ok",
                 "notes": problems[entry["line"]]} for entry in entries]
        issues = []
        limitations.append("Only the map was checked. Run again without --offline once the rules are active.")
    else:
        if args.staging_host:
            staging = args.staging_host if "://" in args.staging_host else f"https://{args.staging_host}"
            entries = [_on_staging(entry, normalize_all([staging], "--staging-host")[0]) for entry in entries]
            limitations.append("Tested on the staging host. Rules at the CDN or for the old domain must be tested again after launch.")
        first = next((entry["old"] for entry in entries if not entry["error"]), None)
        if first is None:
            raise InputError(f"{args.map} has no usable rows")
        rows, issues = check_map(client_from_args(args, first), entries, args.concurrency)
    rows.sort(key=lambda row: (row["result"] == "ok" and not row["notes"], row["line"]))
    report = Report("validate_redirect_map", {"map": args.map}, {"entries": len(rows), **Counter(row["result"] for row in rows)}, rows,
                    ["line", "old_url", "new_url", "result", "notes"] + ([] if args.offline else ["statuses", "final_url"]), rank_for(args, issues),
                    limitations=limitations)
    return emit(report, args)


def _on_staging(entry, host):
    """Move old and new URL to the staging host, keeping path and query."""
    base = "{0.scheme}://{0.netloc}".format(urlsplit(host))

    def move(url):
        parts = urlsplit(url)
        return base + (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
    if entry["error"]:
        return entry
    return {**entry, "old": move(entry["old"]), "new": move(entry["new"]) if entry["new"] else None}


if __name__ == "__main__":
    run(main)
