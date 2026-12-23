#!/usr/bin/env python3
"""Extract and validate hreflang from HTML, HTTP headers and sitemaps.

Checks codes, URLs, placement, self references, return links, conflicts, targets that cannot
be indexed and canonicals that contradict the annotations. Return links can only be verified
for pages in the input; --fetch-targets requests the missing ones. With --sitemap alone, the
annotations of the sitemap are checked, and --fetch-targets requests the pages it lists.
"""
from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

from tseo.common import emit, make_parser, run, setup_logging  # noqa: E402
from tseo.crawler import fetch_records  # noqa: E402
from tseo.hreflang import analyze_hreflang, intent_notes  # noqa: E402
from tseo.inputs import Source, add_source_args, load_source, normalize_all, spread  # noqa: E402
from tseo.issues import add_priority_args, issue_rows, rank_for  # noqa: E402
from tseo.net import client_from_args  # noqa: E402
from tseo.sitemaps import collect_sitemaps  # noqa: E402

EXAMPLES = """  check_hreflang.py --url https://example.com/en/ --fetch-targets 20
  check_hreflang.py --crawl crawl --sitemap https://example.com/sitemap.xml
  check_hreflang.py --sitemap https://example.com/sitemap.xml --fetch-targets 100
  check_hreflang.py --crawl crawl --list --out hreflang.csv"""


def main(argv=None) -> int:
    parser = make_parser("check_hreflang.py", "Extract and validate hreflang annotations.", EXAMPLES)
    parser.add_argument("--fetch-targets", type=int, default=0, metavar="N", help="request up to N annotated pages missing from the input")
    parser.add_argument("--sitemap", action="append", metavar="URL", help="read hreflang from this sitemap, alone or in addition to the pages; repeatable")
    parser.add_argument("--list", action="store_true", help="output every annotation instead of the problems")
    add_source_args(parser)
    add_priority_args(parser)
    args = parser.parse_args(argv)
    setup_logging(args)
    only_sitemap = bool(args.sitemap) and not (args.crawl or args.url or args.url_file or args.html)
    source = Source([], inputs={"sitemap": args.sitemap}) if only_sitemap else load_source(args)
    records, entries, broken = source.records, [], []
    if args.sitemap or args.fetch_targets:
        client = client_from_args(args, args.sitemap[0] if only_sitemap else source.home)
        if args.sitemap:
            collection = collect_sitemaps(client, normalize_all(args.sitemap, "--sitemap"))
            entries, broken = collection.entries, [(item.url, item.error) for item in collection.files if item.error]
    annotations, issues, unchecked = analyze_hreflang(records, entries)
    # Pages known only from the sitemap have annotations, but nobody has seen their status or canonical yet.
    seen = {record["url"] for record in records}
    unseen = list(dict.fromkeys([*unchecked, *(entry.url for entry in entries if entry.hreflang and entry.url not in seen)]))
    if unseen and args.fetch_targets:
        records = records + fetch_records(client, spread(unseen, args.fetch_targets), concurrency=args.concurrency)
        annotations, issues, unchecked = analyze_hreflang(records, entries)
    report = source.report("check_hreflang", summary={"pages_with_hreflang": len({row["url"] for row in annotations}), "annotations": len(annotations),
                                                       "targets_not_checked": len(unchecked), **Counter(row["hreflang"].lower() for row in annotations)},
                           rows=annotations if args.list else issue_rows(issues), issues=rank_for(args, issues))
    for url, message in broken:
        report.add_error(url, message)
    if not annotations:
        report.limitations.append("The sitemap contains no hreflang." if only_sitemap else "No hreflang found in the HTML or headers. It may be in a sitemap: add --sitemap.")
    elif unseen and not args.fetch_targets:
        report.limitations.append(f"Status and canonical of {len(unseen)} annotated page(s) are unknown. Add --fetch-targets N to request them.")
    report.limitations += [f"Check what was meant: {note}." for note in intent_notes(annotations)]
    if unchecked:
        report.limitations.append(f"{len(unchecked)} alternate(s) are not in the input, so return links are unknown, for example {unchecked[0]}. Add --fetch-targets N.")
    return emit(report, args)


if __name__ == "__main__":
    run(main)
