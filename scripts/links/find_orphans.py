#!/usr/bin/env python3
"""Find pages that exist in other sources but have no internal link in the crawl.

Compares the crawl with sitemaps, Search Console, analytics or log exports. Every result is a
candidate: a crawl that stopped early, or links added by JavaScript, make a well-linked page
look like an orphan.
"""
from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

from tseo.common import InputError, Report, emit, make_parser, read_url_list, run, setup_logging  # noqa: E402
from tseo.gsc import read_landing_pages  # noqa: E402
from tseo.inputs import completeness_notes, load_sitemaps, normalize_all, positive_int  # noqa: E402
from tseo.issues import add_priority_args, make_issue, rank_for  # noqa: E402
from tseo.links import orphan_candidates  # noqa: E402
from tseo.net import add_http_args  # noqa: E402
from tseo.records import read_meta, read_records  # noqa: E402
from tseo.urls import is_internal  # noqa: E402

EXAMPLES = """  find_orphans.py --crawl crawl --site https://example.com
  find_orphans.py --crawl crawl --known gsc=gsc-pages.csv --known backlinks=ahrefs.csv --landing-pages ga4.csv"""


def main(argv=None) -> int:
    parser = make_parser("find_orphans.py", "Find pages without internal links.", EXAMPLES)
    parser.add_argument("--crawl", required=True, metavar="PATH", help="crawl folder from crawl_site.py")
    parser.add_argument("--site", metavar="URL", help="read this site's XML sitemaps")
    parser.add_argument("--sitemap", action="append", metavar="URL", help="read this sitemap; repeatable")
    parser.add_argument("--max-files", type=positive_int, default=200, metavar="N", help="sitemap files to read at most (default: 200)")
    parser.add_argument("--known", action="append", default=[], metavar="NAME=FILE", help="URL list or CSV with a URL column; repeatable")
    parser.add_argument("--landing-pages", metavar="FILE", help="analytics landing page export (GA4 CSV with paths)")
    add_priority_args(parser)
    add_http_args(parser)
    args = parser.parse_args(argv)
    setup_logging(args)
    records, meta = read_records(args.crawl), read_meta(args.crawl)
    if any(record.get("imported") for record in records):
        raise InputError("orphan analysis needs link data, which a crawler CSV export does not hold. Use a crawl from crawl_site.py")
    home = meta.get("home_url") or records[0]["url"]
    hosts = set(meta.get("hosts") or [])
    known = {}
    for item in args.known:
        name, separator, path = item.partition("=")
        if not separator or not name or not path:
            raise InputError(f"--known expects NAME=FILE, got {item!r}")
        known[name] = set(normalize_all(read_url_list(path), path))
    if args.landing_pages:
        known["analytics"] = set(read_landing_pages(args.landing_pages, home))
    report_errors = []
    if args.site or args.sitemap:
        args.file = args.base_url = None
        collection, _, _ = load_sitemaps(args)
        known["sitemap"] = set(collection.urls)
        report_errors = [(item.url, item.error) for item in collection.files if item.error]
    if not known:
        # A crawl made with --sitemap or run_audit.py already knows which URLs came from sitemaps.
        known["sitemap"] = {record["url"] for record in records if "sitemap" in (record.get("sources") or [])}
        if not known["sitemap"]:
            raise InputError("nothing to compare with. Add --site, --sitemap, --known or --landing-pages")
    # Another host in an export (a subdomain, a payment provider) says nothing about this site's links.
    outside = {url for urls in known.values() for url in urls if hosts and not is_internal(url, hosts)}
    known = {name: urls - outside for name, urls in known.items()}
    rows = orphan_candidates(records, known, home)
    strong = [row for row in rows if row["indexability"] in ("indexable", "unknown")]
    total = len(set().union(*known.values()))
    issues = [make_issue("orphan_candidate", [row["url"] for row in strong], total=total, source="crawl and " + ", ".join(known), evidence=[
        {"url": row["url"], "observed": f"known from {', '.join(row['known_from'])}, no internal link found", "expected": "at least one crawlable internal link"}
        for row in strong])] if strong else []
    report = Report("find_orphans", {"crawl": args.crawl, "sources": list(known)}, {
        "urls_compared": total, "orphan_candidates": len(rows), **{f"state_{state}": count for state, count in Counter(row["indexability"] for row in rows).items()}},
        rows, issues=rank_for(args, issues), limitations=completeness_notes(records, meta))
    for url, message in report_errors:
        report.add_error(url, message)
    if outside:
        report.limitations.append(f"{len(outside)} URL(s) on other hosts were ignored.")
    if any(row["indexability"] == "unknown" for row in rows):
        report.limitations.append("Candidates marked unknown were not crawled. Check them with check_status.py before acting.")
    return emit(report, args)


if __name__ == "__main__":
    run(main)
