#!/usr/bin/env python3
"""Validate JSON-LD against the properties Google documents per rich result.

Reports syntax errors, missing required and recommended properties, badly formatted values,
names that Schema.org does not define, conflicting duplicates, retired features and policy
risks. "Requirements met" means eligible in principle. It never means that a rich result will
appear.
"""
from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

from tseo.common import emit, make_parser, run, setup_logging  # noqa: E402
from tseo.inputs import add_source_args, load_source  # noqa: E402
from tseo.issues import add_priority_args, rank_for  # noqa: E402
from tseo.records import html_pages  # noqa: E402
from tseo.structured_data import analyze_structured_data  # noqa: E402
from tseo.vocabulary import release  # noqa: E402

EXAMPLES = """  validate_structured_data.py --url https://example.com/product
  validate_structured_data.py --crawl crawl --out structured-data.csv
  validate_structured_data.py --html draft.html --base-url https://example.com/product"""


def main(argv=None) -> int:
    parser = make_parser("validate_structured_data.py", "Validate JSON-LD against Google's documented requirements.", EXAMPLES)
    add_source_args(parser)
    add_priority_args(parser)
    args = parser.parse_args(argv)
    setup_logging(args)
    source = load_source(args)
    rows, issues = analyze_structured_data(source.records)
    pages = html_pages(source.records)
    report = source.report("validate_structured_data", summary={"pages": len(pages), "objects": len(rows), **Counter(row["result"] for row in rows)}, rows=rows,
                           columns=["url", "type", "path", "feature", "result", "missing_required", "missing_recommended", "problems", "unknown_terms", "policy_risks"],
                           issues=rank_for(args, issues))
    if not rows and not issues:
        report.limitations.append("No JSON-LD found in the raw HTML. Markup added by JavaScript needs compare_rendered.py or the Rich Results Test.")
    report.limitations.append(f"Only JSON-LD is validated, against rules in data/schema_rules.json and the names in {release()}. Confirm with the "
                              "Rich Results Test, and use validator.schema.org for types without a Google feature.")
    return emit(report, args)


if __name__ == "__main__":
    run(main)
