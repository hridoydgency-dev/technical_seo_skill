#!/usr/bin/env python3
"""Normalize URLs and show which ones are really the same address.

Normalization changes only what every client treats as equal: scheme and host case, default
ports, percent-encoding, dot segments and fragments. Changes that can alter a page (letter
case in the path, trailing slash, parameter order, tracking parameters) are options.
"""
from __future__ import annotations

import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

from tseo.common import InputError, Report, emit, make_parser, read_url_list, run, setup_logging  # noqa: E402
from tseo.urls import UrlError, normalize_url, url_findings, variant_key  # noqa: E402

EXAMPLES = """  normalize_urls.py --url "HTTPS://Example.com:443/a/../b?utm_source=x#top"
  normalize_urls.py --file urls.txt --drop-tracking --sort-params --out normalized.csv
  normalize_urls.py --file urls.txt --variants"""


def main(argv=None) -> int:
    parser = make_parser("normalize_urls.py", "Normalize URLs and group duplicates.", EXAMPLES)
    parser.add_argument("--url", action="append", default=[], metavar="URL", help="URL to normalize; repeatable")
    parser.add_argument("--file", metavar="FILE", help="URLs from a text or CSV file")
    parser.add_argument("--base", metavar="URL", help="resolve relative URLs against this address")
    parser.add_argument("--drop-tracking", action="store_true", help="remove tracking parameters such as utm_source and gclid")
    parser.add_argument("--drop-param", action="append", default=[], metavar="NAME", help="remove this parameter; repeatable")
    parser.add_argument("--sort-params", action="store_true", help="sort query parameters")
    parser.add_argument("--lowercase-path", action="store_true", help="lower-case the path; only if the server ignores case")
    parser.add_argument("--trailing-slash", choices=("add", "remove"), help="force one style")
    parser.add_argument("--variants", action="store_true", help="list groups of URLs that probably serve one page")
    args = parser.parse_args(argv)
    setup_logging(args)
    raw = args.url + (read_url_list(args.file) if args.file else [])
    if not raw:
        raise InputError("give at least one --url or a --file")
    report = Report("normalize_urls", {"urls": len(raw)})
    rows, groups = [], defaultdict(list)
    for text in raw:
        try:
            url = normalize_url(text, args.base, drop_params=args.drop_param, drop_tracking=args.drop_tracking, sort_params=args.sort_params,
                                lowercase_path=args.lowercase_path, trailing_slash=args.trailing_slash)
        except UrlError as exc:
            report.add_error(text, str(exc))
            continue
        rows.append({"input": text, "normalized": url, "changed": url != text, "notes": url_findings(url)})
        groups[variant_key(url)].append(url)
    if args.variants:
        rows = [{"variants": len(set(urls)), "urls": sorted(set(urls))} for urls in groups.values() if len(set(urls)) > 1]
        rows.sort(key=lambda row: -row["variants"])
    report.rows = rows
    report.summary = {"urls": len(raw), "unique_after_normalization": len({url for urls in groups.values() for url in urls}),
                      "variant_groups": sum(1 for urls in groups.values() if len(set(urls)) > 1), "invalid": len(report.errors)}
    return emit(report, args)


if __name__ == "__main__":
    run(main)
