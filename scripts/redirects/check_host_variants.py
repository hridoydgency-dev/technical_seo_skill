#!/usr/bin/env python3
"""Check that a site answers at one address and that missing pages return an error.

Tests http and https, with and without www, a trailing slash and letter case on one sample
page, and a random URL that cannot exist. About ten requests.
"""
from __future__ import annotations

import sys
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

from tseo.common import Report, emit, make_parser, run, setup_logging  # noqa: E402
from tseo.inputs import normalize_all  # noqa: E402
from tseo.issues import add_priority_args, rank_for  # noqa: E402
from tseo.net import add_http_args, client_from_args  # noqa: E402
from tseo.redirects import check_variants  # noqa: E402

EXAMPLES = """  check_host_variants.py --site https://example.com
  check_host_variants.py --site https://example.com --sample https://example.com/services/plumbing"""


def main(argv=None) -> int:
    parser = make_parser("check_host_variants.py", "Check host, protocol, slash and case variants, and 404 handling.", EXAMPLES)
    parser.add_argument("--site", required=True, metavar="URL", help="home page")
    parser.add_argument("--sample", metavar="URL", help="an existing inner page, for the slash and letter case tests")
    add_priority_args(parser)
    add_http_args(parser)
    args = parser.parse_args(argv)
    setup_logging(args)
    site = normalize_all([args.site], "--site")[0]
    sample = urlsplit(normalize_all([args.sample], "--sample")[0]).path if args.sample else None
    rows, issues, _ = check_variants(client_from_args(args, site), site, sample)
    report = Report("check_host_variants", {"site": site, "sample": args.sample}, {"checks": len(rows), "failed": sum(1 for row in rows if not row["ok"])}, rows,
                    ["check", "url", "ok", "statuses", "final_url", "note", "error"], rank_for(args, issues))
    if not args.sample:
        report.limitations.append("Slash and letter case were not tested. Add --sample with an existing inner page.")
    return emit(report, args)


if __name__ == "__main__":
    run(main)
