#!/usr/bin/env python3
"""Run PageSpeed Insights for pages and separate real-user data from lab data.

Field data (Chrome users, last 28 days) decides whether Core Web Vitals pass. The Lighthouse
part is one simulated load and serves to find causes. Set PSI_API_KEY (free): requests
without a key share one public quota that is often used up. The tested URLs are sent to Google.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

from tseo.common import InputError, Report, ToolError, emit, make_parser, read_text_file, read_url_list, run, setup_logging, write_json  # noqa: E402
from tseo.inputs import normalize_all  # noqa: E402
from tseo.issues import add_priority_args, rank_for  # noqa: E402
from tseo.performance import CORE, FIELD_METRICS, api_key, fetch_psi, parse_psi, performance_issues, show  # noqa: E402
from tseo.urls import page_file_name  # noqa: E402

EXAMPLES = """  psi_report.py --url https://example.com
  psi_report.py --url-file landing-pages.txt --strategy both --save-raw psi/
  psi_report.py --input psi/001-home-mobile.json"""


def main(argv=None) -> int:
    parser = make_parser("psi_report.py", "Core Web Vitals and Lighthouse findings from PageSpeed Insights.", EXAMPLES)
    parser.add_argument("--url", action="append", default=[], metavar="URL", help="page to test; repeatable")
    parser.add_argument("--url-file", metavar="FILE", help="pages from a text or CSV file; use a few per template")
    parser.add_argument("--strategy", choices=("mobile", "desktop", "both"), default="mobile", help="device (default: mobile)")
    parser.add_argument("--input", action="append", default=[], metavar="FILE", help="read a saved API response instead; repeatable")
    parser.add_argument("--save-raw", metavar="DIR", help="keep the complete API responses as JSON")
    parser.add_argument("--findings", type=int, default=5, metavar="N", help="Lighthouse findings listed per page (default: 5)")
    add_priority_args(parser)
    args = parser.parse_args(argv)
    setup_logging(args)
    urls = normalize_all(args.url + (read_url_list(args.url_file) if args.url_file else []), "--url")
    if bool(urls) == bool(args.input):
        raise InputError("give pages with --url or --url-file, or saved responses with --input")
    report, results = Report("psi_report", {"urls": urls, "files": args.input}), []
    for name in args.input:
        try:
            results.append(parse_psi(json.loads(read_text_file(name))))
        except json.JSONDecodeError as exc:
            raise InputError(f"{name} is not valid JSON: {exc}") from exc
    key = api_key("PSI_API_KEY", required=False)
    for number, url in enumerate(urls, start=1):
        for strategy in ("mobile", "desktop") if args.strategy == "both" else (args.strategy,):
            try:
                raw = fetch_psi(url, strategy, key)
            except ToolError as exc:
                report.add_error(f"{url} ({strategy})", str(exc))
                continue
            if args.save_raw:
                write_json(Path(args.save_raw) / f"{page_file_name(number, url)}-{strategy}.json", raw)
            results.append(parse_psi(raw, strategy))
    if not results:
        raise ToolError("no result. " + "; ".join(f"{item['subject']}: {item['message']}" for item in report.errors[:3]))
    for item in results:
        field = item["field"] or item["origin_field"]
        metrics = (field or {}).get("metrics", {})
        report.rows.append({
            "url": item["url"], "device": item["strategy"], "core_web_vitals": field["assessment"] if field else "no field data", "field_scope": field["scope"] if field else None,
            **{f"field_{name}": f"{show(name, metrics[name]['p75'])} ({metrics[name]['rating']})" if name in metrics else None for name in FIELD_METRICS},
            "lab_score": item["lab_score"], **{f"lab_{name}": show(name, value["value"]) for name, value in item["lab"].items()},
            "lcp_breakdown": [f"{name} {value:g} ms" for name, value in item["lcp_breakdown"].items()],
            "lab_findings": [f"{finding['title']}" + (f" ({finding['value']})" if finding["value"] else "") for finding in item["findings"][:args.findings]]})
        if item["error"]:
            report.add_error(item["url"], f"Lighthouse: {item['error']}")
    # A page without its own field data is judged by its origin, and labelled as such.
    judged = [{**item, "field": item["field"] or item["origin_field"]} for item in results]
    report.issues = rank_for(args, performance_issues(judged))
    report.summary = {"tests": len(results), "passed": sum(1 for row in report.rows if row["core_web_vitals"] == "passed"),
                      "failed": sum(1 for row in report.rows if row["core_web_vitals"] == "failed"),
                      "no_field_data": sum(1 for row in report.rows if row["core_web_vitals"] in ("no field data", "cannot be assessed"))}
    report.columns = ["url", "device", "core_web_vitals", "field_scope", *(f"field_{name}" for name in CORE), "lab_score", "lcp_breakdown", "lab_findings"] if not args.out else None
    report.limitations.append("Field data covers the previous 28 days of Chrome users. Lab values vary between runs; compare medians of several runs.")
    if any(row["field_scope"] == "origin" for row in report.rows):
        report.limitations.append("Rows with scope 'origin' describe the whole site, because Chrome has too little data for that page.")
    return emit(report, args)


if __name__ == "__main__":
    run(main)
