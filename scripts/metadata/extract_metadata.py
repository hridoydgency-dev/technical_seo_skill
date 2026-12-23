#!/usr/bin/env python3
"""Extract title, meta description and H1 from pages.

An inventory without judgement. find_missing.py and find_duplicates.py evaluate the same data.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

from tseo.common import emit, make_parser, run, setup_logging  # noqa: E402
from tseo.inputs import add_source_args, load_source  # noqa: E402
from tseo.metadata import metadata_rows  # noqa: E402

EXAMPLES = """  extract_metadata.py --url https://example.com
  extract_metadata.py --crawl crawl --out metadata.csv
  extract_metadata.py --crawl crawl --fields title,h1"""
FIELDS = {"title": ["title", "title_length"], "description": ["description", "description_length"], "h1": ["h1", "h1_count"]}


def main(argv=None) -> int:
    parser = make_parser("extract_metadata.py", "Extract titles, meta descriptions and H1 headings.", EXAMPLES)
    parser.add_argument("--fields", default="title,description,h1", metavar="LIST", help="comma-separated: title, description, h1 (default: all)")
    add_source_args(parser)
    args = parser.parse_args(argv)
    setup_logging(args)
    wanted = [name.strip() for name in args.fields.split(",") if name.strip()]
    unknown = [name for name in wanted if name not in FIELDS]
    if unknown or not wanted:
        parser.error(f"--fields accepts {', '.join(FIELDS)}; got {args.fields!r}")
    source = load_source(args)
    rows = metadata_rows(source.records)
    report = source.report("extract_metadata", summary={"pages": len(rows), **{f"with_{name}": sum(1 for row in rows if row[name]) for name in wanted}},
                           rows=rows, columns=["url", "state", *(column for name in wanted for column in FIELDS[name])])
    skipped = len(source.records) - len(rows)
    if skipped:
        report.limitations.append(f"{skipped} URL(s) are not HTML pages with status 200 and are left out.")
    return emit(report, args)


if __name__ == "__main__":
    run(main)
