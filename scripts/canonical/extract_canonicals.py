#!/usr/bin/env python3
"""List every canonical declaration, from HTML and from HTTP headers.

Shows where each tag sits, whether Google would accept it, and how it relates to the page:
self, a variant of the same address, another page or another host.
"""
from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

from tseo.canonical import canonical_rows  # noqa: E402
from tseo.common import emit, make_parser, run, setup_logging  # noqa: E402
from tseo.inputs import add_source_args, load_source  # noqa: E402

EXAMPLES = """  extract_canonicals.py --url https://example.com/page
  extract_canonicals.py --crawl crawl --out canonicals.csv
  extract_canonicals.py --html page.html --base-url https://example.com/page"""


def main(argv=None) -> int:
    parser = make_parser("extract_canonicals.py", "List canonical declarations.", EXAMPLES)
    add_source_args(parser)
    args = parser.parse_args(argv)
    setup_logging(args)
    source = load_source(args)
    rows = canonical_rows(source.records)
    report = source.report("extract_canonicals", summary={"pages": len({row["url"] for row in rows}), **Counter(row["relation"] for row in rows)}, rows=rows)
    report.limitations.append("Declared canonicals only. The canonical Google selected is visible in Search Console (URL Inspection).")
    return emit(report, args)


if __name__ == "__main__":
    run(main)
