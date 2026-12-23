#!/usr/bin/env python3
"""Crawl a website and save one record per URL for the analysis scripts.

The crawl is read-only: it sends GET requests, obeys robots.txt, keeps a minimum gap between
requests and stops by itself when the site refuses or times out several times in a row. It
reads raw HTML and does not run JavaScript.

Writes to --out-dir:
  pages.jsonl   one page record per URL (fields: docs/SCRIPTS.md)
  crawl.json    settings, limits reached, skipped URLs and robots.txt state
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

from tseo.common import Report, ToolError, emit, make_parser, run, setup_logging, write_json  # noqa: E402
from tseo.crawler import Crawler  # noqa: E402
from tseo.inputs import add_crawl_args, completeness_notes, config_from_args, normalize_all, prepare_out_dir  # noqa: E402
from tseo.net import add_http_args, client_from_args  # noqa: E402
from tseo.records import write_records  # noqa: E402
from tseo.robots import load_robots  # noqa: E402
from tseo.sitemaps import discover_sitemaps  # noqa: E402
from tseo.statuses import indexable_share, state_summary, status_rows  # noqa: E402

EXAMPLES = """  crawl_site.py --url https://example.com --out-dir crawl-2026-12
  crawl_site.py --url https://example.com --out-dir crawl --max-pages 1000 --sitemap --exclude /blog/
  crawl_site.py --url https://staging.example.com --out-dir staging --basic-auth-env STAGING_LOGIN"""


def main(argv=None) -> int:
    parser = make_parser("crawl_site.py", "Crawl a website and save page records for the analysis scripts.", EXAMPLES)
    parser.add_argument("--url", required=True, help="start URL, usually the home page")
    parser.add_argument("--out-dir", required=True, metavar="DIR", help="folder for pages.jsonl and crawl.json")
    parser.add_argument("--force", action="store_true", help="replace an earlier crawl in --out-dir")
    parser.add_argument("--sitemap", action="store_true", help="also visit URLs from the site's XML sitemaps")
    parser.add_argument("--gzip", action="store_true", help="write pages.jsonl.gz")
    add_crawl_args(parser)
    add_http_args(parser)
    args = parser.parse_args(argv)
    setup_logging(args)
    start = normalize_all([args.url], "--url")[0]
    folder = prepare_out_dir(args.out_dir, args.force)
    client = client_from_args(args, start)
    seeds = []
    if args.sitemap:
        home = client.fetch_follow(start)
        if home.status is None:
            raise ToolError(f"cannot reach {start}: {home.error}")
        seeds = discover_sitemaps(client, home.url, load_robots(client, home.url)).urls
    result = Crawler(client, config_from_args(args), progress=_progress if args.verbose else None).crawl(start, seeds)
    pages = folder / ("pages.jsonl.gz" if args.gzip else "pages.jsonl")
    write_records(pages, result.records)
    write_json(folder / "crawl.json", result.meta)
    indexable, html = indexable_share(result.records)
    report = Report("crawl_site", {"url": start}, {
        "home": result.meta["home_url"], "urls": len(result.records), "complete": result.meta["complete"], "html_pages": html, "indexable_pages": indexable,
        **{f"state_{name}": count for name, count in state_summary(result.records).items()}, "seconds": result.meta["duration_seconds"], "saved_to": str(pages)},
        rows=status_rows(result.records), columns=["url", "status", "result", "redirect_to", "elapsed_ms", "inlinks", "error"],
        limitations=completeness_notes(result.records, result.meta))
    if result.meta["skipped"]:
        report.limitations.append("Not requested on purpose: " + ", ".join(f"{reason} ({count})" for reason, count in result.meta["skipped"].items()) + ".")
    return emit(report, args)


def _progress(done: int, waiting: int) -> None:
    if done % 25 == 0:
        print(f"{done} crawled, {waiting} queued", file=sys.stderr)


if __name__ == "__main__":
    run(main)
