#!/usr/bin/env python3
"""Read Core Web Vitals of real Chrome users from the Chrome UX Report API.

Current values per page or for the whole origin, or a weekly history. Needs CRUX_API_KEY, a
free Google API key with the Chrome UX Report API enabled. The queried URLs are sent to
Google.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

from tseo.common import InputError, Report, emit, make_parser, read_text_file, read_url_list, run, setup_logging  # noqa: E402
from tseo.inputs import normalize_all  # noqa: E402
from tseo.issues import add_priority_args, rank_for  # noqa: E402
from tseo.performance import FIELD_METRICS, api_key, fetch_crux, parse_crux, parse_crux_history, performance_issues, show  # noqa: E402

EXAMPLES = """  crux_report.py --origin https://example.com
  crux_report.py --url https://example.com/product --form-factor phone
  crux_report.py --origin https://example.com --history --out history.csv
  crux_report.py --input crux-response.json"""


def main(argv=None) -> int:
    parser = make_parser("crux_report.py", "Core Web Vitals of real Chrome users (CrUX API).", EXAMPLES)
    parser.add_argument("--url", action="append", default=[], metavar="URL", help="page; repeatable")
    parser.add_argument("--url-file", metavar="FILE", help="pages from a text or CSV file")
    parser.add_argument("--origin", action="append", default=[], metavar="URL", help="whole origin, for example https://example.com; repeatable")
    parser.add_argument("--form-factor", choices=("phone", "desktop", "tablet", "all"), default="phone", help="device class (default: phone)")
    parser.add_argument("--history", action="store_true", help="weekly values instead of the current 28 days")
    parser.add_argument("--input", metavar="FILE", help="read a saved API response instead")
    add_priority_args(parser)
    args = parser.parse_args(argv)
    setup_logging(args)
    pages = normalize_all(args.url + (read_url_list(args.url_file) if args.url_file else []), "--url")
    origins = [url.rstrip("/") for url in normalize_all(args.origin, "--origin")]
    if bool(pages or origins) == bool(args.input):
        raise InputError("give --url, --url-file or --origin, or a saved response with --input")
    form_factor = None if args.form_factor == "all" else args.form_factor.upper()
    report = Report("crux_report", {"urls": pages, "origins": origins, "form_factor": args.form_factor})
    responses = []
    if args.input:
        try:
            responses.append((args.input, json.loads(read_text_file(args.input))))
        except json.JSONDecodeError as exc:
            raise InputError(f"{args.input} is not valid JSON: {exc}") from exc
    else:
        key = api_key("CRUX_API_KEY", required=True)
        responses = [(target, fetch_crux(target, scope, form_factor, key, args.history)) for scope, targets in (("url", pages), ("origin", origins)) for target in targets]
    results = []
    for target, data in responses:
        if data is None:
            results.append({"url": target, "metrics": {}, "scope": None})
            report.rows.append({"target": target, "core_web_vitals": "no field data"} if not args.history else {"target": target, "period_end": "no data"})
        elif args.history:
            report.rows += parse_crux_history(data)
        else:
            item = parse_crux(data)
            results.append(item)
            report.rows.append({"target": item["target"], "scope": item["scope"], "device": item["form_factor"], "core_web_vitals": item["assessment"],
                                **{name: f"{show(name, item['metrics'][name]['p75'])} ({item['metrics'][name]['rating']})" if name in item["metrics"] else None for name in FIELD_METRICS},
                                "period": " to ".join(filter(None, item["period"]))})
    if results:
        report.issues = rank_for(args, performance_issues(results))
    report.summary = {"targets": len(responses), "without_data": sum(1 for _, data in responses if data is None)}
    report.limitations.append("CrUX covers opted-in Chrome users only, without iOS, and ignores pages that are noindex or do not return 200.")
    return emit(report, args)


if __name__ == "__main__":
    run(main)
