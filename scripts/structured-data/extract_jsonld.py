#!/usr/bin/env python3
"""Extract JSON-LD from pages: every object with its type, path and content.

Broken blocks are listed as errors with the likely mistake. Microdata and RDFa are counted
but not extracted.
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

from tseo.common import emit, make_parser, run, setup_logging  # noqa: E402
from tseo.inputs import add_source_args, load_source  # noqa: E402
from tseo.records import html_pages  # noqa: E402
from tseo.structured_data import is_top_level, parse_page  # noqa: E402

EXAMPLES = """  extract_jsonld.py --url https://example.com/product
  extract_jsonld.py --crawl crawl --type Product --out products.json
  extract_jsonld.py --html page.html --base-url https://example.com/product --all"""


def main(argv=None) -> int:
    parser = make_parser("extract_jsonld.py", "Extract JSON-LD structured data.", EXAMPLES)
    parser.add_argument("--type", action="append", metavar="NAME", help="only objects of this type; repeatable")
    parser.add_argument("--all", action="store_true", help="include nested objects, not only top-level ones")
    add_source_args(parser)
    args = parser.parse_args(argv)
    setup_logging(args)
    source = load_source(args)
    pages, rows, types, other = html_pages(source.records), [], Counter(), 0
    report = source.report("extract_jsonld")
    for record in pages:
        parsed = parse_page(record)
        other += 1 if record.get("microdata_types") or record.get("rdfa_types") else 0
        for message in parsed["errors"]:
            report.add_error(record["url"], message)
        for item in parsed["items"]:
            wanted = set(item["types"]) & set(args.type) if args.type else args.all or is_top_level(item["path"])
            if wanted:
                types.update(item["types"])
                rows.append({"url": record["url"], "type": "/".join(item["types"]), "path": item["path"] or "(root)", "block": item["block"],
                             "id": item["node"].get("@id"), "properties": [key for key in item["node"] if not key.startswith("@")],
                             "data": json.dumps(item["node"], ensure_ascii=False)})
    report.rows, report.columns = rows, ["url", "type", "path", "block", "id", "properties"] + (["data"] if args.out else [])
    report.summary = {"pages": len(pages), "pages_with_json_ld": len({row["url"] for row in rows}), "objects": len(rows), **types}
    if other:
        report.limitations.append(f"{other} page(s) also use Microdata or RDFa, which this script does not extract.")
    return emit(report, args)


if __name__ == "__main__":
    run(main)
