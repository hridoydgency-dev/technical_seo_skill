#!/usr/bin/env python3
"""Run the automated part of a technical audit and write findings, data and reports.

Pipeline: host variants and error handling, robots.txt, XML sitemaps, crawl, then every
check that works on raw HTML, then scoring. Read-only. Search Console, field performance,
rendering and log data are separate steps, because they need access or a browser; the
findings file says so.

Writes to --out-dir:
  report.md, executive-summary.md, developer-tickets.md
  findings.json        scored issues with evidence (input for generate_report.py)
  issues.csv           issue register
  inventory.csv        one row per URL
  pages.jsonl, crawl.json   crawl data for the other scripts
  tables/*.csv         detail per check
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "lib"))

from tseo import reporting  # noqa: E402
from tseo.audit import importance_from_clicks, run_audit  # noqa: E402
from tseo.common import Report, emit, make_parser, run, setup_logging, write_json, write_table, write_text  # noqa: E402
from tseo.gsc import read_performance  # noqa: E402
from tseo.inputs import add_crawl_args, config_from_args, normalize_all, prepare_out_dir  # noqa: E402
from tseo.issues import add_priority_args, load_importance, load_weights  # noqa: E402
from tseo.net import add_http_args, client_from_args  # noqa: E402
from tseo.records import write_records  # noqa: E402

EXAMPLES = """  run_audit.py --url https://example.com --out-dir audit
  run_audit.py --url https://example.com --out-dir audit --max-pages 1000 --important money-pages.csv
  run_audit.py --url https://example.com --out-dir audit --performance gsc-pages.csv --fail-on critical"""


def main(argv=None) -> int:
    parser = make_parser("run_audit.py", "Run the automated part of a technical SEO audit.", EXAMPLES)
    parser.add_argument("--url", required=True, help="home page of the site")
    parser.add_argument("--out-dir", required=True, metavar="DIR", help="folder for all results")
    parser.add_argument("--force", action="store_true", help="replace results in --out-dir")
    parser.add_argument("--no-sitemap", action="store_true", help="skip sitemap checks")
    parser.add_argument("--performance", metavar="FILE", help="Search Console Pages export (CSV); clicks set page importance")
    parser.add_argument("--audit-type", default="full", help="label stored in the findings (default: full)")
    add_crawl_args(parser)
    add_priority_args(parser)
    add_http_args(parser)
    args = parser.parse_args(argv)
    setup_logging(args)
    start = normalize_all([args.url], "--url")[0]
    importance = importance_from_clicks(read_performance(args.performance)) if args.performance else {}
    importance.update(load_importance(args.important))
    weights = load_weights(args.weights)
    folder = prepare_out_dir(args.out_dir, args.force)
    result = run_audit(client_from_args(args, start), start, config_from_args(args), weights=weights, importance=importance,
                       use_sitemaps=not args.no_sitemap, audit_type=args.audit_type)
    findings = result.findings
    write_records(folder / "pages.jsonl", result.records)
    write_json(folder / "crawl.json", result.meta)
    write_json(folder / "findings.json", findings)
    write_table(folder / "issues.csv", reporting.register_rows(findings["issues"]))
    write_table(folder / "inventory.csv", result.inventory)
    for name, rows in result.tables.items():
        if rows:
            write_table(folder / "tables" / f"{name}.csv", rows)
    write_text(folder / "report.md", reporting.detailed(findings))
    write_text(folder / "executive-summary.md", reporting.executive(findings))
    write_text(folder / "developer-tickets.md", reporting.developer(findings, "medium"))
    summary = {key: value for key, value in findings["summary"].items() if key != "states"}
    return emit(Report("run_audit", {"url": start}, {"site": findings["site"], **summary, "saved_to": str(folder)}, issues=findings["issues"],
                       errors=findings["errors"], limitations=findings["limitations"] + reporting.missing_data(findings)), args)


if __name__ == "__main__":
    run(main)
