"""Sitemap discovery, parsing and structural validation (XML, index, RSS, Atom, text, gzip)."""
from __future__ import annotations

import gzip
import io
import re
import xml.etree.ElementTree as ET
import zlib
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from html import unescape
from typing import Any, Dict, List, Optional, Sequence, Set
from urllib.parse import urlsplit

from .common import log
from .net import HttpClient
from .robots import RobotsState
from .urls import UrlError, bare_host, host_of, normalize_url

MAX_URLS = 50_000
MAX_BYTES = 50 * 1024 * 1024
COMMON_PATHS = ("/sitemap.xml", "/sitemap_index.xml", "/sitemap-index.xml", "/wp-sitemap.xml", "/sitemap.txt")
_W3C_DATETIME = re.compile(
    r"^\d{4}(-(0[1-9]|1[0-2])(-(0[1-9]|[12]\d|3[01])(T([01]\d|2[0-3]):[0-5]\d(:[0-5]\d(\.\d+)?)?"
    r"(Z|[+-]([01]\d|2[0-3]):[0-5]\d))?)?)?$")


@dataclass
class SitemapEntry:
    """One URL listed in a sitemap."""

    url: str
    raw: str
    lastmod: Optional[str] = None
    hreflang: List[Dict[str, Any]] = field(default_factory=list)
    images: int = 0
    videos: int = 0
    sitemap: str = ""


@dataclass
class SitemapFile:
    """One sitemap document and everything found wrong with it."""

    url: str
    kind: str = "unknown"  # urlset, index, rss, atom, text, invalid
    status: Optional[int] = None
    entries: List[SitemapEntry] = field(default_factory=list)
    children: List[str] = field(default_factory=list)
    bytes: int = 0
    findings: List[Dict[str, str]] = field(default_factory=list)
    error: Optional[str] = None

    def note(self, severity: str, code: str, message: str) -> None:
        self.findings.append({"severity": severity, "code": code, "message": message})


def _local(tag: Any) -> str:
    return str(tag).rsplit("}", 1)[-1].lower() if isinstance(tag, str) else ""


def valid_lastmod(value: str) -> bool:
    """True for a W3C datetime. A value with a time must also carry a timezone."""
    return bool(_W3C_DATETIME.match(value.strip()))


def parse_lastmod(value: Optional[str]) -> Optional[datetime]:
    """Convert a valid lastmod to an aware datetime, or None."""
    if not value or not valid_lastmod(value):
        return None
    text = value.strip().replace("Z", "+00:00")
    text = {4: text + "-01-01", 7: text + "-01"}.get(len(text), text)
    try:
        # Python before 3.11 accepts only 3 or 6 fractional digits, so drop the fraction.
        parsed = datetime.fromisoformat(re.sub(r"\.\d+", "", text))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def decompress(data: bytes, limit: int = MAX_BYTES + 1) -> bytes:
    """Decompress gzip data, stopping just past the sitemap size limit."""
    with gzip.GzipFile(fileobj=io.BytesIO(data)) as handle:
        return handle.read(limit)


def parse_sitemap(data: bytes, url: str, status: Optional[int] = 200) -> SitemapFile:
    """Parse sitemap bytes. Problems are recorded in ``findings``, never raised."""
    sitemap = SitemapFile(url=url, status=status)
    if data[:2] == b"\x1f\x8b":
        try:
            data = decompress(data)
        except (OSError, EOFError, zlib.error) as exc:
            sitemap.kind, sitemap.error = "invalid", f"corrupt gzip data: {exc}"
            sitemap.note("critical", "corrupt_gzip", sitemap.error)
            return sitemap
    sitemap.bytes = len(data)
    if len(data) > MAX_BYTES:
        sitemap.note("high", "too_large", f"Larger than the {MAX_BYTES // 1024 // 1024} MB uncompressed limit.")
    stripped = data.lstrip(b"\xef\xbb\xbf \t\r\n")
    if data[:1] in (b" ", b"\t", b"\r", b"\n"):
        sitemap.note("low", "leading_whitespace", "Whitespace before the XML declaration.")
    if not stripped:
        sitemap.kind, sitemap.error = "invalid", "empty file"
        sitemap.note("critical", "empty", "The sitemap is empty.")
        return sitemap
    if not stripped.startswith(b"<"):
        return _parse_text(sitemap, data)
    if re.match(rb"<(!doctype\s+html|html)", stripped, re.I):
        sitemap.kind, sitemap.error = "invalid", "an HTML page was returned instead of a sitemap"
        sitemap.note("critical", "html_content", "The URL returns an HTML page, not a sitemap.")
        return sitemap
    # Entity declarations have no use in a sitemap and allow memory-exhaustion attacks.
    if re.search(rb"<!(DOCTYPE|ENTITY)", data, re.I):
        sitemap.kind, sitemap.error = "invalid", "DOCTYPE or ENTITY declarations are not accepted"
        sitemap.note("critical", "doctype", sitemap.error)
        return sitemap
    try:
        root = ET.fromstring(stripped)
    except ET.ParseError as exc:
        return _recover_invalid_xml(sitemap, stripped, exc)
    kind = _local(root.tag)
    if kind == "sitemapindex":
        _parse_index(sitemap, root)
    elif kind == "urlset":
        _parse_urlset(sitemap, root)
    elif kind in ("rss", "rdf", "feed"):
        _parse_feed(sitemap, root, "atom" if kind == "feed" else "rss")
    else:
        sitemap.kind, sitemap.error = "invalid", f"unexpected root element <{kind}>"
        sitemap.note("critical", "wrong_root", f"Expected <urlset> or <sitemapindex>, found <{kind}>.")
        return sitemap
    if kind in ("urlset", "sitemapindex") and "sitemaps.org/schemas/sitemap/0.9" not in str(root.tag):
        sitemap.note("medium", "namespace", "Missing or wrong sitemap namespace (http://www.sitemaps.org/schemas/sitemap/0.9).")
    _check_entries(sitemap)
    return sitemap


def _add_entry(sitemap: SitemapFile, raw: str, lastmod: Optional[str]) -> Optional[SitemapEntry]:
    text = (raw or "").strip()
    if not re.match(r"^https?://", text, re.I):
        sitemap.note("high", "not_absolute", f"Not an absolute URL: {text[:120]!r}")
        return None
    try:
        entry = SitemapEntry(normalize_url(text), text, (lastmod or "").strip() or None, sitemap=sitemap.url)
    except UrlError as exc:
        sitemap.note("high", "invalid_url", str(exc))
        return None
    sitemap.entries.append(entry)
    return entry


def _parse_index(sitemap: SitemapFile, root: ET.Element) -> None:
    sitemap.kind = "index"
    for child in root:
        loc = next((node.text for node in child if _local(node.tag) == "loc" and node.text), None)
        if not loc:
            sitemap.note("high", "missing_loc", "A <sitemap> entry has no <loc>.")
            continue
        try:
            sitemap.children.append(normalize_url(loc))
        except UrlError as exc:
            sitemap.note("high", "invalid_url", str(exc))
    if len(sitemap.children) > MAX_URLS:
        sitemap.note("high", "too_many", f"{len(sitemap.children):,} sitemaps listed; the limit is {MAX_URLS:,}.")


def _parse_urlset(sitemap: SitemapFile, root: ET.Element) -> None:
    sitemap.kind = "urlset"
    for node in root:
        if _local(node.tag) != "url":
            continue
        values: Dict[str, str] = {}
        hreflang, images, videos = [], 0, 0
        for child in node:
            name = _local(child.tag)
            if name in ("loc", "lastmod") and "sitemap-image" not in str(child.tag):
                values.setdefault(name, child.text or "")
            elif name == "link" and "hreflang" in child.attrib:
                href = child.attrib.get("href", "").strip()
                try:
                    target: Optional[str] = normalize_url(href)
                    problem = None
                except UrlError as exc:
                    target, problem = None, str(exc)
                hreflang.append({"lang": child.attrib["hreflang"].strip(), "href": href, "url": target,
                                 "source": "sitemap", "in_head": True, "relative": target is None,
                                 "problem": problem, "media": None})
            elif name == "image":
                images += 1
            elif name == "video":
                videos += 1
        if "loc" not in values:
            sitemap.note("high", "missing_loc", "A <url> entry has no <loc>.")
            continue
        entry = _add_entry(sitemap, values["loc"], values.get("lastmod"))
        if entry:
            entry.hreflang, entry.images, entry.videos = hreflang, images, videos


def _parse_feed(sitemap: SitemapFile, root: ET.Element, kind: str) -> None:
    sitemap.kind = kind
    for node in root.iter():
        if _local(node.tag) not in ("item", "entry"):
            continue
        link = next((child for child in node if _local(child.tag) == "link"
                     and child.attrib.get("rel", "alternate") == "alternate"), None)
        if link is not None:
            updated = next((child.text for child in node if _local(child.tag) == "updated"), None)
            _add_entry(sitemap, link.attrib.get("href") or link.text or "", updated)


def _parse_text(sitemap: SitemapFile, data: bytes) -> SitemapFile:
    sitemap.kind = "text"
    lines = [line.strip() for line in data.decode("utf-8-sig", errors="replace").splitlines() if line.strip()]
    if not any(re.match(r"^https?://", line, re.I) for line in lines):
        sitemap.kind, sitemap.error = "invalid", "not XML and no URLs found"
        sitemap.note("critical", "not_a_sitemap", "The file is neither XML nor a list of URLs.")
        return sitemap
    for line in lines:
        _add_entry(sitemap, line, None)
    _check_entries(sitemap)
    return sitemap


def _recover_invalid_xml(sitemap: SitemapFile, data: bytes, exc: ET.ParseError) -> SitemapFile:
    """Report the XML error, and still list the URLs so the rest of the audit can use them."""
    sitemap.kind, sitemap.error = "invalid", f"invalid XML: {exc}"
    sitemap.note("critical", "invalid_xml", f"XML does not parse ({exc}). Search engines may reject the whole file.")
    text = data.decode("utf-8", errors="replace")
    if re.search(r"&(?!(amp|lt|gt|quot|apos|#\d+|#x[0-9a-fA-F]+);)", text):
        sitemap.note("critical", "unescaped_ampersand", "At least one '&' is not escaped as '&amp;'.")
    for raw in re.findall(r"<loc>\s*(.*?)\s*</loc>", text, re.S | re.I):
        _add_entry(sitemap, unescape(raw), None)
    return sitemap


def _check_entries(sitemap: SitemapFile) -> None:
    entries = sitemap.entries
    if sitemap.kind != "index" and not entries:
        sitemap.note("high", "no_urls", "The sitemap lists no usable URLs.")
    if len(entries) > MAX_URLS:
        sitemap.note("high", "too_many", f"{len(entries):,} URLs listed; the limit is {MAX_URLS:,} per file.")
    seen: Set[str] = set()
    duplicates = 0
    for entry in entries:
        duplicates += entry.url in seen
        seen.add(entry.url)
    if duplicates:
        sitemap.note("low", "duplicates", f"{duplicates} duplicate URL(s) in the file.")
    fragments = [entry.raw for entry in entries if "#" in entry.raw]
    if fragments:
        sitemap.note("medium", "fragments", f"{len(fragments)} URL(s) contain a #fragment, for example {fragments[0]}.")
    folder = urlsplit(sitemap.url).path.rsplit("/", 1)[0] + "/"
    outside = [entry.url for entry in entries
               if bare_host(host_of(entry.url)) == bare_host(host_of(sitemap.url))
               and not (urlsplit(entry.url).path or "/").startswith(folder)]
    if outside:
        sitemap.note("low", "outside_scope",
                     f"{len(outside)} URL(s) sit above the sitemap's folder. That is only valid when the sitemap is "
                     "submitted in Search Console or referenced from robots.txt.")
    dated = [entry.lastmod for entry in entries if entry.lastmod]
    invalid = [value for value in dated if not valid_lastmod(value)]
    if invalid:
        sitemap.note("medium", "invalid_lastmod",
                     f"{len(invalid)} lastmod value(s) are not W3C datetimes with a timezone, for example {invalid[0]!r}.")
    parsed = [value for value in (parse_lastmod(item) for item in dated) if value]
    future = [value for value in parsed if value > datetime.now(timezone.utc) + timedelta(days=1)]
    if future:
        sitemap.note("medium", "future_lastmod", f"{len(future)} lastmod value(s) are in the future.")
    if len(dated) >= 20 and len(set(dated)) == 1:
        sitemap.note("medium", "identical_lastmod",
                     "Every URL has the same lastmod. It probably reflects when the file was generated, not when pages "
                     "changed, so Google may stop trusting it.")


@dataclass
class SitemapCollection:
    """All sitemaps found for a site."""

    files: List[SitemapFile] = field(default_factory=list)
    declared_in_robots: List[str] = field(default_factory=list)
    truncated: bool = False

    @property
    def entries(self) -> List[SitemapEntry]:
        return [entry for item in self.files for entry in item.entries]

    @property
    def urls(self) -> List[str]:
        return list(dict.fromkeys(entry.url for entry in self.entries))


def fetch_sitemap(client: HttpClient, url: str) -> SitemapFile:
    """Download and parse one sitemap."""
    result = client.fetch_follow(url)
    if result.status is None or result.error_type:
        item = SitemapFile(url=url, kind="invalid", status=result.status, error=result.error)
        item.note("critical", "fetch_failed", f"Could not be fetched: {result.error}")
        return item
    if result.status != 200:
        item = SitemapFile(url=url, kind="invalid", status=result.status, error=f"HTTP {result.status}")
        item.note("critical", "http_error", f"Returned HTTP {result.status}.")
        return item
    item = parse_sitemap(result.body, result.url, result.status)
    if result.redirect_count:
        item.note("low", "redirected", f"{url} redirects to {result.url}. Reference the final URL directly.")
    robots_header = (result.header("x-robots-tag") or "").lower()
    if "noindex" in robots_header:
        log.debug("%s is served with noindex, which is harmless for a sitemap file", url)
    return item


def collect_sitemaps(client: HttpClient, seeds: Sequence[str], max_files: int = 200) -> SitemapCollection:
    """Fetch the seed sitemaps and every sitemap their indexes reference."""
    collection = SitemapCollection()
    queue = [(url, 0) for url in dict.fromkeys(seeds)]
    seen: Set[str] = set()
    while queue:
        url, depth = queue.pop(0)
        if url in seen:
            continue
        if len(collection.files) >= max_files:
            collection.truncated = True
            log.warning("stopped after %d sitemap files; raise the limit to read the rest", max_files)
            break
        seen.add(url)
        item = fetch_sitemap(client, url)
        collection.files.append(item)
        if item.kind == "index":
            if depth >= 1:
                item.note("high", "nested_index", "A sitemap index is listed inside another index, which Google does not support.")
            if depth < 3:
                queue.extend((child, depth + 1) for child in item.children)
    return collection


def discover_sitemaps(client: HttpClient, site_url: str, robots: RobotsState, max_files: int = 200) -> SitemapCollection:
    """Find sitemaps through robots.txt, then through common file names."""
    declared = []
    for value, _ in robots.robots.sitemaps:
        try:
            declared.append(normalize_url(value, site_url))
        except UrlError as exc:
            log.warning("robots.txt lists an unusable sitemap URL: %s", exc)
    if declared:
        collection = collect_sitemaps(client, declared, max_files)
        collection.declared_in_robots = declared
        return collection
    parts = urlsplit(normalize_url(site_url))
    for path in COMMON_PATHS:
        candidate = f"{parts.scheme}://{parts.netloc}{path}"
        item = fetch_sitemap(client, candidate)
        if item.kind != "invalid" or (item.status == 200 and item.entries):
            return collect_sitemaps(client, [candidate], max_files)
    return SitemapCollection()
