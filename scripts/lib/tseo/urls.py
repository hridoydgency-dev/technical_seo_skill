"""URL normalization, parameter classification, structural checks and pattern signatures.

Only normalizations that RFC 3986 defines as safe are on by default: scheme and host
case, default ports, dot segments, percent-encoding case and unreserved characters.
Anything that can merge two genuinely different pages (path case, trailing slash,
parameter removal or sorting) is opt-in, because search engines treat those URLs as
different until a redirect or canonical says otherwise.
"""
from __future__ import annotations

import fnmatch
import ipaddress
import re
from typing import Dict, Iterable, List, Optional, Sequence, Set, Tuple
from urllib.parse import parse_qsl, quote, unquote, urljoin, urlsplit, urlunsplit

DEFAULT_PORTS = {"http": 80, "https": 443}
_UNRESERVED = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~")
_PCT = re.compile(r"%([0-9A-Fa-f]{2})")
_STRAY_PCT = re.compile(r"%(?![0-9A-Fa-f]{2})")
_PATH_SAFE = "/:@!$&'()*+,;="
_QUERY_SAFE = "/:@!$&'()*+,;=?[]|"


class UrlError(ValueError):
    """The text is not a usable absolute HTTP or HTTPS URL."""


def _normalize_escapes(text: str, safe: str) -> str:
    text = _STRAY_PCT.sub("%25", text)

    def fix(match: "re.Match[str]") -> str:
        char = chr(int(match.group(1), 16))
        return char if char in _UNRESERVED else "%" + match.group(1).upper()

    return quote(_PCT.sub(fix, text), safe=safe + "%", encoding="utf-8", errors="replace")


def _remove_dot_segments(path: str) -> str:
    parts = path.split("/")
    out: List[str] = []
    for part in parts:
        if part == ".":
            continue
        if part == "..":
            if len(out) > 1:
                out.pop()
            continue
        out.append(part)
    if parts[-1] in (".", ".."):
        out.append("")
    result = "/".join(out)
    return result if result.startswith("/") else "/" + result


def _normalize_host(host: str) -> str:
    host = host.rstrip(".").lower()
    if ":" in host:  # IPv6 literal; urlsplit strips the brackets
        return f"[{host}]"
    if host.isascii():
        return host
    try:
        return host.encode("idna").decode("ascii")
    except UnicodeError as exc:
        raise UrlError(f"invalid internationalized host name: {host}") from exc


def _matches_any(name: str, patterns: Iterable[str]) -> bool:
    lowered = name.lower()
    return any(fnmatch.fnmatchcase(lowered, pattern.lower()) for pattern in patterns)


def normalize_url(
    url: str,
    base: Optional[str] = None,
    *,
    keep_fragment: bool = False,
    drop_params: Sequence[str] = (),
    drop_tracking: bool = False,
    sort_params: bool = False,
    lowercase_path: bool = False,
    trailing_slash: str = "keep",
) -> str:
    """Return the normalized absolute form of ``url``, resolved against ``base`` when given.

    Raises UrlError for anything that is not a usable http(s) URL.
    """
    if not isinstance(url, str) or not url.strip():
        raise UrlError("empty URL")
    text = re.sub(r"[\t\r\n]", "", url.strip())
    # Browsers treat a backslash before the query as a slash.
    head, mark, tail = text.partition("?")
    text = head.replace("\\", "/") + mark + tail
    if re.match(r"^https?:/*([?#]|$)", text, re.I):
        # urljoin would resolve this to the base URL; browsers reject it.
        raise UrlError(f"missing host in {url!r}")
    try:
        if base:
            text = urljoin(base, text)
        parts = urlsplit(text)
        port, host = parts.port, parts.hostname
    except ValueError as exc:
        raise UrlError(f"malformed URL {url!r}: {exc}") from exc
    scheme = parts.scheme.lower()
    if scheme not in DEFAULT_PORTS:
        raise UrlError(f"unsupported or missing scheme in {url!r} (expected http:// or https://)")
    if not host:
        raise UrlError(f"missing host in {url!r}")
    if parts.username is not None or parts.password is not None:
        raise UrlError("URLs containing a user name or password are not accepted")
    if re.search(r"[\s<>\"{}|^`]", host):
        raise UrlError(f"invalid host in {url!r}")

    netloc = _normalize_host(host)
    if port is not None and port != DEFAULT_PORTS[scheme]:
        netloc += f":{port}"

    path = _remove_dot_segments(_normalize_escapes(parts.path, _PATH_SAFE) or "/")
    if lowercase_path:
        path = _PCT.sub(lambda m: m.group(0).upper(), path.lower())
    if trailing_slash == "add" and not path.endswith("/") and "." not in path.rsplit("/", 1)[-1]:
        path += "/"
    elif trailing_slash == "remove" and len(path) > 1:
        path = path.rstrip("/") or "/"

    pairs = [pair for pair in _normalize_escapes(parts.query, _QUERY_SAFE).split("&") if pair]
    if drop_params or drop_tracking:
        kept = []
        for pair in pairs:
            name = unquote(pair.split("=", 1)[0])
            if _matches_any(name, drop_params) or (drop_tracking and classify_param(name) == "tracking"):
                continue
            kept.append(pair)
        pairs = kept
    if sort_params:
        pairs.sort()
    fragment = _normalize_escapes(parts.fragment, _QUERY_SAFE) if keep_fragment else ""
    return urlunsplit((scheme, netloc, path, "&".join(pairs), fragment))


def try_normalize(url: str, base: Optional[str] = None) -> Optional[str]:
    """Like normalize_url, but return None for unusable URLs. Callers must report the None."""
    try:
        return normalize_url(url, base)
    except UrlError:
        return None


def host_of(url: str) -> str:
    """Return host[:port] in lower case."""
    return urlsplit(url).netloc.lower()


def bare_host(host: str) -> str:
    """Return the host without a leading ``www.`` label."""
    return host[4:] if host.startswith("www.") else host


def is_local_host(url: str) -> bool:
    """True for development and private addresses, where missing HTTPS is normal."""
    host = urlsplit(url).hostname or ""
    if host == "localhost" or host.endswith((".localhost", ".test", ".local", ".internal")):
        return True
    try:
        return not ipaddress.ip_address(host).is_global
    except ValueError:
        return False


def is_internal(url: str, hosts: Set[str], include_subdomains: bool = False) -> bool:
    """True when the URL's host belongs to the audited site.

    www and non-www forms of a listed host count as internal because they are
    variants of one site; other subdomains need ``include_subdomains``.
    """
    host = host_of(url)
    bare = {bare_host(item) for item in hosts}
    if host in hosts or bare_host(host) in bare:
        return True
    return include_subdomains and any(host.endswith("." + item) for item in bare)


# --------------------------------------------------------------------------- parameters

# Order matters: the first match wins. These are naming conventions seen across
# common platforms, so results are hints to verify, not proof of what a parameter does.
_PARAM_RULES: Tuple[Tuple[str, "re.Pattern[str]"], ...] = tuple(
    (category, re.compile(pattern, re.I))
    for category, pattern in (
        ("action", r"^(add[-_]to[-_](cart|wishlist|compare)|remove[-_]item|removed_item|undo_item|action|do|cmd|"
                   r"replytocom|share|wc-ajax|_wpnonce|nonce|preview(_id|_nonce)?|delete|logout|login|"
                   r"redirect(_to|_url)?|return(_?url|_?to)?|goto|doing_wp_cron|elementor-preview)$"),
        ("tracking", r"^(utm_.+|gclid|gclsrc|gbraid|wbraid|dclid|fbclid|msclkid|ttclid|twclid|yclid|igshid|"
                     r"li_fat_id|mc_[ce]id|_hsenc|_hsmi|hsa_.+|mkt_tok|vero_.+|_ga|_gl|srsltid|googsrc|ref|refsrc|"
                     r"ref_src|referrer|source|campaign(id)?|aff(iliate)?(_?id)?|click_?id|irclickid|pk_.+|matomo_.+|"
                     r"s_kwcid|sscid|cmpid|pr_(prod_strat|rec_pid|ref_pid|seq|choice|rec_id))$"),
        ("session", r"^(phpsessid|jsessionid|aspsessionid.*|sid|sess(ion)?(_?id)?|cfid|cftoken|zenid|oscsid)$"),
        ("sort", r"^(sort(_?by|_?order|_?dir)?|order(_?by|_?dir)?|dir(ection)?|product_list_(order|dir))$"),
        ("pagination", r"^(page|paged|page_?(num(ber)?|no)|pg|cpage|offset|start|skip|product-page|currentpage)$"),
        ("variant", r"^(variant(_?id)?|variation(_?id)?|sku|attribute_.+)$"),
        ("search", r"^(q|s|query|search(_?(term|query|word))?|keywords?|find)$"),
        ("view", r"^(view|mode|display|layout|per_?page|posts_per_page|limit|show|page_?size|"
                 r"product_list_(mode|limit)|print|format|output|amp)$"),
        ("locale", r"^(lang(uage)?|locale|hl|gl|country|region|currency|cur|store|___store|___from_store|market)$"),
        ("filter", r"^(filter.*|f(\[.*)?|pa_.+|query_type_.+|facet.*|refine.*|colou?r|size|brand|vendor|"
                   r"price(_?(min|max|range))?|m(in|ax)_?price|rating(_filter)?|material|gender|availability|"
                   r"in_?stock|on_?sale|style|fit|manufacturer|tags?|type)$"),
        ("content-id", r"^(id|page_id|post|post_id|pid|product(_?id)?|item(_?id)?|cat(_?id)?|category(_?id)?|"
                       r"attachment_id|article(_?id)?|node|m|author|post_type)$"),
    )
)

PARAM_GUIDANCE: Dict[str, str] = {
    "action": "Triggers behaviour, never content. Keep out of links where possible and disallow in robots.txt.",
    "tracking": "Remove from internal links. Canonicalize to the clean URL; do not block if external links carry it.",
    "session": "Move to cookies. Until then disallow crawling and canonicalize to the clean URL.",
    "sort": "Same items in another order. Normally disallow crawling; never list in a sitemap.",
    "pagination": "Keep crawlable with a self-referencing canonical. Do not canonicalize to page 1.",
    "variant": "Canonicalize to the parent product unless a variant has its own search demand and content.",
    "search": "Internal search results. Normally disallow crawling; return 404 or noindex for empty results.",
    "view": "Changes presentation only. Disallow crawling or remove links.",
    "locale": "Prefer a separate URL structure with hreflang over a parameter.",
    "filter": "Facet. Choose per facet: promote to a clean landing page, or disallow crawling.",
    "content-id": "Selects content. Keep crawlable; consider a readable URL plus a 301.",
    "unknown": "Compare the page with and without it. If content is identical, canonicalize or strip it.",
}


def classify_param(name: str, path: str = "") -> str:
    """Classify a query parameter name. ``path`` disambiguates the overloaded name ``p``."""
    if name.lower() == "p":
        # WordPress uses /?p=123 for a post ID; Magento uses /category?p=2 for pagination.
        return "content-id" if path in ("", "/", "/index.php") else "pagination"
    for category, pattern in _PARAM_RULES:
        if pattern.match(name):
            return category
    return "unknown"


def query_params(url: str) -> List[Tuple[str, str]]:
    """Return decoded (name, value) pairs, keeping empty values."""
    return parse_qsl(urlsplit(url).query, keep_blank_values=True)


def param_categories(url: str) -> Dict[str, str]:
    """Return {parameter name: category} for one URL."""
    path = urlsplit(url).path
    return {name: classify_param(name, path) for name, _ in query_params(url)}


# --------------------------------------------------------------------------- structure

# URLs beyond this length are unusual enough to signal stacked parameters or a trap.
LONG_URL = 200
MANY_PARAMS = 3
DEEP_PATH_SEGMENTS = 6


def has_repeated_segments(path: str) -> bool:
    """Detect /a/b/a/b/ or /a/a/a/ style paths, the usual sign of a relative-link trap."""
    segments = [segment for segment in path.lower().split("/") if segment]
    for size in range(1, len(segments) // 2 + 1):
        needed = 3 if size == 1 else 2
        for start in range(len(segments) - size * needed + 1):
            block = segments[start:start + size]
            if all(segments[start + size * n:start + size * (n + 1)] == block for n in range(needed)):
                return True
    return False


def url_findings(url: str) -> List[str]:
    """Return codes for structural weaknesses in one URL."""
    parts = urlsplit(url)
    path, found = parts.path, []
    if re.search(r"[A-Z]", _PCT.sub("", path)):
        found.append("uppercase")
    if "_" in path:
        found.append("underscore")
    if "//" in path:
        found.append("double_slash")
    if "%20" in path or "+" in path:
        found.append("space_in_path")
    if re.search(r"%[89A-Fa-f][0-9A-Fa-f]", path) or not path.isascii():
        found.append("non_ascii")
    if len(url) > LONG_URL:
        found.append("long")
    if has_repeated_segments(path):
        found.append("repeated_segments")
    if len([segment for segment in path.split("/") if segment]) > DEEP_PATH_SEGMENTS:
        found.append("deep_path")
    if re.search(r";jsessionid=", path, re.I):
        found.append("session_in_path")
    pairs = [pair for pair in parts.query.split("&") if pair]
    if any("=" not in pair for pair in pairs):
        found.append("param_without_value")
    if len(pairs) > MANY_PARAMS:
        found.append("many_params")
    names = [pair.split("=", 1)[0] for pair in pairs]
    if len(names) != len(set(names)):
        found.append("repeated_param")
    if "session" in param_categories(url).values():
        found.append("session_param")
    return found


def page_file_name(number: int, url: str) -> str:
    """Name for a file kept per page: a number for the order, then a readable part of the path."""
    path = re.sub(r"[^a-z0-9]+", "-", unquote(urlsplit(url).path).lower()).strip("-")[:60].rstrip("-")
    return f"{number:03d}-{path or 'home'}"


def url_signature(url: str) -> str:
    """Collapse a URL into its template pattern, for example /blog/{n}/{slug}/?page=."""
    parts = urlsplit(url)
    segments = [segment for segment in parts.path.split("/") if segment]
    out = []
    for index, segment in enumerate(segments):
        text = unquote(segment)
        match = re.match(r"^(.*?)(\.[A-Za-z][A-Za-z0-9]{0,4})?$", text, re.S)
        stem, ext = (match.group(1), (match.group(2) or "").lower()) if match else (text, "")
        if stem.isdigit():
            token = "{n}"
        elif re.fullmatch(r"[0-9a-fA-F]{8,}(-[0-9a-fA-F]{4,})*", stem) and re.search(r"\d", stem):
            token = "{id}"
        elif index == len(segments) - 1 or "-" in stem or "_" in stem or len(stem) > 24 or re.search(r"\d", stem):
            token = "{slug}"
        else:
            token = stem.lower()
        out.append(token + ext)
    pattern = "/" + "/".join(out)
    if out and parts.path.endswith("/"):
        pattern += "/"
    names = sorted({name for name, _ in query_params(url)})
    return pattern + ("?" + "&".join(name + "=" for name in names) if names else "")


def top_directory(url: str) -> str:
    """Return the first path segment as a directory, or / for the root and root-level pages."""
    segments = [segment for segment in urlsplit(url).path.split("/") if segment]
    if not segments or (len(segments) == 1 and not urlsplit(url).path.endswith("/")):
        return "/"
    return f"/{segments[0]}/"


def variant_key(url: str) -> str:
    """Key that is equal for URLs differing only in protocol, www, path case, trailing slash or index file."""
    parts = urlsplit(url)
    path = re.sub(r"/(index|default|home)\.(html?|php|aspx?)$", "/", unquote(parts.path).lower())
    return f"{bare_host(parts.netloc.lower())}{path.rstrip('/') or '/'}?{parts.query}"
