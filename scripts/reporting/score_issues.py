#!/usr/bin/env python3
"""Score issues and put them in order: Critical, High, Medium, Low.

Reads findings.json, or the JSON output of any other script, and ranks again with your page
importance or weights. Several files can be combined, which is how Search Console,
performance or rendering results join the findings of run_audit.py. With --update, the
results of an investigation (confirmed root cause, component, code, owner, status) are
written into the issues, so that every report shows them. The scoring rule and the update
format are documented in references/evidence-and-prioritization.md.
"""
from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

from tseo import reporting  # noqa: E402
from tseo.audit import merge_issues  # noqa: E402
from tseo.common import EXIT_OK, EXIT_THRESHOLD, Report, emit, log, make_parser, run, setup_logging, threshold_reached, write_json, write_table  # noqa: E402
from tseo.issues import add_priority_args, rank_for  # noqa: E402

EXAMPLES = """  score_issues.py --findings audit/findings.json --important money-pages.csv
  score_issues.py --findings audit/findings.json --findings gsc.json --findings psi.json --save combined.json
  score_issues.py --findings combined.json --update causes.json --save final.json
  score_issues.py --findings final.json --register issues.csv"""


def main(argv=None) -> int:
    parser = make_parser("score_issues.py", "Score and rank issues.", EXAMPLES)
    parser.add_argument("--findings", action="append", required=True, metavar="FILE", help="findings.json or a script's JSON output; repeatable, the main file first")
    parser.add_argument("--update", metavar="FILE", help="JSON file with investigation results per issue ID or code")
    parser.add_argument("--save", metavar="FILE", help="write the combined findings file, for generate_report.py")
    parser.add_argument("--register", metavar="FILE", help="write the issue register (CSV)")
    add_priority_args(parser)
    args = parser.parse_args(argv)
    setup_logging(args)
    files = [reporting.load_findings(path) for path in args.findings]
    issues = merge_issues([issue for data in files for issue in data["issues"]])
    if args.update:
        issues = reporting.apply_updates(issues, args.update, {issue["id"]: issue["code"] for issue in files[0]["issues"]})
        if not (args.save or args.register):
            log.warning("--update was applied to this output only; add --save to keep the result")
    ranked = rank_for(args, issues)
    findings = reporting.combine_findings(files, ranked)
    if args.save:
        write_json(Path(args.save), findings)
    if args.register:
        write_table(Path(args.register), reporting.register_rows(findings["issues"]))
    rows = [{"id": issue["id"], "priority": issue["priority"], "score": issue["score"], "issue": issue["title"], "urls": issue["affected_count"],
             "evidence": issue["evidence_class"], "effort": issue.get("effort"), "risk": issue.get("risk"), "why_this_priority": issue["priority_reason"]}
            for issue in findings["issues"]]
    report = Report("score_issues", {"files": args.findings}, {"issues": len(rows), **Counter(row["priority"] for row in rows)}, rows)
    emit(report, args)
    return EXIT_THRESHOLD if threshold_reached(findings["issues"], args.fail_on) else EXIT_OK


if __name__ == "__main__":
    run(main)
