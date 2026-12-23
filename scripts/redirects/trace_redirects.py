#!/usr/bin/env python3
"""Trace redirects hop by hop: chains, loops, temporary redirects and dead ends.

Requests each URL live and follows every hop itself, so loops are detected instead of failing.
With --compare-agents it repeats the trace with a second user agent, which shows redirects
that depend on the device or on the crawler.
"""
from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

from tseo.common import InputError, Report, emit, make_parser, positive_int, read_url_list, run, setup_logging  # noqa: E402
from tseo.inputs import normalize_all  # noqa: E402
from tseo.issues import add_priority_args, rank_for  # noqa: E402
from tseo.net import USER_AGENT_PRESETS, add_http_args, client_from_args  # noqa: E402
from tseo.redirects import trace_issues, trace_many, trace_row  # noqa: E402

EXAMPLES = """  trace_redirects.py --url http://example.com/old
  trace_redirects.py --url-file old-urls.txt --out traces.csv
  trace_redirects.py --url https://example.com --compare-agents browser-mobile"""


def main(argv=None) -> int:
    parser = make_parser("trace_redirects.py", "Trace redirect chains and loops.", EXAMPLES)
    parser.add_argument("--url", action="append", default=[], metavar="URL", help="URL to trace; repeatable")
    parser.add_argument("--url-file", metavar="FILE", help="URLs from a text or CSV file")
    parser.add_argument("--max-hops", type=positive_int, default=10, metavar="N", help="hops to follow (default: 10, like Googlebot)")
    parser.add_argument("--compare-agents", choices=sorted(USER_AGENT_PRESETS), help="repeat with this user agent and report differences")
    add_priority_args(parser)
    add_http_args(parser)
    args = parser.parse_args(argv)
    setup_logging(args)
    urls = normalize_all(args.url + (read_url_list(args.url_file) if args.url_file else []), "--url")
    if not urls:
        raise InputError("give at least one --url or a --url-file")
    results = trace_many(client_from_args(args, urls[0]), urls, args.concurrency, args.max_hops)
    rows = [trace_row(result) for result in results]
    summary = {"urls": len(rows), **Counter(row["verdict"] for row in rows)}
    columns = ["url", "verdict", "hops", "statuses", "final_url", "error"]
    agents = {"user_agent": args.user_agent}
    if args.compare_agents:
        agents["compared_with"] = args.user_agent = args.compare_agents
        for row, other in zip(rows, trace_many(client_from_args(args, urls[0]), urls, args.concurrency, args.max_hops)):
            second = trace_row(other)
            row["other_final_url"], row["other_statuses"] = second["final_url"], second["statuses"]
            row["differs"] = (row["final_url"], row["statuses"]) != (second["final_url"], second["statuses"])
        summary["differ_by_user_agent"] = sum(1 for row in rows if row["differs"])
        columns += ["differs", "other_final_url", "other_statuses"]
    report = Report("trace_redirects", {"urls": len(urls), **agents}, summary, rows, columns, rank_for(args, trace_issues(results)))
    for row in rows:
        if row["verdict"] == "request failed":
            report.add_error(row["url"], row["error"])
    report.limitations.append("Traced from this computer without cookies. Redirects by country, login or cookie may differ for visitors and for Googlebot.")
    return emit(report, args)


if __name__ == "__main__":
    run(main)
