"""Access log parsing, crawler verification and crawl behaviour analysis.

A user agent string proves nothing: anyone can send "Googlebot". Requests are therefore
labelled "claimed" until the IP address is verified against a vendor's published ranges or
by reverse DNS followed by forward DNS.
"""
from __future__ import annotations

import argparse
import gzip
import ipaddress
import json
import re
import socket
import urllib.request
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, Iterable, Iterator, List, NamedTuple, Optional, Sequence, Set, Tuple
from urllib.parse import urlsplit

from .common import InputError, log
from .issues import make_issue
from .urls import param_categories, top_directory, try_normalize

Rows = List[Dict[str, Any]]

_COMBINED = re.compile(
    r'^(?:(?P<vhost>[\w.-]+(?::\d+)?)\s+)?(?P<ip>[0-9a-fA-F:.]+)\s+\S+\s+\S+\s+\[(?P<time>[^\]]+)\]\s+'
    r'"(?P<request>(?:[^"\\]|\\.)*)"\s+(?P<status>\d{3})\s+(?P<bytes>\d+|-)'
    r'(?:\s+"(?P<referrer>(?:[^"\\]|\\.)*)"\s+"(?P<agent>(?:[^"\\]|\\.)*)")?')
_REQUEST = re.compile(r"^([A-Z]+)\s+(\S+)(?:\s+HTTP/[\d.]+)?$")
_JSON_KEYS = {
    "ip": ("ClientIP", "client_ip", "remote_addr", "clientip", "ip", "remote_ip", "c-ip", "httpRequest.remoteIp"),
    "time": ("EdgeStartTimestamp", "time", "timestamp", "@timestamp", "time_iso8601", "time_local", "datetime"),
    "path": ("ClientRequestURI", "request_uri", "uri", "path", "url", "httpRequest.requestUrl"),
    "status": ("EdgeResponseStatus", "status", "status_code", "response_status", "sc-status", "httpRequest.status"),
    "agent": ("ClientRequestUserAgent", "http_user_agent", "user_agent", "userAgent", "agent", "httpRequest.userAgent"),
    "host": ("ClientRequestHost", "host", "http_host", "server_name"),
    "method": ("ClientRequestMethod", "method", "request_method", "httpRequest.requestMethod"),
}

# (label, network, pattern). First match wins, so specific tokens come before general ones. Google
# runs its search crawlers, special-case crawlers and user-triggered fetchers from separate
# networks, so each group is verified against its own.
BOTS: Tuple[Tuple[str, str, "re.Pattern[str]"], ...] = tuple((name, vendor, re.compile(pattern, re.I)) for name, vendor, pattern in (
    ("Googlebot-Image", "google", r"Googlebot-Image"), ("Googlebot-Video", "google", r"Googlebot-Video"),
    ("Googlebot-News", "google", r"Googlebot-News"), ("AdsBot-Google", "google-special", r"AdsBot-Google"),
    ("Mediapartners-Google", "google-special", r"Mediapartners-Google"), ("Google-InspectionTool", "google", r"Google-InspectionTool"),
    ("Storebot-Google", "google-special", r"Storebot-Google"), ("GoogleOther", "google", r"GoogleOther"),
    ("Google user-triggered fetcher", "google-fetcher",
     r"FeedFetcher-Google|Google-Read-Aloud|Google-Site-Verification|GoogleProducer|APIs-Google|Chrome-Lighthouse|GoogleImageProxy|Google-Agent|AppEngine-Google"),
    ("Googlebot smartphone", "google", r"Android.*Googlebot/|Mobile.*Googlebot/"), ("Googlebot desktop", "google", r"Googlebot"),
    ("Bingbot", "bing", r"bingbot"), ("BingPreview", "bing", r"BingPreview"), ("AdIdxBot", "bing", r"adidxbot"),
    ("OAI-SearchBot", "openai", r"OAI-SearchBot"), ("GPTBot", "openai", r"GPTBot"), ("ChatGPT-User", "openai", r"ChatGPT-User"),
    ("Claude-SearchBot", "anthropic", r"Claude-SearchBot"), ("Claude-User", "anthropic", r"Claude-User"), ("ClaudeBot", "anthropic", r"ClaudeBot"),
    ("Perplexity-User", "perplexity", r"Perplexity-User"), ("PerplexityBot", "perplexity", r"PerplexityBot"), ("Applebot", "apple", r"Applebot"),
    ("YandexBot", "yandex", r"YandexBot|YandexMobileBot"), ("Baiduspider", "baidu", r"Baiduspider"), ("DuckDuckBot", "duckduckgo", r"DuckDuckBot"),
    ("Meta crawler", "meta", r"meta-externalagent|facebookexternalhit"), ("Amazonbot", "amazon", r"Amazonbot"), ("Bytespider", "bytedance", r"Bytespider"),
    ("CCBot", "commoncrawl", r"CCBot"), ("AhrefsBot", "ahrefs", r"AhrefsBot"), ("SemrushBot", "semrush", r"SemrushBot"), ("MJ12bot", "majestic", r"MJ12bot"),
    ("Other bot", "other", r"bot\b|crawler|spider|slurp|python-requests|curl/|wget/|scrapy|headless")))

# Host name endings each vendor documents for reverse DNS. Vendors not listed publish IP ranges instead.
# A plain googleusercontent.com name proves nothing: Google Cloud customers get those as well.
DNS_SUFFIXES: Dict[str, Tuple[str, ...]] = {
    "google": (".googlebot.com",), "google-special": (".google.com",), "google-fetcher": (".gae.googleusercontent.com", ".google.com"), "bing": (".search.msn.com",), "apple": (".applebot.apple.com",)}
GOOGLE_RANGES = "https://developers.google.com/static/crawling/ipranges/"
RANGE_URLS: Dict[str, Tuple[str, ...]] = {
    "google": (GOOGLE_RANGES + "common-crawlers.json",),
    "google-special": (GOOGLE_RANGES + "special-crawlers.json",),
    "google-fetcher": tuple(GOOGLE_RANGES + name for name in
                            ("user-triggered-fetchers.json", "user-triggered-fetchers-google.json", "user-triggered-agents.json")),
    "openai": ("https://openai.com/searchbot.json", "https://openai.com/gptbot.json", "https://openai.com/chatgpt-user.json"),
    "anthropic": ("https://claude.com/crawling/bots.json",),
    "perplexity": ("https://www.perplexity.ai/perplexitybot.json", "https://www.perplexity.ai/perplexity-user.json"),
}
NETWORKS = tuple(sorted({vendor for _, vendor, _ in BOTS} - {"other"}))
# Resolver errors meaning "no such name" on Linux and Windows. Anything else is a failed lookup, not a finding.
NO_SUCH_NAME = {1, 4, 11001, 11004, socket.EAI_NONAME}
# Google revisits many healthy pages less than weekly, so a short log cannot show neglect.
ENOUGH_DAYS = 14
STATIC_FILE = re.compile(r"\.(css|m?js|png|jpe?g|gif|webp|avif|svg|ico|woff2?|ttf|eot|map|mp4|webm|pdf)$", re.I)


class Hit(NamedTuple):
    """One request from a log file."""

    ip: str
    time: Optional[datetime]
    method: str
    path: str
    status: int
    agent: str
    host: Optional[str] = None


@lru_cache(maxsize=10_000)
def identify(agent: str) -> Optional[Tuple[str, str]]:
    """Return (bot label, vendor) claimed by a user agent, or None for a browser."""
    for name, vendor, pattern in BOTS:
        if pattern.search(agent):
            return name, vendor
    return None


# --------------------------------------------------------------------------- parsing

def _parse_time(text: str) -> Optional[datetime]:
    text = text.strip()
    try:
        return datetime.strptime(text, "%d/%b/%Y:%H:%M:%S %z")
    except ValueError:
        pass
    if re.fullmatch(r"\d{10}(\.\d+)?|\d{13}|\d{16}|\d{19}", text):
        number = float(text)
        return datetime.fromtimestamp(number / (10 ** max(0, len(text.split(".")[0]) - 10)), tz=timezone.utc)
    try:
        parsed = datetime.fromisoformat(re.sub(r"\.\d+", "", text).replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _parse_combined(line: str) -> Optional[Hit]:
    match = _COMBINED.match(line)
    if not match:
        return None
    request = _REQUEST.match(match.group("request"))
    # A malformed request line (a TLS handshake on port 80, for instance) is a real log entry without a path.
    method, path = request.groups() if request else ("-", "-")
    return Hit(match.group("ip"), _parse_time(match.group("time")), method, path, int(match.group("status")), match.group("agent") or "", match.group("vhost"))


def _lookup(data: Dict[str, Any], names: Sequence[str]) -> Any:
    for name in names:
        value: Any = data
        for part in ([name] if name in data else name.split(".")):
            value = value.get(part) if isinstance(value, dict) else None
        if value not in (None, ""):
            return value
    return None


def _parse_json(line: str) -> Optional[Hit]:
    try:
        data = json.loads(line)
    except json.JSONDecodeError:
        return None
    values = {key: _lookup(data, names) for key, names in _JSON_KEYS.items()} if isinstance(data, dict) else {}
    if not values.get("ip") or not values.get("path") or not values.get("status"):
        return None
    try:
        status = int(values["status"])
    except (TypeError, ValueError):
        return None
    path = str(values["path"])
    if path.startswith("http"):
        parts = urlsplit(path)
        path = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
    return Hit(str(values["ip"]), _parse_time(str(values["time"] or "")), str(values["method"] or "GET"), path, status, str(values["agent"] or ""),
               str(values["host"]) if values["host"] else None)


class LogReader:
    """Read log files line by line and count what could not be parsed."""

    def __init__(self) -> None:
        self.lines = self.parsed = 0
        self.unparsed_examples: List[str] = []
        self._fields: List[str] = []

    def _parse_w3c(self, line: str) -> Optional[Hit]:
        """W3C extended format, as written by IIS and CloudFront."""
        values = dict(zip(self._fields, line.split("\t") if "\t" in line else line.split(" ")))
        try:
            query = values.get("cs-uri-query", "-")
            path = values["cs-uri-stem"] + ("" if query in ("-", "") else "?" + query)
            agent = values.get("cs(User-Agent)", "-")
            # IIS writes spaces as plus signs; CloudFront percent-encodes them.
            agent = agent.replace("%20", " ").replace("%2520", " ") if "%20" in agent or "%25" in agent else agent.replace("+", " ")
            return Hit(values["c-ip"], _parse_time(f"{values['date']}T{values['time']}"), values.get("cs-method", "GET"), path,
                       int(values["sc-status"]), agent, values.get("cs-host") or values.get("cs(Host)"))
        except (KeyError, ValueError):
            return None

    def parse_line(self, line: str) -> Optional[Hit]:
        line = line.rstrip("\r\n")
        if not line.strip():
            return None
        if line.startswith("#"):
            if line.startswith("#Fields:"):
                self._fields = line[8:].split()
            return None
        self.lines += 1
        hit = _parse_json(line) if line.startswith("{") else self._parse_w3c(line) if self._fields else _parse_combined(line)
        if hit is None:
            if len(self.unparsed_examples) < 5:
                self.unparsed_examples.append(line[:200])
            return None
        self.parsed += 1
        return hit

    def read(self, paths: Iterable[str]) -> Iterator[Hit]:
        for name in paths:
            path = Path(name)
            if not path.is_file():
                raise InputError(f"log file not found: {name}")
            self._fields = []
            opener = gzip.open if path.suffix.lower() == ".gz" else open
            try:
                with opener(path, "rt", encoding="utf-8", errors="replace") as handle:
                    for line in handle:
                        hit = self.parse_line(line)
                        if hit:
                            yield hit
            except (OSError, EOFError) as exc:
                raise InputError(f"cannot read {name}: {exc}") from exc


# --------------------------------------------------------------------------- verification

class Verifier:
    """Decide whether an IP address belongs to the vendor a user agent claims."""

    def __init__(self, ranges: Optional[Dict[str, List[Any]]] = None, use_dns: bool = False) -> None:
        self.ranges = ranges or {}
        self.use_dns = use_dns
        self.notes: List[str] = []
        self._cache: Dict[Tuple[str, str], Tuple[str, str]] = {}

    def verify(self, ip: str, vendor: str) -> Tuple[str, str]:
        """Return (result, how). Result is verified, spoofed or unverified."""
        key = (ip, vendor)
        if key not in self._cache:
            self._cache[key] = self._check(ip, vendor)
        return self._cache[key]

    def _check(self, ip: str, vendor: str) -> Tuple[str, str]:
        try:
            address = ipaddress.ip_address(ip)
        except ValueError:
            return "unverified", "not an IP address"
        networks = self.ranges.get(vendor)
        if networks and any(address in network for network in networks if network.version == address.version):
            return "verified", "published IP range"
        if self.use_dns and vendor in DNS_SUFFIXES:
            return verify_dns(ip, DNS_SUFFIXES[vendor])
        if networks:
            return "spoofed", "outside the published IP ranges"
        return "unverified", "no IP ranges loaded and DNS checks are off"

    def warm(self, pairs: Iterable[Tuple[str, str]], workers: int = 16) -> None:
        """Resolve many addresses in parallel. DNS timeouts would make this slow one by one."""
        todo = [pair for pair in dict.fromkeys(pairs) if pair not in self._cache]
        with ThreadPoolExecutor(max_workers=workers) as pool:
            for pair, result in zip(todo, pool.map(lambda item: self._check(*item), todo)):
                self._cache[pair] = result


def verify_dns(ip: str, suffixes: Sequence[str]) -> Tuple[str, str]:
    """Reverse DNS, check the domain, then forward DNS back to the same address."""
    try:
        host = socket.gethostbyaddr(ip)[0].rstrip(".").lower()
    except (socket.herror, socket.gaierror) as exc:
        if exc.errno in NO_SUCH_NAME:
            return "spoofed", "no reverse DNS record"
        return "unverified", f"DNS lookup failed: {exc.strerror or exc}"
    except OSError as exc:
        return "unverified", f"DNS lookup failed: {exc}"
    if not host.endswith(tuple(suffixes)):
        return "spoofed", f"reverse DNS is {host}"
    try:
        addresses = {str(ipaddress.ip_address(info[4][0])) for info in socket.getaddrinfo(host, None)}
    except OSError as exc:
        return "unverified", f"{host} did not resolve: {exc}"
    if str(ipaddress.ip_address(ip)) in addresses:
        return "verified", f"DNS: {host}"
    return "spoofed", f"{host} does not resolve back to {ip}"


def parse_ranges(data: Any) -> List[Any]:
    """Read the JSON format Google, OpenAI, Anthropic and Perplexity share: prefixes with ipv4Prefix or ipv6Prefix."""
    networks = []
    for item in (data.get("prefixes") if isinstance(data, dict) else None) or []:
        prefix = item.get("ipv4Prefix") or item.get("ipv6Prefix") if isinstance(item, dict) else None
        if prefix:
            try:
                networks.append(ipaddress.ip_network(prefix, strict=False))
            except ValueError:
                log.warning("skipped an invalid IP prefix: %r", prefix)
    if not networks:
        raise InputError("the IP range file contains no usable prefixes")
    return networks


def add_verification_args(parser: argparse.ArgumentParser) -> None:
    """Options that prove or disprove a claimed crawler."""
    group = parser.add_argument_group("crawler verification")
    group.add_argument("--dns", action="store_true", help="verify by reverse and forward DNS (Google, Bing, Apple)")
    group.add_argument("--fetch-ranges", action="store_true", help="download the IP ranges that Google, OpenAI, Anthropic and Perplexity publish")
    group.add_argument("--ranges", action="append", default=[], metavar="NAME=FILE",
                       help=f"saved IP range file (JSON) for a network, for example google=common-crawlers.json; repeatable. Names: {', '.join(NETWORKS)}")


def make_verifier(args: argparse.Namespace) -> Verifier:
    """Build a verifier from the options of add_verification_args."""
    ranges: Dict[str, List[Any]] = defaultdict(list)
    notes = []
    for item in args.ranges:
        name, _, path = item.partition("=")
        if name not in NETWORKS or not path:
            raise InputError(f"--ranges expects NAME=FILE with one of these names: {', '.join(NETWORKS)}; got {item!r}")
        try:
            ranges[name] += parse_ranges(json.loads(Path(path).read_text(encoding="utf-8")))
        except (OSError, ValueError) as exc:
            raise InputError(f"cannot read IP ranges from {path}: {exc}") from exc
    for name, urls in RANGE_URLS.items() if args.fetch_ranges else ():
        try:
            ranges[name] += [network for url in urls for network in parse_ranges(_download(url))]
        except (OSError, ValueError, InputError) as exc:
            # A partly loaded list would brand genuine crawlers as spoofed, so the whole network stays unverified.
            notes.append(f"The IP ranges for {name} could not be loaded ({exc}), so those crawlers were not verified by range.")
            log.warning(notes[-1])
    verifier = Verifier({name: networks for name, networks in ranges.items() if networks}, use_dns=args.dns)
    verifier.notes = notes
    return verifier


def _download(url: str) -> Any:
    request = urllib.request.Request(url, headers={"User-Agent": "tseo-toolkit"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read(10_000_000).decode("utf-8"))


# --------------------------------------------------------------------------- analysis

@dataclass
class BotStats:
    """Aggregates for one crawler."""

    hits: int = 0
    verification: Counter = field(default_factory=Counter)
    statuses: Counter = field(default_factory=Counter)
    days: Counter = field(default_factory=Counter)
    directories: Counter = field(default_factory=Counter)
    paths: Counter = field(default_factory=Counter)
    errors: Counter = field(default_factory=Counter)
    kinds: Counter = field(default_factory=Counter)
    ips: Set[str] = field(default_factory=set)
    last_seen: Dict[str, datetime] = field(default_factory=dict)


def request_kind(path: str) -> str:
    """Classify a request for the crawl waste overview."""
    parts = urlsplit(path)
    if STATIC_FILE.search(parts.path):
        return "static file"
    if parts.query:
        kinds = set(param_categories("https://example.com" + path if path.startswith("/") else path).values())
        for kind in ("action", "session", "sort", "filter", "search", "tracking", "view", "pagination"):
            if kind in kinds:
                return f"{kind} parameter"
        return "other parameter"
    return "clean URL"


def analyze_hits(hits: Iterable[Hit], verifier: Verifier, spoof_label: str = " (spoofed)") -> Tuple[Dict[str, BotStats], Dict[str, Any]]:
    """Aggregate requests per crawler. Spoofed requests are kept apart so they cannot distort the real bot's numbers."""
    stats: Dict[str, BotStats] = defaultdict(BotStats)
    first = last = None
    total = browsers = 0
    claims: List[Tuple[Hit, str, str]] = []  # only crawler requests are kept in memory
    for hit in hits:
        total += 1
        if hit.time:
            first = hit.time if first is None or hit.time < first else first
            last = hit.time if last is None or hit.time > last else last
        claimed = identify(hit.agent)
        if claimed is None:
            browsers += 1
            continue
        claims.append((hit, *claimed))
    verifier.warm((hit.ip, vendor) for hit, _, vendor in claims if vendor != "other")
    for hit, name, vendor in claims:
        result, _ = verifier.verify(hit.ip, vendor) if vendor != "other" else ("unverified", "")
        item = stats[name + (spoof_label if result == "spoofed" else "")]
        item.hits += 1
        item.verification[result] += 1
        item.statuses[hit.status] += 1
        item.ips.add(hit.ip)
        if hit.time:
            item.days[hit.time.date().isoformat()] += 1
            if hit.path not in item.last_seen or hit.time > item.last_seen[hit.path]:
                item.last_seen[hit.path] = hit.time
        if hit.path.startswith("/"):
            item.directories[top_directory("https://example.com" + hit.path)] += 1
        item.paths[hit.path] += 1
        item.kinds[request_kind(hit.path)] += 1
        if hit.status >= 400:
            item.errors[(hit.path, hit.status)] += 1
    return dict(stats), {"requests": total, "not_identified_as_bots": browsers, "first_request": first, "last_request": last}


def bot_rows(stats: Dict[str, BotStats]) -> Rows:
    """One overview row per crawler."""
    rows = []
    for name, item in stats.items():
        groups = Counter(f"{status // 100}xx" for status in item.statuses.elements())
        rows.append({"crawler": name, "requests": item.hits, "ips": len(item.ips), "days": len(item.days),
                     "verified": item.verification["verified"], "unverified": item.verification["unverified"],
                     **{group: groups.get(group, 0) for group in ("2xx", "3xx", "4xx", "5xx")},
                     "parameter_urls": sum(count for kind, count in item.kinds.items() if "parameter" in kind)})
    return sorted(rows, key=lambda row: -row["requests"])


def _merge(stats: Dict[str, BotStats], names: Sequence[str]) -> BotStats:
    merged = BotStats()
    for name in names:
        item = stats.get(name)
        if item is None:
            continue
        merged.hits += item.hits
        for attribute in ("verification", "statuses", "days", "directories", "paths", "errors", "kinds"):
            getattr(merged, attribute).update(getattr(item, attribute))
        for path, when in item.last_seen.items():
            merged.last_seen[path] = max(when, merged.last_seen.get(path, when))
    return merged


def analyze_googlebot(stats: Dict[str, BotStats], *, important: Sequence[str] = (), site: str = "https://example.com",
                      crawled: Optional[Dict[str, Dict[str, Any]]] = None) -> Tuple[Rows, List[Dict[str, Any]], List[str]]:
    """Diagnose Googlebot's requests. Returns (coverage rows for important URLs, issues, notes)."""
    google = _merge(stats, ("Googlebot smartphone", "Googlebot desktop"))
    notes, issues, rows = [], [], []
    if not google.hits:
        return rows, issues, ["No Googlebot requests in these logs. Check that the files cover the right host, period and server, and that a CDN does not answer first."]
    confirmed = google.verification["verified"] == google.hits
    evidence_class = "verified" if confirmed else "potential"
    if not confirmed:
        notes.append(f"{google.hits - google.verification['verified']} of {google.hits} Googlebot requests are claimed by user agent only. "
                     "Conclusions about Googlebot stay provisional until the addresses are verified.")

    def full(path: str) -> str:
        return try_normalize(path, site) or site

    errors = [((path, status), count) for (path, status), count in google.errors.most_common() if status >= 500 or status == 429]
    if errors:
        failed = sum(count for _, count in errors)
        issues.append(make_issue("log_server_errors", [full(path) for (path, _), _ in errors], total=len(google.paths), evidence_class=evidence_class, source="access logs",
                                 reach_basis=(failed, google.hits), detail=f"{failed} of {google.hits} Googlebot requests ({failed / google.hits:.1%}) got 5xx or 429.",
                                 evidence=[{"url": full(path), "observed": f"HTTP {status}, {count} time(s)", "expected": "HTTP 200"} for (path, status), count in errors]))
    share = sum(count for kind, count in google.kinds.items() if "parameter" in kind) / google.hits
    if share >= 0.3 and google.hits >= 100:
        wasted = [path for path, _ in google.paths.most_common() if "parameter" in request_kind(path)]
        kinds = ", ".join(f"{kind} {count}" for kind, count in google.kinds.most_common() if "parameter" in kind)
        issues.append(make_issue("log_crawl_waste", [full(path) for path in wasted], total=len(google.paths), evidence_class=evidence_class, source="access logs", detail=f"{share:.0%} of Googlebot requests hit parameter URLs: {kinds}.",
                                 evidence=[{"url": full(path), "observed": f"{google.paths[path]} request(s), {request_kind(path)}", "expected": "crawling spent on unique pages"} for path in wasted[:25]]))
    missed = []
    period = len({day for item in stats.values() for day in item.days})
    for url in important:
        parts = urlsplit(url)
        path = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
        count, seen = google.paths.get(path, 0), google.last_seen.get(path)
        record = (crawled or {}).get(url)
        rows.append({"url": url, "googlebot_requests": count, "last_request": seen.isoformat() if seen else None,
                     "crawl_state": record["indexability"]["state"] if record else None, "inlinks": record.get("inlinks") if record else None, "depth": record.get("depth") if record else None})
        if not count:
            missed.append({"url": url, "observed": f"no Googlebot request in {period} day(s) of logs", "expected": "regular crawling of important pages"})
    if missed:
        issues.append(make_issue("log_important_not_crawled", [item["url"] for item in missed], total=len(important), evidence=missed, source="access logs",
                                 evidence_class="strongly_supported" if confirmed and period >= ENOUGH_DAYS else "potential"))
        if period < ENOUGH_DAYS:
            notes.append(f"The logs cover {period} day(s). Google may simply crawl some important pages less often than that.")
    spoofed = [name for name in stats if name.endswith("(spoofed)")]
    if spoofed:
        notes.append(f"{sum(stats[name].hits for name in spoofed)} request(s) used a crawler's name from an address outside its vendor's network: {', '.join(sorted(spoofed))}.")
    rows.sort(key=lambda row: (row["googlebot_requests"], row["url"]))
    return rows, issues, notes
