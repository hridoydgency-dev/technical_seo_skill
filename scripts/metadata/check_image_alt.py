#!/usr/bin/env python3
"""Find images whose alternative text needs attention.

Reports images without an alt attribute, and linked images with an empty alt, which leave the
link without a name. An empty alt on a decorative image is correct and is not reported.
"""
from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

from tseo.common import emit, make_parser, run, setup_logging  # noqa: E402
from tseo.inputs import add_source_args, load_source  # noqa: E402
from tseo.issues import add_priority_args, rank_for  # noqa: E402
from tseo.metadata import analyze_images, image_rows  # noqa: E402
from tseo.records import html_pages  # noqa: E402

EXAMPLES = """  check_image_alt.py --url https://example.com
  check_image_alt.py --crawl crawl --out images.csv"""


def main(argv=None) -> int:
    parser = make_parser("check_image_alt.py", "Find images that need alternative text.", EXAMPLES)
    add_source_args(parser)
    add_priority_args(parser)
    args = parser.parse_args(argv)
    setup_logging(args)
    source = load_source(args)
    pages = html_pages(source.records)
    rows = image_rows(source.records)
    total = sum(len(record.get("images") or []) for record in pages)
    report = source.report("check_image_alt", summary={"pages": len(pages), "images": total, **Counter(row["problem"].split(" (")[0] for row in rows)}, rows=rows,
                           issues=rank_for(args, [issue for issue in analyze_images(source.records) if issue["code"] == "image_alt_missing"]))
    report.limitations.append("Whether an existing alt text describes the image well needs a person or a model that can see the image.")
    return emit(report, args)


if __name__ == "__main__":
    run(main)
