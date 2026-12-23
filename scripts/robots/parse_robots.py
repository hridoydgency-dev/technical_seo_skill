#!/usr/bin/env python3
"""Parse robots.txt the way Google does and test URLs against it.

Uses longest-match precedence, wildcards, group merging and the documented size limit, which
Python's own robotparser does not. Also shows what search and AI crawlers may access, and
what a proposed file would change before anyone deploys it. Never edits robots.txt.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

from tseo.audit import robots_issues  # noqa: E402
from tseo.common import EXIT_THRESHOLD, InputError, Report, emit, make_parser, read_text_file, read_url_list, run, setup_logging  # noqa: E402
from tseo.inputs import normalize_all  # noqa: E402
from tseo.issues import add_priority_args, rank_for  # noqa: E402
from tseo.net import add_http_args, client_from_args  # noqa: E402
from tseo.robots import RobotsFile, RobotsState, access_matrix, load_robots  # noqa: E402

EXAMPLES = """  parse_robots.py --site https://example.com
  parse_robots.py --site https://example.com --test https://example.com/shop/?sort=price --agent Googlebot-Image
  parse_robots.py --site https://example.com --proposed new-robots.txt --test-file important-urls.txt
  parse_robots.py --site https://example.com --test-file key-pages.txt --expect-allowed
  parse_robots.py --file robots.txt --base-url https://example.com --test "/shop/?sort=price" --test /cart"""


def main(argv=None) -> int:
    parser = make_parser("parse_robots.py", "Parse robots.txt as Google does and test URLs.", EXAMPLES)
    parser.add_argument("--site", metavar="URL", help="read the live robots.txt of this protocol and host")
    parser.add_argument("--file", metavar="FILE", help="read a local file instead (needs --base-url)")
    parser.add_argument("--base-url", metavar="URL", help="site a local file belongs to")
    parser.add_argument("--proposed", metavar="FILE", help="compare with this new version and list URLs whose access changes")
    parser.add_argument("--test", action="append", default=[], metavar="URL", help="URL or path to test; repeatable")
    parser.add_argument("--test-file", metavar="FILE", help="URLs or paths to test, from a text or CSV file")
    parser.add_argument("--agent", action="append", metavar="TOKEN", help="crawler to test (default: Googlebot); repeatable")
    parser.add_argument("--expect-allowed", action="store_true", help="exit with code 1 if any tested URL is blocked, with --proposed by the new file; for automated checks")
    add_priority_args(parser)
    add_http_args(parser)
    args = parser.parse_args(argv)
    setup_logging(args)
    if bool(args.site) == bool(args.file):
        raise InputError("choose either --site or --file")
    if args.file and not args.base_url:
        raise InputError("--file needs --base-url, because robots.txt rules belong to one protocol and host")
    base = normalize_all([args.site or args.base_url], "--site" if args.site else "--base-url")[0]
    if args.site:
        state = load_robots(client_from_args(args, base), base)
    else:
        state = RobotsState(base.rstrip("/") + "/robots.txt", 200, RobotsFile(read_text_file(args.file)), "ok", "Read from a local file.")
    urls = normalize_all(args.test + (read_url_list(args.test_file) if args.test_file else []), "--test", base)
    agents = args.agent or ["Googlebot"]
    rows = access_matrix(state, urls or [base])
    if urls:
        rows = []
        proposed = RobotsState(state.url, 200, RobotsFile(read_text_file(args.proposed)), "ok", "proposed") if args.proposed else None
        for url in urls:
            for agent in agents:
                now = state.check(url, agent)
                row = {"url": url, "crawler": agent, "access": "allowed" if now.allowed else "blocked", "rule": now.explain()}
                if proposed:
                    later = proposed.check(url, agent)
                    row.update(proposed_access="allowed" if later.allowed else "blocked", proposed_rule=later.explain(),
                               change="none" if later.allowed == now.allowed else ("NEWLY BLOCKED" if now.allowed else "newly allowed"))
                rows.append(row)
        rows.sort(key=lambda row: {"NEWLY BLOCKED": 0, "newly allowed": 1}.get(row.get("change"), 2))
    elif args.proposed or args.expect_allowed:
        raise InputError(f"{'--proposed' if args.proposed else '--expect-allowed'} needs URLs to test: add --test or --test-file with the pages that matter")
    summary = {"robots_txt": state.url, "http_status": state.status, "availability": state.availability, "meaning": state.detail,
               "groups": list(state.robots.groups) or "none", "rules": sum(len(rules) for rules in state.robots.groups.values()),
               "sitemaps": [value for value, _ in state.robots.sitemaps] or "none declared",
               "notes": [f"line {item['line']}: {item['message']}" for item in state.robots.findings if item["severity"] in ("low", "info")] or "none"}
    if args.proposed:
        summary["access_changes"] = sum(1 for row in rows if row.get("change") != "none")
    report = Report("parse_robots", {"site": base, "file": args.file}, summary, rows, issues=rank_for(args, robots_issues(state, [], base)))
    if not urls:
        report.limitations.append("Crawler access was tested for the home page only. Add --test or --test-file for the pages that matter.")
    report.limitations.append("Robots.txt controls crawling, not indexing. It is also no access control: some fetchers ignore it.")
    code = emit(report, args)
    blocked = [row for row in rows if row.get("proposed_access" if args.proposed else "access") == "blocked"]
    if args.expect_allowed and blocked:
        print(f"{len(blocked)} of {len(rows)} test(s) are blocked, for example {blocked[0]['url']} for {blocked[0]['crawler']}", file=sys.stderr)
        return EXIT_THRESHOLD
    return code


if __name__ == "__main__":
    run(main)
