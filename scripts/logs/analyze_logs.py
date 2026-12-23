#!/usr/bin/env python3
"""Analyse access logs: which crawlers came, what they requested and what they got.

Reads combined, common, W3C (IIS, CloudFront) and JSON Lines logs, plain or gzipped. A user
agent is only a claim, so requests are verified against published IP ranges (--fetch-ranges,
--ranges) or by reverse and forward DNS (--dns). Without one of these, Googlebot results are
labelled potential.
"""
from __future__ import annotations

import glob
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

from tseo.common import InputError, Report, ToolError, emit, make_parser, read_url_list, run, setup_logging  # noqa: E402
from tseo.inputs import normalize_all  # noqa: E402
from tseo.issues import add_priority_args, rank_for  # noqa: E402
from tseo.logs import LogReader, add_verification_args, analyze_googlebot, analyze_hits, bot_rows, make_verifier  # noqa: E402
from tseo.records import index_by_url, read_records  # noqa: E402

EXAMPLES = """  analyze_logs.py access.log access.log.1.gz --site https://example.com --fetch-ranges
  analyze_logs.py logs/*.gz --site https://example.com --dns --urls important.txt --crawl crawl
  analyze_logs.py access.log --site https://example.com --view directories"""
VIEWS = ("crawlers", "urls", "directories", "days", "errors", "kinds")


def main(argv=None) -> int:
    parser = make_parser("analyze_logs.py", "Analyse crawler activity in access logs.", EXAMPLES)
    parser.add_argument("logs", nargs="+", metavar="LOG", help="log files; .gz is supported")
    parser.add_argument("--site", required=True, metavar="URL", help="site the logs belong to, to build full URLs")
    parser.add_argument("--host", metavar="NAME", help="only requests for this host, when logs mix several sites")
    parser.add_argument("--view", choices=VIEWS, default="crawlers", help="table to print (default: crawlers); the others show Googlebot only")
    parser.add_argument("--urls", metavar="FILE", help="important URLs that Googlebot should visit (default: the pages from --important)")
    parser.add_argument("--crawl", metavar="PATH", help="crawl folder, to add state, inlinks and depth to --urls")
    add_verification_args(parser)
    add_priority_args(parser)
    args = parser.parse_args(argv)
    setup_logging(args)
    site = normalize_all([args.site], "--site")[0]
    reader, verifier = LogReader(), make_verifier(args)
    # Windows shells hand wildcards over unexpanded. A name without one stays, so a missing file is reported.
    files = [path for name in args.logs for path in (sorted(glob.glob(name)) if glob.has_magic(name) and not Path(name).exists() else [name])]
    if not files:
        raise InputError(f"no log files match {' '.join(args.logs)}")
    wanted = (hit for hit in reader.read(files) if not args.host or (hit.host or "").split(":")[0].lower() == args.host.lower())
    stats, period = analyze_hits(wanted, verifier)
    if not reader.parsed:
        examples = "; ".join(reader.unparsed_examples[:2])
        raise ToolError(f"none of the {reader.lines} line(s) could be read. Supported: combined, common, W3C and JSON Lines. First lines: {examples}")
    listed = args.urls or args.important
    important = normalize_all(read_url_list(listed), listed) if listed else []
    crawled = index_by_url(read_records(args.crawl)) if args.crawl else None
    coverage, issues, notes = analyze_googlebot(stats, important=important, site=site, crawled=crawled)
    google = [item for name, item in stats.items() if name in ("Googlebot smartphone", "Googlebot desktop")]
    rows = bot_rows(stats) if args.view == "crawlers" else _view(args.view, google)
    if important and args.view == "crawlers":
        rows = coverage
    report = Report("analyze_logs", {"files": files, "site": site}, {
        "requests": period["requests"], "lines_not_understood": reader.lines - reader.parsed, "from": period["first_request"], "to": period["last_request"],
        "crawlers": len(stats), "googlebot_requests": sum(item.hits for item in google), "googlebot_verified": sum(item.verification["verified"] for item in google)},
        rows, issues=rank_for(args, issues), limitations=verifier.notes + notes)
    if reader.lines > reader.parsed:
        report.add_error("log format", f"{reader.lines - reader.parsed} of {reader.lines} lines were not understood, for example: {reader.unparsed_examples[0]}")
    if args.host and not period["requests"]:
        report.add_error("--host", f"no request names the host {args.host}; the log format may not record it")
    report.limitations.append("Logs show requests that reached this server. Requests answered by a CDN cache are missing unless the logs come from the CDN.")
    return emit(report, args)


def _view(name, items):
    """Aggregate Googlebot smartphone and desktop for one table."""
    attribute = {"urls": "paths", "directories": "directories", "days": "days", "errors": "errors", "kinds": "kinds"}[name]
    total = {}
    for item in items:
        for key, count in getattr(item, attribute).items():
            total[key] = total.get(key, 0) + count
    everything = sum(total.values()) or 1
    ordered = sorted(total.items()) if name == "days" else sorted(total.items(), key=lambda pair: (-pair[1], str(pair[0])))
    if name == "errors":
        return [{"path": path, "status": status, "requests": count} for (path, status), count in ordered]
    label = {"urls": "path", "directories": "directory", "days": "day", "kinds": "kind"}[name]
    return [{label: key, "requests": count, "share": f"{count / everything:.1%}"} for key, count in ordered]


if __name__ == "__main__":
    run(main)
