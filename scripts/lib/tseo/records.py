"""Page records: the common data format every analysis script reads and writes.

A record describes one URL as observed at one moment. The crawler writes records to
``pages.jsonl``; extraction scripts can also build them from live URLs. The field list is
documented in docs/SCRIPTS.md.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import re
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any, Dict, Iterable, Iterator, List, Optional, Sequence, Set, Tuple

from .common import InputError, find_column, log, read_csv_rows, utc_now
from .htmlparse import extract
from .net import REDIRECT_CODES, FetchResult, decode_body
from .robots import UNREACHABLE as ROBOTS_UNREACHABLE
from .urls import UrlError, normalize_url, try_normalize

HTML_TYPES = {"text/html", "application/xhtml+xml"}
KEPT_HEADERS = ("content-type", "content-encoding", "content-length", "cache-control", "age", "etag",
                "last-modified", "vary", "location", "server", "x-powered-by", "strict-transport-security",
                "retry-after", "refresh", "cf-cache-status", "x-cache")
# SimHash distance, out of 64 bits, up to which two texts count as nearly the same. Measured on
# 2026-12-22: pages with a swapped place name differed in 3 to 14 bits (median 8), unrelated
# pages of one site in 14 or more (about 5,400 pairs).
NEAR_DUPLICATE_BITS = 10
# Googlebot stops reading an HTML file here (see references/sources.md).
GOOGLEBOT_HTML_LIMIT = 2 * 1024 * 1024


# --------------------------------------------------------------------------- building records

def parse_link_header(values: Sequence[str], base: str) -> List[Dict[str, Any]]:
    """Parse HTTP Link headers into dictionaries with url, rel and hreflang."""
    found = []
    for value in values:
        for match in re.finditer(r"<([^>]*)>\s*((?:;\s*[\w*-]+\s*=\s*(?:\"[^\"]*\"|[^\s;,]+)\s*)*)", value):
            params = {name.lower(): content.strip('"') for name, content in
                      re.findall(r";\s*([\w*-]+)\s*=\s*(\"[^\"]*\"|[^\s;,]+)", match.group(2))}
            found.append({"href": match.group(1), "url": try_normalize(match.group(1), base), **params})
    return found


def shingle_hash(text: str) -> Optional[str]:
    """64-bit SimHash of word trigrams. Similar texts differ in few bits. None for very short text."""
    words = re.findall(r"\w+", text.lower())
    if len(words) < 30:
        return None
    weights = [0] * 64
    for index in range(len(words) - 2):
        digest = hashlib.md5(" ".join(words[index:index + 3]).encode("utf-8", "replace")).digest()
        value = int.from_bytes(digest[:8], "big")
        for bit in range(64):
            weights[bit] += 1 if value >> bit & 1 else -1
    return f"{sum(1 << bit for bit in range(64) if weights[bit] > 0):016x}"


def build_record(result: FetchResult, *, robots: Any = None, keep_html: bool = False) -> Dict[str, Any]:
    """Convert a single, unfollowed response into a page record."""
    record: Dict[str, Any] = {
        "url": result.url,
        "fetched_at": utc_now(),
        "status": result.status,
        "error": {"type": result.error_type, "message": result.error} if result.error_type else None,
        "attempts": result.attempts,
        "elapsed_ms": result.elapsed_ms,
        "content_type": result.content_type or None,
        "bytes": len(result.body),
        "truncated": result.truncated,
        "headers": {name: result.header(name) for name in KEPT_HEADERS if result.header(name)},
        "x_robots_tag": result.header_all("x-robots-tag"),
        "redirect_to": None,
        "robots": None,
    }
    if robots is not None:
        decision = robots.check(result.url, "Googlebot")
        record["robots"] = {"googlebot_allowed": decision.allowed, "explanation": decision.explain()}
    if result.status in REDIRECT_CODES and result.location:
        record["redirect_to"] = try_normalize(result.location, result.url)
    header_links = parse_link_header(result.header_all("link"), result.url)
    header_canonicals = [
        {"href": link["href"], "url": link["url"], "in_head": True, "source": "http",
         "relative": not link["href"].lower().startswith("http"), "fragment": "#" in link["href"],
         "ignored_attributes": [], "problem": None if link["url"] else "invalid URL"}
        for link in header_links if "canonical" in link.get("rel", "").lower().split()]
    header_hreflang = [
        {"lang": link["hreflang"], "href": link["href"], "url": link["url"], "source": "http", "in_head": True,
         "relative": not link["href"].lower().startswith("http"),
         "problem": None if link["url"] else "invalid URL", "media": None}
        for link in header_links if "alternate" in link.get("rel", "").lower().split() and link.get("hreflang")]
    record["canonicals"], record["hreflang"] = header_canonicals, header_hreflang
    if result.body and (result.content_type in HTML_TYPES or not result.content_type):
        html, charset, charset_source = decode_body(result.body, result.header("content-type"))
        apply_html(record, html, result.url)
        record["charset"] = {"name": charset, "source": charset_source}
        if keep_html:
            record["html"] = html
    return record


def apply_html(record: Dict[str, Any], html: str, url: str) -> None:
    """Add everything extracted from ``html`` to a record."""
    page = extract(html, url)
    text, main_text = page.pop("text"), page.pop("main_text")
    header_canonicals, header_hreflang = record.get("canonicals", []), record.get("hreflang", [])
    record.update(page)
    record["canonicals"] = page["canonicals"] + header_canonicals
    record["hreflang"] = page["hreflang"] + header_hreflang
    record["text_sample"] = main_text[:500]
    normalized = " ".join(re.findall(r"\w+", main_text.lower()))
    record["text_hash"] = hashlib.sha1(normalized.encode("utf-8", "replace")).hexdigest() if normalized else None
    record["simhash"] = shingle_hash(main_text)
    record["visible_text"] = text[:20000]


def is_html(record: Dict[str, Any]) -> bool:
    return "links" in record


# --------------------------------------------------------------------------- robots directives

_VALUED = ("max-snippet", "max-image-preview", "max-video-preview", "unavailable_after")
KNOWN_DIRECTIVES = {"all", "index", "follow", "noindex", "nofollow", "none", "nosnippet", "indexifembedded",
                    "notranslate", "noimageindex", "noarchive", "nocache", "nositelinkssearchbox", "noodp", "noydir",
                    *_VALUED}


def _split_directives(content: str) -> List[str]:
    """Split a robots value on commas, keeping the comma inside an unavailable_after date."""
    parts: List[str] = []
    for token in content.split(","):
        token = token.strip()
        if not token:
            continue
        name = token.split(":", 1)[0].strip().lower()
        if parts and parts[-1].lower().startswith("unavailable_after") and name not in KNOWN_DIRECTIVES:
            parts[-1] += ", " + token
        else:
            parts.append(token)
    return parts


def robots_directives(record: Dict[str, Any], agent: str = "googlebot") -> Dict[str, Any]:
    """Combine meta robots and X-Robots-Tag for one crawler.

    Google applies the sum of the restrictive rules from the generic and the crawler-specific
    tags. Returns the lower-cased directives with the place each one came from.
    """
    found: Dict[str, List[str]] = {}
    unknown: List[str] = []

    def add(token: str, source: str) -> None:
        name = token.split(":", 1)[0].strip().lower()
        if name not in KNOWN_DIRECTIVES:
            unknown.append(token)
            return
        found.setdefault(token.lower() if name in _VALUED else name, []).append(source)

    for tag in record.get("meta_robots") or []:
        if tag["name"] in ("robots", agent):
            for token in _split_directives(tag["content"]):
                add(token, f"meta {tag['name']}")
    for header in record.get("x_robots_tag") or []:
        applies, source = True, "X-Robots-Tag"
        for token in _split_directives(header):
            match = re.match(r"^([A-Za-z][\w-]*)\s*:\s*(.+)$", token, re.S)
            if match and match.group(1).lower() not in _VALUED:
                # "googlebot: noindex" switches the crawler for the rest of this header line.
                applies = match.group(1).lower() == agent
                source, token = f"X-Robots-Tag ({match.group(1).lower()})", match.group(2)
            if applies:
                add(token, source)
    if "none" in found:
        for name in ("noindex", "nofollow"):
            found.setdefault(name, []).extend(found["none"])
    for token in list(found):
        if token.startswith("unavailable_after"):
            when = _parse_date(token.split(":", 1)[1] if ":" in token else "")
            if when is None:
                unknown.append(token)
            elif when <= datetime.now(timezone.utc):
                found.setdefault("noindex", []).append("unavailable_after date has passed")
    return {"directives": found, "unknown": unknown, "noindex": "noindex" in found, "nofollow": "nofollow" in found}


def _parse_date(text: str) -> Optional[datetime]:
    text = text.strip()
    for attempt in (lambda: datetime.fromisoformat(text.upper().replace("Z", "+00:00")),
                    lambda: parsedate_to_datetime(text)):
        try:
            parsed = attempt()
        except (TypeError, ValueError):
            continue
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    return None


# --------------------------------------------------------------------------- canonical

def effective_canonical(record: Dict[str, Any]) -> Optional[str]:
    """Return the canonical URL Google could use from this page, or None.

    Tags outside the head, or carrying hreflang, lang, media or type attributes, are
    ignored because Google documents that it ignores them. Conflicting values return None:
    Google gives no rule for which one wins.
    """
    values = {item["url"] for item in record.get("canonicals") or []
              if item["url"] and item["in_head"] and not item["ignored_attributes"]}
    return values.pop() if len(values) == 1 else None


# --------------------------------------------------------------------------- indexability

_NOT_FOUND_STRONG = re.compile(
    r"\b(404|page (was |is )?(not found|missing|unavailable|no longer available)|not found|does(n't| not) exist|"
    r"nicht gefunden|introuvable|non trouv[ée]e?|no encontrad[ao]|non trovat[ao]|niet gevonden|n[ãa]o encontrad[ao]|"
    r"nie znaleziono|sayfa bulunamad[ıi])\b", re.I)
_NO_RESULTS = re.compile(
    r"\b(no (results|products|items|posts|matches|listings) (were |was )?(found|available|match)|nothing (was )?found|"
    r"0 (results|products|items)|no longer available|couldn['’]t find|we can['’]t find)\b", re.I)


def soft_404_signals(record: Dict[str, Any], template_hash: Optional[str] = None) -> List[str]:
    """Return reasons a 200 page looks like an error page. These are hints, not proof."""
    if record.get("status") != 200 or not is_html(record):
        return []
    signals = []
    heading = " ".join(filter(None, [record.get("title"), *(record.get("h1") or [])]))
    match = _NOT_FOUND_STRONG.search(heading)
    if match:
        signals.append(f"title or H1 contains {match.group(0)!r}")
    words = record.get("main_word_count") or 0
    sample = record.get("text_sample") or ""
    match = _NO_RESULTS.search(sample) or _NOT_FOUND_STRONG.search(sample)
    if match and words < 150:
        signals.append(f"short page ({words} words) containing {match.group(0)!r}")
    if template_hash and record.get("simhash") and hamming(template_hash, record["simhash"]) <= NEAR_DUPLICATE_BITS:
        signals.append("content matches the page this site returns for a URL that does not exist")
    return signals


def hamming(left: str, right: str) -> int:
    """Number of differing bits between two hexadecimal hashes."""
    return bin(int(left, 16) ^ int(right, 16)).count("1")


def classify(record: Dict[str, Any], template_hash: Optional[str] = None) -> Dict[str, Any]:
    """Classify technical indexability.

    ``indexable`` means the URL is technically eligible. It never means the URL is indexed:
    only Search Console can show that.
    """
    reasons: List[str] = []
    conflicts: List[str] = []
    status = record.get("status")
    robots = record.get("robots") or {}
    blocked = robots.get("googlebot_allowed") is False
    directives = robots_directives(record)
    canonical = effective_canonical(record)
    url = record["url"]

    unreadable = blocked and robots.get("explanation") == ROBOTS_UNREACHABLE

    if record.get("error") and status is None and (unreadable or not blocked):
        state = "network_error"
        reasons.append(f"{record['error']['type']}: {record['error']['message']}")
    elif blocked:
        state = "blocked_by_robots"
        reasons.append("robots.txt could not be read, so Google stops crawling for now" if unreadable else f"robots.txt blocks Googlebot: {robots.get('explanation')}")
        if directives["noindex"]:
            conflicts.append("noindex cannot be seen by Googlebot because robots.txt blocks the URL")
        if canonical and canonical != url:
            conflicts.append("the canonical cannot be seen by Googlebot because robots.txt blocks the URL")
    elif status in REDIRECT_CODES:
        state = "redirect"
        reasons.append(f"HTTP {status} to {record.get('redirect_to') or 'an invalid Location'}")
    elif status is None:
        state = "not_fetched"
        reasons.append("no response recorded")
    elif 400 <= status < 500:
        state = "client_error"
        reasons.append(f"HTTP {status}")
    elif status >= 500:
        state = "server_error"
        reasons.append(f"HTTP {status}")
    elif status != 200:
        state = "other_status"
        reasons.append(f"HTTP {status} carries no indexable content")
    elif directives["noindex"]:
        state = "noindex"
        reasons.append("noindex from " + ", ".join(sorted(set(directives["directives"]["noindex"]))))
        if canonical and canonical != url:
            conflicts.append("noindex combined with a canonical to another URL sends mixed signals")
    elif canonical and canonical != url:
        state = "canonicalized"
        reasons.append(f"declares {canonical} as canonical (a hint, not a directive)")
    else:
        refresh = record.get("meta_refresh") or {}
        if refresh.get("url") and refresh["url"] != url and (refresh.get("delay") or 0) == 0:
            state = "redirect"
            reasons.append(f"instant meta refresh to {refresh['url']}")
        elif record.get("content_type") and not is_html(record) and \
                re.match(r"^(image|video|audio|font)/|javascript|css", record["content_type"]):
            state = "resource"
            reasons.append(f"{record['content_type']} is not a page")
        else:
            state = "indexable"
    warnings = soft_404_signals(record, template_hash) if state == "indexable" else []
    if state == "indexable" and is_html(record) and not record.get("word_count") and not record.get("images"):
        warnings.append("the raw HTML has no visible text; the content may depend on JavaScript")
    if record.get("bytes", 0) > GOOGLEBOT_HTML_LIMIT and is_html(record):
        warnings.append("the HTML exceeds 2 MB; Googlebot ignores everything after that point")
    if len({item["url"] for item in record.get("canonicals") or [] if item["url"]}) > 1:
        conflicts.append("the page declares more than one canonical URL")
    return {"state": state, "indexable": state == "indexable", "reasons": reasons,
            "conflicts": conflicts, "warnings": warnings}


def is_indexable(record: Dict[str, Any]) -> bool:
    return bool((record.get("indexability") or classify(record))["indexable"])


# --------------------------------------------------------------------------- storage

def write_records(path: Path, records: Iterable[Dict[str, Any]]) -> int:
    """Write records as JSON Lines. A .gz suffix compresses the file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    opener = gzip.open if path.suffix == ".gz" else open
    count = 0
    with opener(path, "wt", encoding="utf-8", newline="\n") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n")
            count += 1
    return count


def _iter_jsonl(path: Path) -> Iterator[Dict[str, Any]]:
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8") as handle:
        for number, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError as exc:
                raise InputError(f"{path} line {number} is not valid JSON: {exc}") from exc
            if not isinstance(record, dict) or "url" not in record:
                raise InputError(f"{path} line {number} is not a page record (no url field)")
            yield record


def locate_crawl(path: str) -> Path:
    """Accept a crawl directory, a .jsonl or .jsonl.gz file, or a crawler CSV export."""
    target = Path(path)
    if target.is_dir():
        for name in ("pages.jsonl", "pages.jsonl.gz"):
            if (target / name).is_file():
                return target / name
        raise InputError(f"{path} contains no pages.jsonl. Create one with scripts/crawler/crawl_site.py")
    if not target.is_file():
        raise InputError(f"crawl not found: {path}")
    return target


def read_records(path: str) -> List[Dict[str, Any]]:
    """Load page records from this toolkit's crawler or a Screaming Frog Internal export."""
    target = locate_crawl(path)
    if target.suffix.lower() in (".csv", ".tsv"):
        records = [record for record in (from_crawler_csv(row) for row in read_csv_rows(str(target))) if record]
        if not records:
            raise InputError(f"{path} has no usable rows. Expected an Address or URL column.")
    else:
        try:
            records = list(_iter_jsonl(target))
        except (OSError, UnicodeDecodeError, EOFError) as exc:
            raise InputError(f"cannot read {target}: {exc}") from exc
    if not records:
        raise InputError(f"{path} contains no page records")
    for record in records:
        record.setdefault("indexability", classify(record))
    return records


def read_meta(path: str) -> Dict[str, Any]:
    """Return crawl.json from a crawl directory, or an empty dictionary."""
    target = Path(path)
    meta = (target if target.is_dir() else target.parent) / "crawl.json"
    if not meta.is_file():
        return {}
    try:
        return json.loads(meta.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise InputError(f"cannot read {meta}: {exc}") from exc


def from_crawler_csv(row: Dict[str, str]) -> Optional[Dict[str, Any]]:
    """Map one row of a Screaming Frog style export to a page record.

    Only columns present in the export are filled in, so checks that need links, structured
    data or raw markup have nothing to work on. Callers report that as a limitation.
    """
    def column(*names: str) -> str:
        key = find_column(row.keys(), [name.lower() for name in names])
        return row.get(key, "") if key else ""

    address = column("Address", "URL", "Page URL")
    try:
        url = normalize_url(address)
    except UrlError as exc:
        log.warning("skipped export row %r: %s", address[:80], exc)
        return None

    def number(text: str) -> Optional[int]:
        cleaned = text.replace(",", "").split(".")[0].strip()
        return int(cleaned) if cleaned.lstrip("-").isdigit() else None

    status = number(column("Status Code", "Status code", "HTTP Status Code"))
    content_type = column("Content Type", "Content").split(";")[0].strip().lower() or None
    canonical_html, canonical_http = column("Canonical Link Element 1"), column("HTTP Canonical")
    record: Dict[str, Any] = {
        "url": url, "status": status or None, "content_type": content_type, "imported": True,
        "error": None if status else {"type": "no_response", "message": column("Status") or "no status in export"},
        "redirect_to": try_normalize(column("Redirect URL", "Redirect URI")) if column("Redirect URL", "Redirect URI") else None,
        "headers": {}, "x_robots_tag": [value for value in [column("X-Robots-Tag 1")] if value],
        "meta_robots": [{"name": "robots", "content": value, "in_head": True}
                        for value in [column("Meta Robots 1")] if value],
        "canonicals": [
            {"href": value, "url": try_normalize(value, url), "in_head": True, "source": source, "relative": False,
             "fragment": "#" in value, "ignored_attributes": [], "problem": None}
            for value, source in ((canonical_html, "html"), (canonical_http, "http")) if value],
        "hreflang": [], "depth": number(column("Crawl Depth")), "inlinks": number(column("Unique Inlinks", "Inlinks")),
        "word_count": number(column("Word Count")), "bytes": number(column("Size (bytes)", "Size (Bytes)")) or 0,
        "robots": None,
    }
    if (column("Indexability Status") or "").lower().startswith("blocked by robots"):
        record["robots"] = {"googlebot_allowed": False, "explanation": "reported by the crawler export"}
    if content_type in HTML_TYPES:
        title, description = column("Title 1"), column("Meta Description 1")
        headings = [value for value in (column("H1-1"), column("H1-2")) if value]
        record.update({
            "title": title or None, "titles": [{"text": value, "in_head": True}
                                               for value in (title, column("Title 2")) if value],
            "description": description or None,
            "descriptions": [value for value in (description, column("Meta Description 2")) if value],
            "h1": headings, "headings": [[1, value] for value in headings],
        })
    return record


def index_by_url(records: Iterable[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    return {record["url"]: record for record in records}


def html_pages(records: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Records with status 200 that carry page metadata."""
    return [record for record in records if record.get("status") == 200 and "titles" in record]


def indexable_pages(records: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [record for record in html_pages(records) if is_indexable(record)]


def resolve_chain(url: str, by_url: Dict[str, Dict[str, Any]], limit: int = 20) -> Tuple[List[str], str]:
    """Follow redirects recorded in a crawl. Returns (urls, outcome).

    Outcome is "end" when the last URL does not redirect, "loop", or "unknown" when the
    crawl holds no record for the next URL.
    """
    chain, seen = [url], {url}  # type: Tuple[List[str], Set[str]]
    while len(chain) <= limit:
        record = by_url.get(chain[-1])
        if record is None:
            return chain, "unknown"
        target = record.get("redirect_to")
        if record.get("status") not in REDIRECT_CODES or not target:
            return chain, "end"
        chain.append(target)
        if target in seen:
            return chain, "loop"
        seen.add(target)
    return chain, "loop"
