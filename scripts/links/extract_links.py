#!/usr/bin/env python3
"""Extract links, or summarise how well each page is linked internally.

Default: one row per internal link with anchor text and page region. With --summary: inlinks,
click depth and a relative link score per page. The score resembles PageRank on the crawled
pages; it compares pages within one crawl and is not a Google metric.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

from tseo.common import emit, make_parser, run, setup_logging  # noqa: E402
from tseo.inputs import add_source_args, load_source  # noqa: E402
from tseo.links import internal_edges, link_rows, link_scores, uncrawlable_links  # noqa: E402

EXAMPLES = """  extract_links.py --url https://example.com
  extract_links.py --crawl crawl --out links.csv
  extract_links.py --crawl crawl --summary
  extract_links.py --crawl crawl --to https://example.com/important-page"""


def main(argv=None) -> int:
    parser = make_parser("extract_links.py", "Extract internal links or summarise internal linking.", EXAMPLES)
    parser.add_argument("--summary", action="store_true", help="one row per page: inlinks, depth, relative link score")
    parser.add_argument("--external", action="store_true", help="list links to other sites instead")
    parser.add_argument("--uncrawlable", action="store_true", help="list elements that look like links but give crawlers no URL")
    parser.add_argument("--to", metavar="URL", help="only links to this URL")
    add_source_args(parser)
    args = parser.parse_args(argv)
    setup_logging(args)
    source = load_source(args)
    if args.summary:
        scores, edges = link_scores(source.records), internal_edges(source.records)
        rows = [{"url": record["url"], "state": record["indexability"]["state"], "inlinks": record.get("inlinks"), "depth": record.get("depth"),
                 "outlinks": len(edges.get(record["url"], [])), "link_score": scores.get(record["url"])} for record in source.records]
        rows.sort(key=lambda row: -(row["link_score"] or 0))
    elif args.uncrawlable:
        rows = uncrawlable_links(source.records)
    else:
        rows = link_rows(source.records, internal=not args.external)
        if args.to:
            rows = [row for row in rows if row["target"] == args.to]
    report = source.report("extract_links", summary={"pages": len(source.records), "rows": len(rows)}, rows=rows)
    if any(record.get("imported") for record in source.records):
        report.limitations.append("Links are not part of a crawler's Internal export. Crawl with crawl_site.py to analyse them.")
    return emit(report, args)


if __name__ == "__main__":
    run(main)
