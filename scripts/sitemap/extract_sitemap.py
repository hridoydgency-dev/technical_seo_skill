#!/usr/bin/env python3
"""List every URL in a site's XML sitemaps.

Finds sitemaps through robots.txt, then common file names, and follows sitemap indexes. Reads
XML, gzip, RSS, Atom and text sitemaps. A file that cannot be read is reported, never skipped
quietly.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

from tseo.common import Report, emit, make_parser, run, setup_logging  # noqa: E402
from tseo.inputs import add_sitemap_args, load_sitemaps  # noqa: E402

EXAMPLES = """  extract_sitemap.py --site https://example.com
  extract_sitemap.py --sitemap https://example.com/sitemap_index.xml --out urls.csv
  extract_sitemap.py --file sitemap.xml --base-url https://example.com/sitemap.xml"""


def main(argv=None) -> int:
    parser = make_parser("extract_sitemap.py", "List every URL in a site's XML sitemaps.", EXAMPLES)
    add_sitemap_args(parser)
    args = parser.parse_args(argv)
    setup_logging(args)
    collection, inputs, _ = load_sitemaps(args)
    rows = [{"url": entry.url, "lastmod": entry.lastmod, "sitemap": entry.sitemap, "hreflang": len(entry.hreflang), "images": entry.images,
             "videos": entry.videos} for entry in collection.entries]
    report = Report("extract_sitemap", inputs, {"sitemap_files": len(collection.files), "urls": len(rows), "unique_urls": len(collection.urls),
                                                "declared_in_robots_txt": collection.declared_in_robots or "none"}, rows=rows)
    for item in collection.files:
        if item.error:
            report.add_error(item.url, item.error)
    if collection.truncated:
        report.limitations.append(f"Stopped after {len(collection.files)} sitemap files. Raise --max-files to read the rest.")
    if not collection.files:
        report.limitations.append("No sitemap found in robots.txt or at common addresses. One may exist elsewhere: ask, or check Search Console.")
    return emit(report, args)


if __name__ == "__main__":
    run(main)
