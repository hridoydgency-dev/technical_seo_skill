#!/usr/bin/env python3
"""Find links whose target returns an error, with the pages and anchors that use them.

Uses statuses from the crawl. Internal targets the crawl did not reach can be requested with
--check-missing, links to other sites with --external. Other sites often refuse automated
requests, so 403, 429 and 999 from them count as "could not check", not as broken.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

from tseo.common import emit, make_parser, run, setup_logging  # noqa: E402
from tseo.inputs import add_source_args, load_source, spread  # noqa: E402
from tseo.issues import add_priority_args, make_issue, rank_for  # noqa: E402
from tseo.links import broken_links, link_rows  # noqa: E402
from tseo.net import client_from_args  # noqa: E402
from tseo.redirects import trace_many  # noqa: E402

EXAMPLES = """  find_broken_links.py --crawl crawl --out broken.csv
  find_broken_links.py --crawl crawl --check-missing 200 --external 100
  find_broken_links.py --url https://example.com/resources --check-missing 100 --external 100"""
REFUSALS = {401, 403, 405, 406, 429, 503, 999}


def main(argv=None) -> int:
    parser = make_parser("find_broken_links.py", "Find links that lead to errors.", EXAMPLES)
    parser.add_argument("--check-missing", type=int, default=0, metavar="N", help="request up to N internal link targets the input has no status for")
    parser.add_argument("--external", type=int, default=0, metavar="N", help="request up to N links to other sites")
    add_source_args(parser)
    add_priority_args(parser)
    args = parser.parse_args(argv)
    setup_logging(args)
    source = load_source(args)
    known = {record["url"] for record in source.records}
    targets = {True: list(dict.fromkeys(row["target"] for row in link_rows(source.records, True) if row["target"] not in known)),
               False: list(dict.fromkeys(row["target"] for row in link_rows(source.records, False)))}
    chosen = spread(targets[True], args.check_missing) + spread(targets[False], args.external)
    statuses, refused = {}, []
    if chosen:
        for url, result in zip(chosen, trace_many(client_from_args(args, source.home), chosen, args.concurrency)):
            if (result.status in REFUSALS or result.error_type == "tls_unverified") and url in targets[False]:
                refused.append(url)
            elif result.error_type or (result.status or 0) >= 400:
                statuses[url] = result.status if (result.status or 0) >= 400 else result.error_type
    rows = broken_links(source.records, statuses)
    broken = {}
    for row in rows:
        broken.setdefault(row["target"], []).append(row)
    internal = {url: found for url, found in broken.items() if found[0]["internal"]}
    issues = [make_issue("broken_internal_link", list(internal), population=[*known, *targets[True]], evidence=[
        {"url": url, "observed": f"{found[0]['status']}, linked from {found[0]['source']}" + (f" and {len(found) - 1} more" if len(found) > 1 else ""),
         "expected": "a link to a URL that returns 200"} for url, found in internal.items()])] if internal else []
    report = source.report("find_broken_links", summary={"broken_targets": len(broken), "broken_internal": len(internal), "links_to_fix": len(rows),
                                                         "targets_requested": len(chosen), "refused_by_other_sites": len(refused)},
                           rows=rows, columns=["target", "status", "source", "anchor", "region", "internal"], issues=rank_for(args, issues))
    unchecked = len(targets[True]) - min(len(targets[True]), args.check_missing)
    if unchecked:
        report.limitations.append(f"{unchecked} internal link target(s) have no known status. Use --check-missing N, or crawl more pages.")
    if targets[False] and args.external < len(targets[False]):
        report.limitations.append(f"{len(targets[False]) - args.external} link target(s) on other sites were not requested (--external N).")
    if refused:
        report.limitations.append(f"Other sites refused the check for {len(refused)} URL(s), for example {refused[0]}. Open those in a browser.")
    return emit(report, args)


if __name__ == "__main__":
    run(main)
