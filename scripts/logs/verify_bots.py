#!/usr/bin/env python3
"""Verify whether IP addresses really belong to the crawler they claim to be.

Uses reverse DNS plus forward DNS, or the IP ranges vendors publish. A user agent string is
never accepted as proof.
"""
from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

from tseo.common import InputError, Report, emit, find_column, make_parser, read_csv_rows, run, setup_logging  # noqa: E402
from tseo.logs import add_verification_args, identify, make_verifier  # noqa: E402

EXAMPLES = """  verify_bots.py --ip 66.249.66.1 --agent "Googlebot/2.1" --dns
  verify_bots.py --csv suspicious.csv --fetch-ranges --out verified.csv"""


def main(argv=None) -> int:
    parser = make_parser("verify_bots.py", "Verify crawler IP addresses.", EXAMPLES)
    parser.add_argument("--ip", action="append", default=[], metavar="ADDRESS", help="address to verify; repeatable")
    parser.add_argument("--agent", metavar="STRING", help="user agent the addresses sent")
    parser.add_argument("--csv", metavar="FILE", help="CSV with the columns ip and user_agent")
    add_verification_args(parser)
    args = parser.parse_args(argv)
    setup_logging(args)
    pairs = [(ip, args.agent or "") for ip in args.ip]
    if args.csv:
        rows = read_csv_rows(args.csv)
        ip_column = find_column(rows[0].keys(), ("ip", "ip address", "client_ip", "remote_addr")) if rows else None
        agent_column = find_column(rows[0].keys(), ("user_agent", "user agent", "useragent", "agent")) if rows else None
        if not ip_column or not agent_column:
            raise InputError(f"{args.csv} needs the columns ip and user_agent")
        pairs += [(row[ip_column], row[agent_column]) for row in rows]
    if not pairs:
        raise InputError("give --ip with --agent, or --csv")
    if not (args.dns or args.ranges or args.fetch_ranges):
        args.dns = True  # verification needs a method; DNS is the documented one that needs no download
    verifier = make_verifier(args)
    claims = [identify(agent) for _, agent in pairs]
    verifier.warm((ip, claim[1]) for (ip, _), claim in zip(pairs, claims) if claim and claim[1] != "other")
    rows = []
    for (ip, agent), claim in zip(pairs, claims):
        result, how = verifier.verify(ip, claim[1]) if claim and claim[1] != "other" else ("unverified", "the user agent names no crawler that can be verified")
        rows.append({"ip": ip, "claims_to_be": claim[0] if claim else None, "result": result, "how": how, "user_agent": agent})
    report = Report("verify_bots", {"addresses": len(pairs)}, {"addresses": len(rows), **Counter(row["result"] for row in rows)}, rows, limitations=list(verifier.notes))
    if any(row["result"] == "unverified" for row in rows):
        report.limitations.append("Unverified means nothing was proven either way: the lookup failed, or the vendor publishes no DNS rule and no ranges were loaded.")
    return emit(report, args)


if __name__ == "__main__":
    run(main)
