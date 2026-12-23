#!/usr/bin/env python3
"""Compare the raw HTML response with the DOM after JavaScript ran.

Renders pages in an installed Chrome, Edge or Chromium (headless, throwaway profile, phone
width) and compares title, description, robots, canonical, H1, hreflang, structured data, text
and internal links. Without a browser, pass a saved DOM with --rendered-file.

This approximates Google's renderer. Confirm important findings with the URL Inspection tool.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

from tseo.common import InputError, Report, ToolError, emit, make_parser, positive_int, read_text_file, read_url_list, run, setup_logging, write_text  # noqa: E402
from tseo.audit import merge_issues  # noqa: E402
from tseo.crawler import fetch_records, record_from_html  # noqa: E402
from tseo.inputs import normalize_all  # noqa: E402
from tseo.issues import add_priority_args, rank_for  # noqa: E402
from tseo.net import USER_AGENT_PRESETS, add_http_args, client_from_args  # noqa: E402
from tseo.render import DEFAULT_BUDGET_MS, compare_dom, find_browser, render  # noqa: E402
from tseo.urls import page_file_name  # noqa: E402

EXAMPLES = """  compare_rendered.py --url https://example.com/app
  compare_rendered.py --url-file templates.txt --save-dom dom
  compare_rendered.py --raw-file raw.html --rendered-file rendered.html --base-url https://example.com/app"""


def main(argv=None) -> int:
    parser = make_parser("compare_rendered.py", "Compare raw HTML with the rendered DOM.", EXAMPLES)
    parser.add_argument("--url", action="append", default=[], metavar="URL", help="page to render; repeatable")
    parser.add_argument("--url-file", metavar="FILE", help="pages from a text or CSV file; use one page per template")
    parser.add_argument("--raw-file", metavar="FILE", help="saved HTML response, instead of requesting the URL")
    parser.add_argument("--rendered-file", metavar="FILE", help="saved DOM, instead of starting a browser")
    parser.add_argument("--base-url", metavar="URL", help="address the saved files belong to")
    parser.add_argument("--browser", metavar="PATH", help="Chrome, Edge or Chromium (default: found automatically, or TSEO_BROWSER)")
    parser.add_argument("--budget-ms", type=positive_int, default=DEFAULT_BUDGET_MS, metavar="MS", help=f"simulated time for scripts (default: {DEFAULT_BUDGET_MS})")
    parser.add_argument("--save-dom", metavar="DIR", help="keep the rendered DOM of each page as an HTML file")
    add_priority_args(parser)
    add_http_args(parser)
    args = parser.parse_args(argv)
    setup_logging(args)
    urls = normalize_all(args.url + (read_url_list(args.url_file) if args.url_file else []) + ([args.base_url] if args.base_url else []), "--url")
    if not urls:
        raise InputError("give a --url, or --rendered-file with --base-url")
    if (args.raw_file or args.rendered_file) and len(urls) != 1:
        raise InputError("--raw-file and --rendered-file work with exactly one page")
    client = client_from_args(args, urls[0])
    browser = None if args.rendered_file else find_browser(args.browser)
    report = Report("compare_rendered", {"urls": urls, "browser": browser or "saved file", "budget_ms": args.budget_ms})
    issues, compared = [], 0
    for number, url in enumerate(urls, start=1):
        # The browser makes its own requests, so apply the rule for local and private addresses here as well.
        problem = client.address_problem(url) if browser else None
        if problem:
            report.add_error(url, f"{problem}; pass --allow-private to audit local or staging hosts")
            continue
        if args.raw_file:
            raw = record_from_html(read_text_file(args.raw_file), url)
        else:
            raw = fetch_records(client, [url], check_robots=False)[0]
            if raw.get("error") or raw.get("status") != 200 or "links" not in raw:
                report.add_error(url, raw["error"]["message"] if raw.get("error") else f"HTTP {raw.get('status')} {raw.get('content_type') or ''}: only HTML pages with status 200 are compared")
                continue
        try:
            agent = USER_AGENT_PRESETS.get(args.user_agent) if args.user_agent in USER_AGENT_PRESETS and args.user_agent != "default" else None
            html = read_text_file(args.rendered_file) if args.rendered_file else render(url, browser, user_agent=agent, budget_ms=args.budget_ms)
        except ToolError as exc:
            if args.rendered_file:
                raise
            report.add_error(url, str(exc))
            continue
        if args.save_dom and not args.rendered_file:
            write_text(Path(args.save_dom) / f"{page_file_name(number, url)}.html", html)
        rows, found, details = compare_dom(raw, record_from_html(html, url))
        compared += 1
        issues += found
        report.rows += [{"url": url, **row} for row in rows]
        if details["links_only_after_rendering"]:
            report.limitations.append(f"{url}: {len(details['links_only_after_rendering'])} internal link(s) appear only after rendering, for example "
                                      + ", ".join(details["links_only_after_rendering"][:3]))
    if not compared:
        raise ToolError("nothing could be compared. " + "; ".join(f"{item['subject']}: {item['message']}" for item in report.errors[:3]))
    merged = merge_issues(issues)
    for issue in merged:
        issue["affected_total"] = compared
    report.issues = rank_for(args, merged)
    report.summary = {"pages_compared": compared, "elements_that_differ": sum(1 for row in report.rows if not row["same"])}
    report.limitations.append("Rendered on this computer, not by Google. A page can still differ for Googlebot; the URL Inspection live test shows its version.")
    return emit(report, args)


if __name__ == "__main__":
    run(main)
