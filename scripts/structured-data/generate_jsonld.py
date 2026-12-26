#!/usr/bin/env python3
"""Generate JSON-LD structured data from facts, from pages, or from both.

Facts come from a JSON or CSV file, from --set and from the page itself: headings, breadcrumbs,
Open Graph and product metadata, contact links and markup that is already there. Every value is
brought into the form that Google Search Central documents, every name is checked against the
Schema.org vocabulary, and the result runs through the validator of this toolkit.

Nothing is invented. Missing or unreadable facts are listed and the markup is held back. With a
page, the script also reports values that visitors cannot see there. It writes files, never to a
website.
"""
from __future__ import annotations

import csv
import io
import json
import sys
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

from tseo.common import EXIT_OK, EXIT_THRESHOLD, InputError, Report, emit, make_parser, read_csv_rows, read_text_file, run, setup_logging, write_text  # noqa: E402
from tseo.inputs import add_source_args, load_source, normalize_all  # noqa: E402
from tseo.net import client_from_args  # noqa: E402
from tseo.records import html_pages  # noqa: E402
from tseo.robots import load_robots  # noqa: E402
from tseo.schema_builder import (ask_for, assemble, build, check, entities, existing_facts, fact_sheet, find_path, overview, page_facts, read_cell,  # noqa: E402
                                 read_zone, script, unseen)
from tseo.structured_data import as_list, walk  # noqa: E402
from tseo.urls import page_file_name  # noqa: E402
from tseo.vocabulary import release  # noqa: E402

EXAMPLES = """  generate_jsonld.py --list-types
  generate_jsonld.py --fact-sheet Product --out product.json
  generate_jsonld.py --data product.json
  generate_jsonld.py --type Product --url https://example.com/shop/boot/ --set price=189.00 --set currency=EUR
  generate_jsonld.py --type Product --data products.csv --base-url https://example.com --out-dir schema
  generate_jsonld.py --type WebPage --type BreadcrumbList --crawl audit --out-dir schema"""
IMAGES = ("image", "logo", "thumbnailUrl")
CHECKED_IMAGES = 50


def read_data(path):
    """Read sets of facts. JSON holds one object, a list or {"entities": [...]}, CSV one object per row."""
    if Path(path).suffix.lower() == ".csv":
        return [{key: read_cell(key, value) for key, value in row.items() if key and value} for row in read_csv_rows(path)]
    try:
        data = json.loads(read_text_file(path))
    except ValueError as exc:
        raise InputError(f"{path} is not valid JSON: {exc}") from exc
    shared = {}
    if isinstance(data, dict) and "entities" in data:
        # Facts beside "entities", such as url, hold for all of them.
        shared, data = {key: value for key, value in data.items() if key != "entities"}, data["entities"]
    data = data if isinstance(data, list) else [data]
    if not data or not all(isinstance(entry, dict) for entry in data):
        raise InputError(f"{path} must hold an object with facts, or a list of such objects")
    return [{**shared, **entry} for entry in data]


def address_of(facts, base):
    if not facts.get("url"):
        return None
    if str(facts["url"]).startswith("/") and not base:
        raise InputError(f"url {facts['url']!r} is relative; pass --base-url")
    return normalize_all([str(facts["url"])], "url", base)[0]


def page_for(address, pages):
    """The page that was read for an address: the same one, the only one, or the one with the same path on another host."""
    if address in pages:
        return address
    path = urlsplit(address).path.rstrip("/")
    same = [other for other in pages if urlsplit(other).path.rstrip("/") == path]
    return same[0] if len(same) == 1 else next(iter(pages)) if len(pages) == 1 else None


def plan(pairs, pages, kinds, base):
    """Decide which objects belong to which page: a list of (page record or None, address, [(type, facts)])."""
    jobs, alone, taken = {}, [], set()
    for kind, facts in pairs:
        address = address_of(facts, base)
        if address is None and len(pages) > 1:
            raise InputError(f"facts for {kind} name no url, so it is unclear which of the {len(pages)} pages they describe")
        address = address or next(iter(pages), None)
        if address is None:
            alone.append((kind, facts))
            continue
        read = page_for(address, pages)
        taken.add(read)
        jobs.setdefault(address, (pages.get(read), []))[1].append((kind, facts))
    for address in pages:
        if address not in taken:
            jobs.setdefault(address, (pages[address], []))
    for record, items in jobs.values():
        present = {kind for kind, _ in items}
        items += [(kind, {}) for kind in kinds if record and kind not in present]
    listed = [(record, address, items) for address, (record, items) in jobs.items() if items]
    return listed + ([(None, None, alone)] if alone else [])


def check_images(client, drafts):
    """Request the images of the markup. Google needs to fetch them, so an error there costs the display."""
    found, faults, robots = [], {}, {}
    for draft in drafts:
        found += [value for node, _ in walk(draft.node) for name in IMAGES for value in as_list(node.get(name)) if isinstance(value, str)]
    for address in list(dict.fromkeys(found))[:CHECKED_IMAGES]:
        result = client.fetch_follow(address)
        host = "/".join(address.split("/")[:3])
        if host not in robots:
            robots[host] = load_robots(client, address)
        if result.status != 200:
            faults[address] = result.error or f"HTTP {result.status}"
        elif not result.content_type.startswith("image/"):
            faults[address] = f"is {result.content_type or 'of unknown type'}, not an image"
        elif not robots[host].check(address, "Googlebot-Image").allowed:
            faults[address] = "is blocked by robots.txt for Googlebot-Image"
    return [f"{address} {fault}" for address, fault in faults.items()]


def share_out(sets, kinds):
    """Give each --set fact to the first type that knows it. Product.name=... names the type."""
    shares = {kind: {} for kind in kinds}
    for key, value in sets.items():
        head, _, rest = key.partition(".")
        if head in shares and rest:
            shares[head][rest] = value
        else:
            # An unknown fact goes to the first type, which then reports it.
            shares[next((kind for kind in kinds if find_path(kind, key)), kinds[0])][key] = value
    return shares


def generate(job, sets, args, zone, client):
    """Build and check the markup for one page."""
    record, address, items = job
    drafts, shares = [], share_out(sets, [kind for kind, _ in items])
    for kind, facts in items:
        layers = [("page", page_facts(record, kind)), ("existing markup", existing_facts(record, kind))] if record else []
        drafts.append(build(kind, [*layers, ("data", facts), ("--set", shares[kind])], url=address, base=args.base_url or address, zone=zone))
        address = address or drafts[-1].url
    markup = assemble(drafts)
    text = record.get("visible_text") or "" if record else ""
    result = check(markup, address, text, args.reviews_of_others)
    problems = [text for draft in drafts for text in draft.problems] + result["faults"] + (check_images(client, drafts) if client else [])
    notes = [text for draft in drafts for text in draft.notes]
    if record and record["url"] != address:
        notes.insert(0, f"the facts name {address}, the values were compared with {record['url']}")
    if record and record.get("indexability") and record["indexability"]["state"] != "indexable":
        notes.append(f"the page is {record['indexability']['state'].replace('_', ' ')}; Google shows rich results only for pages it can index")
    hidden = unseen(markup, text) if text else []
    several = len(drafts) > 1

    def named(gaps):
        return [(f"{kind}: " if several else "") + ask_for(kind, gap) for kind, gap in gaps]
    missing = named(result["missing"])
    state = "refused" if result["refused"] else "incomplete" if missing or problems else "check" if hidden else "ready"
    return {"url": address, "type": " + ".join(draft.kind for draft in drafts), "result": state, "google": [f"{name}: {value}" for name, value in result["features"].items()],
            "missing": missing, "problems": [*result["refused"], *problems], "not_visible": hidden, "could_add": named(result["recommended"]), "notes": list(dict.fromkeys(notes)),
            "facts_from": sorted({source for draft in drafts for source in draft.sources.values()}), "file": None, "markup": markup}


def explain(row):
    """Everything a person needs to know about one page, as text."""
    lines = [f"{row['type']}  {row['url'] or '(no address)'}  {row['result'].upper()}"]
    for label, key in (("Facts from", "facts_from"), ("Google", "google"), ("Missing", "missing"), ("Problem", "problems"), ("Not in the visible text", "not_visible"), ("Could add, if true and visible", "could_add"),
                       ("Note", "notes")):
        values = row[key]
        lines += [f"  {label}: {'; '.join(values)}"] if values and key in ("missing", "could_add", "facts_from") else [f"  {label}: {value}" for value in values]
    return "\n".join(lines) + "\n"


def print_sheet(kind, out):
    """Write an empty fact sheet: JSON with explanations, or the header row for a CSV file."""
    sheet = fact_sheet(kind)
    if out and Path(out).suffix.lower() == ".csv":
        buffer = io.StringIO()
        csv.writer(buffer, lineterminator="\n").writerow(["type", *(key for key in sheet if key not in ("type", "_help"))])
        content = buffer.getvalue()
    else:
        content = json.dumps(sheet, ensure_ascii=False, indent=2) + "\n"
    if out:
        write_text(Path(out), content)
        print(f"Wrote the fact sheet for {kind} to {out}. Fill in what the page shows, leave the rest empty, then run --data {out}")
    else:
        sys.stdout.write(content)
    return EXIT_OK


def main(argv=None) -> int:
    parser = make_parser("generate_jsonld.py", "Generate schema markup (JSON-LD) from facts and pages.", EXAMPLES)
    parser.add_argument("--list-types", action="store_true", help="list the types with a fact sheet and what Google requires for them")
    parser.add_argument("--fact-sheet", metavar="TYPE", help="write an empty sheet to fill in, as JSON, or as CSV header with --out FILE.csv")
    parser.add_argument("--type", action="append", default=[], metavar="TYPE", help="type to generate, such as Product or Dentist; repeatable when pages are read")
    parser.add_argument("--data", metavar="FILE", help="facts as JSON or CSV; with pages, matched by url")
    parser.add_argument("--set", action="append", default=[], metavar="NAME=VALUE", help="one fact, stronger than all other sources; repeatable. With several types it goes to the first that knows it, or write Product.name=VALUE")
    parser.add_argument("--timezone", metavar="ZONE", help="offset such as +01:00, or a name such as Europe/Berlin, for times without one")
    parser.add_argument("--json-only", action="store_true", help="write plain JSON instead of a script element")
    parser.add_argument("--out-dir", metavar="DIR", help="write one file per page into this folder")
    parser.add_argument("--force", action="store_true", help="replace files in --out-dir")
    parser.add_argument("--allow-incomplete", action="store_true", help="also write markup that lacks required facts, for drafts")
    parser.add_argument("--reviews-of-others", action="store_true", help="confirm that ratings of a company or shop come from a site that reviews other businesses")
    parser.add_argument("--check-images", action="store_true", help=f"request the images and test whether Google may fetch them (at most {CHECKED_IMAGES} per page)")
    add_source_args(parser)
    args = parser.parse_args(argv)
    setup_logging(args)
    if args.list_types:
        rows = overview()
        return emit(Report("generate_jsonld", summary={"types": len(rows), "vocabulary": release()}, rows=rows,
                           limitations=["Subtypes such as Dentist or NewsArticle use the sheet of their parent. Any other Schema.org type works with --data."]), args)
    if args.fact_sheet:
        return print_sheet(args.fact_sheet, args.out)

    with_pages = any((args.crawl, args.url, args.url_file, args.html))
    if args.base_url:
        args.base_url = normalize_all([args.base_url], "--base-url")[0]
    sets = {}
    for pair in args.set:
        name, separator, value = pair.partition("=")
        if not separator or not name.strip():
            raise InputError(f"--set {pair!r}: write NAME=VALUE")
        sets[name.strip()] = read_cell(name.strip(), value)
    if not args.data and not args.type:
        raise InputError("name what to generate: --type, or --data with a type. See --list-types and --fact-sheet TYPE")
    if not args.data and not with_pages and not sets:
        raise InputError("give facts with --data or --set, or a page with --url")
    facts = read_data(args.data) if args.data else []
    if args.data and not facts:
        raise InputError(f"{args.data} holds a header but no facts yet")
    if not facts and not with_pages:
        facts = [{}]
    pairs = entities(facts, args.type[0] if args.type else None)
    source = load_source(args) if with_pages else None
    pages = {record["url"]: record for record in html_pages(source.records)} if source else {}
    if source and not pages:
        raise InputError("no HTML page with status 200 was read, so there is nothing to describe")
    jobs = plan(pairs, pages, args.type, args.base_url)
    if sets and len(jobs) > 1:
        raise InputError(f"--set applies to one page, but there are {len(jobs)}; use --data")
    zone = read_zone(args.timezone) if args.timezone else None
    client = client_from_args(args, jobs[0][1]) if args.check_images else None

    folder = Path(args.out_dir) if args.out_dir else None
    ending = "json" if args.json_only else "html"
    if folder and folder.is_dir() and any(folder.glob(f"*.{ending}")) and not args.force:
        raise InputError(f"{args.out_dir} already holds .{ending} files. Choose another --out-dir, or pass --force to replace them")
    rows, blocks = [], []
    for number, job in enumerate(jobs, start=1):
        row = generate(job, sets, args, zone, client)
        rows.append(row)
        if row["result"] in ("ready", "check") or args.allow_incomplete and row["result"] == "incomplete":
            content = json.dumps(row["markup"], ensure_ascii=False, indent=2) + "\n" if args.json_only else script(row["markup"])
            if folder:
                row["file"] = f"{page_file_name(number, row['url'] or '/' + row['type'])}.{ending}"
                write_text(folder / row["file"], content)
            else:
                blocks.append(content)
    if args.format in (None, "text") and not args.out:
        sys.stdout.write("\n".join([*blocks, *(explain(row) for row in rows[:args.limit or None])]) + "\n")
    summary = {"pages": len(rows), **Counter(row["result"] for row in rows), "vocabulary": release()}
    if folder:
        summary["written"] = f"{sum(1 for row in rows if row['file'])} file(s) in {args.out_dir}"
    report = (source.report if source else Report)("generate_jsonld", summary=summary, rows=rows, columns=["type", "url", "result", "missing", "file"])
    if args.format == "json" or args.out and Path(args.out).suffix.lower() == ".json":
        report.columns = None
    elif args.format == "csv" or args.out and Path(args.out).suffix.lower() == ".csv":
        report.columns = ["url", "type", "result", "google", "missing", "problems", "not_visible", "could_add", "notes", "facts_from", "file"]
    if any(job[0] is None for job in jobs):
        unread = [job[1] or job[2][0][0] for job in jobs if job[0] is None]
        report.limitations.append(f"{'No page was read' if len(unread) == len(jobs) else 'Not read: ' + ', '.join(unread[:5])}, so nobody checked that visitors can see these values. "
                                  "Pass the page with --url or --html.")
    if pages:
        report.limitations.append("Visibility was compared with the raw HTML. Text that scripts add, or that stands in images, is reported as not visible.")
    report.limitations.append("'ready' means that the documented requirements are met. Google decides whether it shows a rich result. Confirm with the Rich Results Test and "
                              "validator.schema.org, both accept pasted code.")
    emit(report, args)
    return EXIT_OK if all(row["result"] in ("ready", "check") for row in rows) else EXIT_THRESHOLD


if __name__ == "__main__":
    run(main)
