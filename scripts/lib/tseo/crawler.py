"""Polite breadth-first crawler that records every URL as its own page record.

Redirects are not followed inside a request. Each redirecting URL gets a record and its
target is queued, which is what makes chain, loop and link-to-redirect analysis possible.
"""
from __future__ import annotations

import concurrent.futures
import time
from collections import Counter, deque
from dataclasses import dataclass, field
from typing import Any, Callable, Deque, Dict, List, Optional, Sequence, Set, Tuple
from urllib.parse import urlsplit

from .common import ToolError, log, utc_now
from .links import compute_depths, count_inlinks
from .net import HttpClient
from .records import apply_html, build_record, classify
from .robots import RobotsState, load_robots
from .urls import (UrlError, has_repeated_segments, host_of, is_internal, normalize_url, param_categories, url_signature)

# After this many consecutive refusals the site is telling us to stop.
MAX_CONSECUTIVE_REFUSALS = 5
REFUSAL_STATUSES = {429, 503}
# A robots.txt Crawl-delay above this would make the crawl impractical; it is reported instead.
MAX_CRAWL_DELAY = 30.0
SKIP_EXTENSIONS = (".jpg", ".jpeg", ".png", ".gif", ".webp", ".avif", ".svg", ".ico", ".css", ".js", ".mjs", ".woff",
                   ".woff2", ".ttf", ".eot", ".mp4", ".webm", ".mp3", ".wav", ".zip", ".gz", ".rar", ".7z", ".exe",
                   ".dmg", ".apk", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".xml", ".json", ".rss")
MAX_URL_LENGTH = 2000
# Share of the page budget kept for sitemap URLs that no link led to, so orphans get checked
# even when the link crawl alone would use the whole budget.
SITEMAP_SHARE = 0.2


@dataclass
class CrawlConfig:
    """Limits and scope for one crawl."""

    max_pages: int = 200
    max_depth: int = 10
    concurrency: int = 4
    include_subdomains: bool = False
    # Variations of one parameterised path beyond this count add load without new information.
    max_per_pattern: int = 50
    include: Sequence[str] = ()
    exclude: Sequence[str] = ()
    crawl_agent: str = "TechnicalSEOArchitect"
    ignore_robots: bool = False
    keep_html: bool = False


@dataclass
class CrawlResult:
    """Records plus everything needed to judge how complete they are."""

    records: List[Dict[str, Any]] = field(default_factory=list)
    meta: Dict[str, Any] = field(default_factory=dict)


class Crawler:
    """Crawl one site within the limits of a CrawlConfig."""

    def __init__(self, client: HttpClient, config: CrawlConfig,
                 progress: Optional[Callable[[int, int], None]] = None) -> None:
        self.client = client
        self.config = config
        self.progress = progress
        self.records: Dict[str, Dict[str, Any]] = {}
        self.hosts: Set[str] = set()
        self.skipped: Counter = Counter()
        self.skipped_examples: Dict[str, List[str]] = {}
        self.robots: Dict[str, RobotsState] = {}
        self._queue: Deque[Tuple[str, int]] = deque()
        self._queued: Set[str] = set()
        self._sources: Dict[str, Set[str]] = {}
        self._found_on: Dict[str, str] = {}
        self._patterns: Counter = Counter()
        self._refusals = 0
        self.aborted: Optional[str] = None

    # ------------------------------------------------------------------ robots and scope

    def robots_for(self, url: str) -> RobotsState:
        origin = "{0.scheme}://{0.netloc}".format(urlsplit(url))
        if origin not in self.robots:
            state = load_robots(self.client, origin)
            self.robots[origin] = state
            delay = state.robots.crawl_delay(self.config.crawl_agent)
            if delay and delay > self.client.throttle.delay:
                applied = min(delay, MAX_CRAWL_DELAY)
                log.warning("robots.txt asks for a crawl delay of %gs; using %gs", delay, applied)
                self.client.throttle.delay = applied
        return self.robots[origin]

    def _skip(self, reason: str, url: str) -> None:
        self.skipped[reason] += 1
        examples = self.skipped_examples.setdefault(reason, [])
        if len(examples) < 5:
            examples.append(url)

    def _scope_problem(self, url: str) -> Optional[str]:
        parts = urlsplit(url)
        path = parts.path.lower()
        if not is_internal(url, self.hosts, self.config.include_subdomains):
            return "external"
        if path.endswith(SKIP_EXTENSIONS):
            return "not a page (file extension)"
        if len(url) > MAX_URL_LENGTH:
            return "URL longer than 2,000 characters"
        if self.config.include and not any(text in url for text in self.config.include):
            return "outside --include"
        if any(text in url for text in self.config.exclude):
            return "matched --exclude"
        if "action" in param_categories(url).values():
            return "action parameter (never requested)"
        if any(word in path for word in ("/logout", "/log-out", "/signout", "/wp-login", "/wp-admin", "/cart/add")):
            return "account or action path (never requested)"
        if has_repeated_segments(parts.path):
            return "possible crawl trap (repeated path segments)"
        return None

    def enqueue(self, url: str, depth: int, source: str, found_on: Optional[str] = None) -> None:
        """Queue a URL if it is in scope and new. Every refusal is counted with its reason."""
        self._sources.setdefault(url, set()).add(source)
        if found_on:
            self._found_on.setdefault(url, found_on)
        if url in self._queued:
            return
        self._queued.add(url)
        problem = self._scope_problem(url)
        if problem:
            if problem != "external":
                self._skip(problem, url)
            return
        if depth > self.config.max_depth:
            self._skip(f"deeper than {self.config.max_depth} clicks", url)
            return
        if urlsplit(url).query:
            pattern = f"{host_of(url)}{urlsplit(url).path}?{url_signature(url).partition('?')[2]}"
            self._patterns[pattern] += 1
            if self._patterns[pattern] > self.config.max_per_pattern:
                self._skip(f"more than {self.config.max_per_pattern} variations of one parameter pattern", url)
                return
        self._queue.append((url, depth))

    # ------------------------------------------------------------------ crawling

    def _visit(self, url: str) -> Dict[str, Any]:
        robots = self.robots_for(url)
        if not self.config.ignore_robots:
            decision = robots.check(url, self.config.crawl_agent)
            if not decision.allowed:
                google = robots.check(url, "Googlebot")
                return {"url": url, "status": None, "not_fetched": f"robots.txt: {decision.explain()}",
                        "error": None, "headers": {}, "x_robots_tag": [], "canonicals": [], "hreflang": [],
                        "robots": {"googlebot_allowed": google.allowed, "explanation": google.explain()}}
        return build_record(self.client.fetch(url), robots=robots, keep_html=self.config.keep_html)

    def crawl(self, start_url: str, extra_seeds: Sequence[str] = ()) -> CrawlResult:
        """Crawl by following links from ``start_url``, then visit extra seeds such as sitemap URLs.

        Links come first because they show the site as a crawler discovers it. When the
        budget cannot hold every extra seed, an even sample across the list is taken.
        """
        started, started_at = time.monotonic(), utc_now()
        start = normalize_url(start_url)
        entry = self.client.fetch_follow(start)
        if entry.status is None:
            raise ToolError(f"cannot reach {start}: {entry.error}")
        # The site may live on another host, for example example.com redirecting to www.example.com.
        self.hosts = {host_of(start), host_of(entry.url)}
        home = entry.url
        self.enqueue(start, 0, "start")
        if home != start:
            self.enqueue(home, 0, "redirect", start)
        # Load robots.txt once before the workers start, so a crawl delay applies from the first request.
        self.robots_for(home)
        reserve = min(len(extra_seeds), int(self.config.max_pages * SITEMAP_SHARE))
        self._run_workers(self.config.max_pages - reserve)
        for url in extra_seeds:
            self._sources.setdefault(url, set()).add("sitemap")
        if extra_seeds and not self.aborted:
            waiting, self._queue = self._queue, deque()
            unseen = [url for url in extra_seeds if url not in self._queued]
            room = max(1, self.config.max_pages - len(self.records))
            step = max(1, len(unseen) // room)
            for url in [*unseen[::step], *unseen]:
                self.enqueue(url, 0, "sitemap")
            self._queue.extend(waiting)
            self._run_workers(self.config.max_pages)
        records = list(self.records.values())
        self._finalize(records, home)
        limit_hit = bool(self._queue) and not self.aborted
        return CrawlResult(records, {
            "tool": "crawl_site", "start_url": start, "home_url": home, "entry_chain": [hop.as_dict() for hop in entry.hops],
            "hosts": sorted(self.hosts), "started_at": started_at, "finished_at": utc_now(),
            "duration_seconds": round(time.monotonic() - started, 1), "pages": len(records),
            "complete": not limit_hit and not self.aborted, "limit_reached": limit_hit, "aborted": self.aborted,
            "urls_still_queued": len(self._queue), "skipped": dict(self.skipped),
            "skipped_examples": self.skipped_examples, "seeded_from_sitemap": len(extra_seeds),
            "config": {"max_pages": self.config.max_pages, "max_depth": self.config.max_depth, "max_per_pattern": self.config.max_per_pattern,
                       "include": list(self.config.include), "exclude": list(self.config.exclude),
                       "concurrency": self.config.concurrency, "delay": self.client.throttle.delay,
                       "include_subdomains": self.config.include_subdomains, "ignore_robots": self.config.ignore_robots,
                       "user_agent": self.client.user_agent},
            "robots": {origin: {"status": state.status, "availability": state.availability, "detail": state.detail,
                                "sitemaps": [value for value, _ in state.robots.sitemaps]}
                       for origin, state in self.robots.items()},
        })

    def _run_workers(self, limit: int) -> None:
        workers = max(1, self.config.concurrency)
        pending: Dict[concurrent.futures.Future, Tuple[str, int]] = {}
        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
            while (self._queue or pending) and not self.aborted:
                while self._queue and len(pending) < workers and \
                        len(self.records) + len(pending) < limit:
                    url, depth = self._queue.popleft()
                    pending[pool.submit(self._visit, url)] = (url, depth)
                if not pending:
                    break
                done, _ = concurrent.futures.wait(pending, return_when=concurrent.futures.FIRST_COMPLETED)
                for future in done:
                    url, depth = pending.pop(future)
                    try:
                        record = future.result()
                    except Exception as exc:  # noqa: BLE001 - one bad page must not end the crawl
                        log.error("%s: %s: %s", url, type(exc).__name__, exc)
                        record = {"url": url, "status": None, "headers": {}, "x_robots_tag": [], "canonicals": [],
                                  "hreflang": [], "robots": None,
                                  "error": {"type": "parser_error", "message": f"{type(exc).__name__}: {exc}"}}
                    self._store(record, depth)
            for future in pending:
                future.cancel()

    def _store(self, record: Dict[str, Any], depth: int) -> None:
        url = record["url"]
        record["crawl_depth"] = depth
        self.records[url] = record
        if self.progress:
            self.progress(len(self.records), len(self._queue))
        refused = record.get("status") in REFUSAL_STATUSES or \
            (record.get("error") or {}).get("type") in ("timeout", "connection")
        self._refusals = self._refusals + 1 if refused else 0
        if self._refusals >= MAX_CONSECUTIVE_REFUSALS:
            self.aborted = (f"stopped after {self._refusals} consecutive refusals or timeouts "
                            f"(last: {record.get('status') or record['error']['type']}) to avoid adding load")
            log.warning(self.aborted)
            return
        if record.get("redirect_to"):
            self.enqueue(record["redirect_to"], depth, "redirect", url)
        refresh = (record.get("meta_refresh") or {}).get("url")
        if refresh:
            self.enqueue(refresh, depth, "meta-refresh", url)
        for link in record.get("links") or []:
            if link["url"] and not link["noscript"]:
                self.enqueue(link["url"], depth + 1, "link", url)

    def _finalize(self, records: List[Dict[str, Any]], home: str) -> None:
        for record in records:
            for link in record.get("links") or []:
                link["internal"] = bool(link["url"]) and is_internal(link["url"], self.hosts,
                                                                     self.config.include_subdomains)
        inlinks = count_inlinks(records)
        depths = compute_depths(records, home)
        for record in records:
            record["sources"] = sorted(self._sources.get(record["url"], ()))
            record["found_on"] = self._found_on.get(record["url"])
            record["inlinks"] = inlinks.get(record["url"], 0)
            record["depth"] = depths.get(record["url"])
            record["indexability"] = classify(record)


def fetch_records(client: HttpClient, urls: Sequence[str], *, concurrency: int = 4, check_robots: bool = True,
                  keep_html: bool = False) -> List[Dict[str, Any]]:
    """Build records for specific URLs without crawling. Order is preserved.

    Unlike the crawler this requests exactly what was asked for, so a URL blocked by
    robots.txt is still fetched and the block is reported in the record.
    """
    states: Dict[str, RobotsState] = {}
    if check_robots:
        for url in urls:
            try:
                parts = urlsplit(normalize_url(url))
            except UrlError:
                continue
            origin = f"{parts.scheme}://{parts.netloc}"
            if origin not in states:
                states[origin] = load_robots(client, origin)

    def visit(url: str) -> Dict[str, Any]:
        result = client.fetch(url)
        state = states.get("{0.scheme}://{0.netloc}".format(urlsplit(result.url)))
        record = build_record(result, robots=state, keep_html=keep_html)
        hosts = {host_of(result.url)}
        for link in record.get("links") or []:
            link["internal"] = bool(link["url"]) and is_internal(link["url"], hosts)
        record["indexability"] = classify(record)
        return record

    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, concurrency)) as pool:
        return list(pool.map(visit, urls))


def record_from_html(html: str, url: str, status: int = 200) -> Dict[str, Any]:
    """Build a record from HTML text, for saved files and rendered DOM snapshots."""
    record: Dict[str, Any] = {
        "url": normalize_url(url), "fetched_at": utc_now(), "status": status, "error": None, "headers": {},
        "content_type": "text/html", "bytes": len(html.encode("utf-8", "replace")), "x_robots_tag": [],
        "redirect_to": None, "robots": None, "canonicals": [], "hreflang": [], "elapsed_ms": None,
    }
    apply_html(record, html, record["url"])
    hosts = {host_of(record["url"])}
    for link in record["links"]:
        link["internal"] = bool(link["url"]) and is_internal(link["url"], hosts)
    record["indexability"] = classify(record)
    return record
