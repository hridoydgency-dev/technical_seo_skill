#!/usr/bin/env python3
"""Request one page with several user agents and report differences.

Finds device redirects, bot walls and content that changes by user agent. A request that
only claims to be Googlebot comes from the wrong network, and many firewalls block exactly
that. A refusal here is therefore no proof that the real Googlebot is refused.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

from tseo.common import Report, ToolError, emit, make_parser, run, setup_logging  # noqa: E402
from tseo.crawler import fetch_records  # noqa: E402
from tseo.inputs import normalize_all  # noqa: E402
from tseo.issues import add_priority_args, rank_for  # noqa: E402
from tseo.net import USER_AGENT_PRESETS, add_http_args, client_from_args  # noqa: E402
from tseo.render import compare_agents  # noqa: E402

EXAMPLES = """  compare_user_agents.py --url https://example.com
  compare_user_agents.py --url https://example.com --agent browser-desktop --agent googlebot-smartphone"""
BASELINE = "browser-mobile"


def main(argv=None) -> int:
    parser = make_parser("compare_user_agents.py", "Compare responses to different user agents.", EXAMPLES)
    parser.add_argument("--url", required=True, metavar="URL", help="page to request")
    parser.add_argument("--agent", action="append", choices=sorted(USER_AGENT_PRESETS), help="user agent to compare with a phone browser; repeatable (default: all)")
    add_priority_args(parser)
    add_http_args(parser)
    args = parser.parse_args(argv)
    setup_logging(args)
    url = normalize_all([args.url], "--url")[0]
    names = [BASELINE, *(name for name in (args.agent or USER_AGENT_PRESETS) if name != BASELINE)]
    records = {}
    for name in names:
        options = argparse.Namespace(**{**vars(args), "user_agent": name})
        records[name] = fetch_records(client_from_args(options, url), [url], check_robots=False)[0]
    if records[BASELINE].get("error"):
        raise ToolError(f"the page could not be requested: {records[BASELINE]['error']['message']}")
    rows, issues = compare_agents(records, BASELINE)
    report = Report("compare_user_agents", {"url": url}, {"user_agents": len(rows), "different": sum(1 for row in rows if row["differences"] not in ([], ["(baseline)"]))},
                    rows, issues=rank_for(args, issues))
    report.limitations.append("Sent from this computer. A block of the pretend Googlebot may be correct bot protection: check the real one in URL Inspection or in verified log entries.")
    return emit(report, args)


if __name__ == "__main__":
    run(main)
