"""Input options shared by the scripts: saved crawls, live URLs, saved HTML, sitemaps and output folders."""
from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple
from urllib.parse import urljoin

from .common import InputError, Report, ToolError, positive_int, read_text_file, read_url_list
from .crawler import CrawlConfig, fetch_records, record_from_html
from .net import HttpClient, add_http_args, client_from_args
from .records import read_meta, read_records
from .robots import load_robots
from .sitemaps import SitemapCollection, collect_sitemaps, discover_sitemaps, parse_sitemap
from .urls import UrlError, normalize_url


@dataclass
class Source:
    """Records to analyse, with what is known about their completeness."""

    records: List[Dict[str, Any]]
    meta: Dict[str, Any] = field(default_factory=dict)
    limitations: List[str] = field(default_factory=list)
    inputs: Dict[str, Any] = field(default_factory=dict)

    @property
    def home(self) -> str:
        """The crawl's home page, or the first URL when there is no crawl."""
        return self.meta.get("home_url") or self.records[0]["url"]

    def report(self, tool: str, **parts: Any) -> Report:
        """Start a report that already names the input, its limits and every URL that failed."""
        failures = [{"subject": record["url"], "message": f"{record['error']['type']}: {record['error']['message']}"}
                    for record in self.records if record.get("error")]
        return Report(tool, inputs=self.inputs, errors=failures, limitations=list(self.limitations), **parts)


def add_source_args(parser: argparse.ArgumentParser, network: bool = True) -> None:
    """Add --crawl, --url, --url-file and --html, of which the user picks one."""
    group = parser.add_argument_group("pages to analyse (choose one)")
    group.add_argument("--crawl", metavar="PATH",
                       help="crawl folder, pages.jsonl(.gz), or an Internal export from Screaming Frog (CSV)")
    group.add_argument("--url", action="append", metavar="URL", help="request this URL; repeat for several")
    group.add_argument("--url-file", metavar="FILE", help="request every URL in a text or CSV file")
    group.add_argument("--html", metavar="FILE", help="analyse a saved HTML file (needs --base-url)")
    group.add_argument("--base-url", metavar="URL", help="address the saved HTML file belongs to")
    if network:
        add_http_args(parser)


def normalize_all(urls: List[str], origin: str, base: Optional[str] = None) -> List[str]:
    """Normalize user-supplied URLs. Any unusable one is an error, so nothing is skipped silently.

    With ``base``, a path such as /shop/ stands for the URL on that host.
    """
    cleaned = []
    for raw in urls:
        try:
            cleaned.append(normalize_url(urljoin(base, raw) if base and raw.startswith("/") else raw))
        except UrlError as exc:
            raise InputError(f"{origin}: {exc}") from exc
    return list(dict.fromkeys(cleaned))


def load_source(args: argparse.Namespace, need_response: bool = True) -> Source:
    """Load records according to the options from add_source_args.

    When every requested URL fails there is nothing to analyse, so that is an error unless
    the caller reports on failures itself (``need_response=False``).
    """
    chosen = [name for name in ("crawl", "url", "url_file", "html") if getattr(args, name)]
    if len(chosen) != 1:
        raise InputError("choose exactly one of --crawl, --url, --url-file or --html")
    if args.crawl:
        records, meta = read_records(args.crawl), read_meta(args.crawl)
        return Source(records, meta, completeness_notes(records, meta), {"crawl": args.crawl, "pages": len(records)})
    if args.html:
        if not args.base_url:
            raise InputError("--html needs --base-url, the address the page was saved from")
        try:
            record = record_from_html(read_text_file(args.html), args.base_url)
        except UrlError as exc:
            raise InputError(f"--base-url: {exc}") from exc
        return Source([record], {}, ["Analysed from a saved file: HTTP status, headers and robots.txt were not checked."],
                      {"html": args.html, "base_url": args.base_url})
    urls = normalize_all(args.url or read_url_list(args.url_file), "--url" if args.url else args.url_file)
    client = client_from_args(args, urls[0])
    records = fetch_records(client, urls, concurrency=args.concurrency)
    if need_response and all(record.get("error") for record in records):
        error = records[0]["error"]
        raise ToolError(f"none of the {len(records)} URL(s) could be fetched. First error: {error['type']}: {error['message']}")
    return Source(records, {}, ["Only the listed URLs were requested. Comparisons between pages, and priorities, consider only these."],
                  {"urls": len(urls)})


def completeness_notes(records: List[Dict[str, Any]], meta: Dict[str, Any]) -> List[str]:
    """Explain what a crawl does not cover. An unexplained gap reads like a clean result."""
    notes = []
    if meta.get("aborted"):
        notes.append(f"The crawl {meta['aborted']}. Results are partial.")
    if meta.get("limit_reached"):
        notes.append(f"The crawl reached its limit of {meta.get('config', {}).get('max_pages')} pages with "
                     f"{meta.get('urls_still_queued')} URL(s) still queued. Totals describe the crawled part only.")
    if any(record.get("imported") for record in records):
        notes.append("Imported from a crawler export. Links, structured data, hreflang and page text are not in that file, "
                     "so checks that need them were skipped.")
    failed = sum(1 for record in records if record.get("error"))
    if failed:
        notes.append(f"{failed} URL(s) gave no usable response and could not be analysed.")
    if meta and records and not any(record.get("imported") for record in records):
        notes.append("The crawl reads raw HTML without running JavaScript. Use scripts/rendering/compare_rendered.py where "
                     "content depends on scripts.")
    return notes


# --------------------------------------------------------------------------- crawl options

def add_crawl_args(parser: argparse.ArgumentParser) -> None:
    """Options that limit a crawl."""
    group = parser.add_argument_group("crawl limits")
    group.add_argument("--max-pages", type=positive_int, default=200, metavar="N", help="stop after this many URLs (default: 200)")
    group.add_argument("--max-depth", type=positive_int, default=10, metavar="N", help="maximum clicks from the start page (default: 10)")
    group.add_argument("--max-per-pattern", type=positive_int, default=50, metavar="N",
                       help="variations fetched per parameter pattern (default: 50)")
    group.add_argument("--include", action="append", default=[], metavar="TEXT", help="only crawl URLs containing TEXT; repeatable")
    group.add_argument("--exclude", action="append", default=[], metavar="TEXT", help="skip URLs containing TEXT; repeatable")
    group.add_argument("--include-subdomains", action="store_true", help="treat subdomains as part of the site")
    group.add_argument("--ignore-robots", action="store_true",
                       help="fetch URLs that robots.txt disallows; only on a site you are responsible for")
    group.add_argument("--keep-html", action="store_true", help="store the raw HTML in each record (large files)")


def config_from_args(args: argparse.Namespace) -> CrawlConfig:
    """Build a CrawlConfig from the options of add_crawl_args and add_http_args."""
    return CrawlConfig(max_pages=args.max_pages, max_depth=args.max_depth, concurrency=args.concurrency,
                       include_subdomains=args.include_subdomains, max_per_pattern=args.max_per_pattern, include=args.include,
                       exclude=args.exclude, ignore_robots=args.ignore_robots, keep_html=args.keep_html)


RESULT_FILES = ("pages.jsonl", "pages.jsonl.gz", "crawl.json", "findings.json")


def prepare_out_dir(path: str, force: bool) -> Path:
    """Return a usable output folder. Earlier results are kept unless --force is given."""
    folder = Path(path)
    if folder.exists() and not folder.is_dir():
        raise InputError(f"{path} is a file, not a folder")
    earlier = [folder / name for name in RESULT_FILES if (folder / name).exists()]
    if earlier and not force:
        raise InputError(f"{path} already holds {', '.join(item.name for item in earlier)}. Choose another --out-dir, or pass --force to replace it.")
    for item in earlier:
        item.unlink()
    return folder


# --------------------------------------------------------------------------- sitemap options

def add_sitemap_args(parser: argparse.ArgumentParser) -> None:
    """Add --site, --sitemap and --file, of which the user picks one."""
    group = parser.add_argument_group("sitemaps to read (choose one)")
    group.add_argument("--site", metavar="URL", help="find the sitemaps of this site through robots.txt and common names")
    group.add_argument("--sitemap", action="append", metavar="URL", help="read this sitemap or sitemap index; repeatable")
    group.add_argument("--file", metavar="FILE", help="read a local sitemap file (needs --base-url)")
    group.add_argument("--base-url", metavar="URL", help="address the local file is, or will be, served from")
    group.add_argument("--max-files", type=positive_int, default=200, metavar="N", help="sitemap files to read at most (default: 200)")
    add_http_args(parser)


def load_sitemaps(args: argparse.Namespace) -> Tuple[SitemapCollection, Dict[str, Any], HttpClient]:
    """Read sitemaps according to the options from add_sitemap_args."""
    chosen = [name for name in ("site", "sitemap", "file") if getattr(args, name)]
    if len(chosen) != 1:
        raise InputError("choose exactly one of --site, --sitemap or --file")
    if args.file:
        if not args.base_url:
            raise InputError("--file needs --base-url, the address the sitemap is or will be served from")
        base = normalize_all([args.base_url], "--base-url")[0]
        try:
            data = Path(args.file).read_bytes()
        except OSError as exc:
            raise InputError(f"cannot read {args.file}: {exc}") from exc
        return SitemapCollection([parse_sitemap(data, base)]), {"file": args.file, "site": base}, client_from_args(args, base)
    if args.sitemap:
        seeds = normalize_all(args.sitemap, "--sitemap")
        client = client_from_args(args, seeds[0])
        return collect_sitemaps(client, seeds, args.max_files), {"sitemaps": seeds, "site": seeds[0]}, client
    site = normalize_all([args.site], "--site")[0]
    client = client_from_args(args, site)
    home = client.fetch_follow(site)
    if home.status is None:
        raise ToolError(f"cannot reach {site}: {home.error}")
    return discover_sitemaps(client, home.url, load_robots(client, home.url), args.max_files), {"site": home.url}, client


def spread(items: Sequence[str], count: int) -> List[str]:
    """Take ``count`` items evenly spaced over the list, so a sample covers every section."""
    if count >= len(items):
        return list(items)
    return [items[index * len(items) // count] for index in range(count)]
