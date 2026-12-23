"""Read-only HTTP client with explicit redirects, size limits, throttling and address checks.

Every request is a GET or HEAD. Redirects are never followed silently: ``fetch`` returns a
single response and ``fetch_follow`` records each hop, because the hops are the evidence.
"""
from __future__ import annotations

import argparse
import functools
import http.client
import importlib
import ipaddress
import os
import re
import socket
import ssl
import threading
import time
import urllib.error
import urllib.request
import zlib
from base64 import b64encode
from dataclasses import dataclass, field
from email.utils import parsedate_to_datetime
from typing import Any, Dict, List, Optional, Set, Tuple
from urllib.parse import urlsplit

from . import USER_AGENT
from .common import InputError, log, non_negative_float, positive_int
from .urls import UrlError, host_of, normalize_url

# Most pages answer within a few seconds. Fifteen seconds separates slow from broken.
DEFAULT_TIMEOUT = 15.0
# Two requests per second is gentle enough for shared hosting.
DEFAULT_DELAY = 0.5
# Googlebot follows up to 10 hops, so a longer chain is a failure for it as well.
MAX_HOPS = 10
# Above Googlebot's 2 MB limit, so oversized pages can be measured and reported,
# and high enough for a sitemap at its 50 MB limit once decompressed.
MAX_BODY_BYTES = 55 * 1024 * 1024
# A Retry-After longer than this is reported instead of waited for.
MAX_RETRY_WAIT = 30.0
REDIRECT_CODES = {301, 302, 303, 307, 308}
# OpenSSL codes for "the issuer is not known here". The server may leave out its intermediate
# certificate, but a missing root certificate or a company proxy on this computer looks the same.
UNKNOWN_ISSUER = {2, 19, 20, 21}

USER_AGENT_PRESETS = {
    "default": USER_AGENT,
    "browser-mobile": ("Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) "
                       "Chrome/140.0.0.0 Mobile Safari/537.36"),
    "browser-desktop": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                        "Chrome/140.0.0.0 Safari/537.36"),
    # Imitates Googlebot's header only. Many firewalls verify the IP address and will
    # block or challenge it, so a failure here says nothing about the real Googlebot.
    "googlebot-smartphone": ("Mozilla/5.0 (Linux; Android 6.0.1; Nexus 5X Build/MMB29P) AppleWebKit/537.36 "
                             "(KHTML, like Gecko) Chrome/140.0.0.0 Mobile Safari/537.36 "
                             "(compatible; Googlebot/2.1; +http://www.google.com/bot.html)"),
}


@dataclass
class Hop:
    """One response in a redirect chain."""

    url: str
    status: Optional[int]
    location: Optional[str] = None
    next_url: Optional[str] = None
    elapsed_ms: int = 0

    def as_dict(self) -> Dict[str, Any]:
        return {"url": self.url, "status": self.status, "location": self.location,
                "next_url": self.next_url, "elapsed_ms": self.elapsed_ms}


@dataclass
class FetchResult:
    """Outcome of a fetch. ``status`` is None when no HTTP response arrived."""

    requested_url: str
    url: str
    status: Optional[int] = None
    headers: List[Tuple[str, str]] = field(default_factory=list)
    body: bytes = b""
    truncated: bool = False
    elapsed_ms: int = 0
    error_type: Optional[str] = None
    error: Optional[str] = None
    attempts: int = 1
    hops: List[Hop] = field(default_factory=list)
    loop: bool = False
    too_many_hops: bool = False

    def header(self, name: str) -> Optional[str]:
        values = self.header_all(name)
        return ", ".join(values) if values else None

    def header_all(self, name: str) -> List[str]:
        lowered = name.lower()
        return [value for key, value in self.headers if key.lower() == lowered]

    @property
    def content_type(self) -> str:
        return (self.header("content-type") or "").split(";")[0].strip().lower()

    @property
    def location(self) -> Optional[str]:
        values = self.header_all("location")
        return values[0] if values else None

    @property
    def redirect_count(self) -> int:
        return sum(1 for hop in self.hops if hop.next_url)

    def set_error(self, error_type: str, message: str) -> "FetchResult":
        self.error_type, self.error = error_type, message
        return self


class _NoAutomaticHandling(urllib.request.HTTPErrorProcessor):
    """Return every response as it is. Stops urllib from following redirects or raising on 4xx and 5xx."""

    def http_response(self, request: Any, response: Any) -> Any:
        return response

    https_response = http_response


class Throttle:
    """Keep a minimum gap between request starts to the same host, across threads."""

    def __init__(self, delay: float) -> None:
        self.delay = delay
        self._next: Dict[str, float] = {}
        self._lock = threading.Lock()

    def wait(self, host: str) -> None:
        with self._lock:
            now = time.monotonic()
            start = max(now, self._next.get(host, 0.0))
            self._next[host] = start + self.delay
        if start > now:
            time.sleep(start - now)

    def pause(self, host: str, seconds: float) -> None:
        with self._lock:
            self._next[host] = max(self._next.get(host, 0.0), time.monotonic() + seconds)


@functools.lru_cache(maxsize=1)
def trusted_context() -> ssl.SSLContext:
    """Certificate checks against this computer's roots plus Mozilla's list, if Python has a copy.

    Windows fetches a root certificate only when a browser needs it, and Python for macOS ships
    without any. Python alone would then reject sites that every browser accepts.
    """
    context = ssl.create_default_context()
    for module in ("certifi", "pip._vendor.certifi"):
        try:
            context.load_verify_locations(importlib.import_module(module).where())
            break
        except (ImportError, OSError) as exc:
            log.debug("no certificate list from %s: %s", module, exc)
    return context


def is_public_address(address: str) -> bool:
    """True when an IP address is globally routable."""
    ip = ipaddress.ip_address(address.split("%")[0])
    mapped = getattr(ip, "ipv4_mapped", None)
    return (mapped or ip).is_global


class HttpClient:
    """HTTP client used by every script that touches the network."""

    def __init__(
        self,
        *,
        user_agent: str = USER_AGENT,
        timeout: float = DEFAULT_TIMEOUT,
        delay: float = DEFAULT_DELAY,
        retries: int = 1,
        max_body: int = MAX_BODY_BYTES,
        allow_private: bool = False,
        insecure: bool = False,
        basic_auth: Optional[str] = None,
        auth_host: Optional[str] = None,
        extra_headers: Optional[Dict[str, str]] = None,
    ) -> None:
        self.user_agent = user_agent
        self.timeout = timeout
        self.retries = retries
        self.max_body = max_body
        self.allow_private = allow_private
        self.throttle = Throttle(delay)
        self.basic_auth = basic_auth
        self.auth_host = auth_host
        self.extra_headers = dict(extra_headers or {})
        self._approved_hosts: Dict[str, Optional[str]] = {}
        self._issuer_warning = False
        context = ssl.create_default_context() if insecure else trusted_context()
        if insecure:
            log.warning("TLS certificate checks are off (--insecure). Use this only on a staging host you control.")
            context.check_hostname = False
            context.verify_mode = ssl.CERT_NONE
        self._opener = urllib.request.build_opener(
            _NoAutomaticHandling(), urllib.request.HTTPSHandler(context=context))
        # urllib adds its own User-agent; every request sets the header itself.
        self._opener.addheaders = []

    # ------------------------------------------------------------------ safety

    def address_problem(self, url: str) -> Optional[str]:
        """Return a reason to refuse the URL's host, or None when it is acceptable.

        A public page can redirect to an internal address. Without this check a crawl
        started from a public URL could be steered at the user's own network.
        """
        if self.allow_private:
            return None
        parts = urlsplit(url)
        host = parts.hostname or ""
        if host in self._approved_hosts:
            return self._approved_hosts[host]
        problem: Optional[str] = None
        try:
            if not is_public_address(host):
                problem = f"{host} is a private or local address"
        except ValueError:  # a name, not an IP literal
            if host == "localhost" or host.endswith((".localhost", ".local", ".internal")):
                problem = f"{host} is a local name"
            elif not self._uses_proxy(parts.scheme, host):
                try:
                    infos = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
                except OSError:
                    return None  # let the request itself report the DNS failure
                private = [info[4][0] for info in infos if not is_public_address(str(info[4][0]))]
                if private:
                    problem = f"{host} resolves to a private address ({private[0]})"
        self._approved_hosts[host] = problem
        return problem

    @staticmethod
    def _uses_proxy(scheme: str, host: str) -> bool:
        return bool(urllib.request.getproxies().get(scheme)) and not urllib.request.proxy_bypass(host)

    # ------------------------------------------------------------------ requests

    def fetch(self, url: str, method: str = "GET", headers: Optional[Dict[str, str]] = None) -> FetchResult:
        """Request one URL without following redirects. Network failures are returned, not raised."""
        try:
            target = normalize_url(url)
        except UrlError as exc:
            return FetchResult(url, url).set_error("invalid_url", str(exc))
        problem = self.address_problem(target)
        if problem:
            return FetchResult(url, target).set_error(
                "blocked_address", f"{problem}; pass --allow-private to audit local or staging hosts")
        host = host_of(target)
        result = FetchResult(url, target)
        for attempt in range(1, self.retries + 2):
            self.throttle.wait(host)
            result = self._request_once(url, target, method, headers or {})
            result.attempts = attempt
            retry_after = self._retry_wait(result)
            if retry_after is None or attempt > self.retries:
                break
            log.info("retrying %s in %.1fs (%s)", target, retry_after, result.error_type or result.status)
            self.throttle.pause(host, retry_after)
        return result

    def _retry_wait(self, result: FetchResult) -> Optional[float]:
        """Seconds to wait before a retry, or None when a retry is pointless or impolite."""
        if result.error_type in ("timeout", "connection", "bad_response"):
            return 1.0
        if result.status in (429, 503):
            wait = parse_retry_after(result.header("retry-after"))
            return 2.0 if wait is None else (wait if wait <= MAX_RETRY_WAIT else None)
        return None

    def _request_once(self, requested: str, url: str, method: str, headers: Dict[str, str]) -> FetchResult:
        result = FetchResult(requested, url)
        request = urllib.request.Request(url, method=method)
        request.add_header("User-Agent", self.user_agent)
        request.add_header("Accept", "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8")
        request.add_header("Accept-Encoding", "gzip, deflate")
        for name, value in {**self.extra_headers, **headers}.items():
            request.add_header(name, value)
        if self.basic_auth and self.auth_host == host_of(url):
            # Unredirected and bound to one host, so credentials never leave the staging site.
            token = b64encode(self.basic_auth.encode("utf-8")).decode("ascii")
            request.add_unredirected_header("Authorization", "Basic " + token)
        started = time.monotonic()
        try:
            with self._opener.open(request, timeout=self.timeout) as response:
                result.status = response.status
                result.headers = list(response.headers.items())
                result.elapsed_ms = int((time.monotonic() - started) * 1000)
                if method != "HEAD":
                    result.body, result.truncated = self._read_body(response, started)
        except urllib.error.URLError as exc:
            reason = exc.reason if isinstance(exc.reason, BaseException) else exc
            self._classify(result, reason)
        except (OSError, http.client.HTTPException, zlib.error, ValueError) as exc:
            self._classify(result, exc)
        if not result.elapsed_ms:
            result.elapsed_ms = int((time.monotonic() - started) * 1000)
        return result

    def _read_body(self, response: Any, started: float) -> Tuple[bytes, bool]:
        """Read and decompress the body up to the size limit."""
        encoding = (response.headers.get("Content-Encoding") or "").strip().lower()
        decoder = None
        if encoding in ("gzip", "x-gzip"):
            decoder = zlib.decompressobj(16 + zlib.MAX_WBITS)
        elif encoding == "deflate":
            decoder = zlib.decompressobj()
        # A server that drips bytes can hold a connection open far beyond the socket timeout.
        deadline = started + max(self.timeout * 4, 60)
        chunks: List[bytes] = []
        size = 0
        while size < self.max_body:
            if time.monotonic() > deadline:
                raise TimeoutError("the response body took too long to arrive")
            raw = response.read(65536)
            if not raw:
                break
            if decoder is not None:
                try:
                    raw = decoder.decompress(raw, self.max_body - size + 1)
                except zlib.error:
                    if encoding == "deflate" and not chunks:
                        # Some servers send raw deflate data without the zlib wrapper.
                        decoder = zlib.decompressobj(-zlib.MAX_WBITS)
                        raw = decoder.decompress(raw, self.max_body - size + 1)
                    else:
                        raise
            chunks.append(raw)
            size += len(raw)
        body = b"".join(chunks)
        return body[: self.max_body], len(body) >= self.max_body

    def _classify(self, result: FetchResult, exc: BaseException) -> None:
        if isinstance(exc, socket.gaierror):
            result.set_error("dns", f"host name did not resolve ({exc.strerror or exc})")
        elif isinstance(exc, ssl.SSLError) and getattr(exc, "verify_code", None) in UNKNOWN_ISSUER:
            result.set_error("tls_unverified", f"{getattr(exc, 'verify_message', exc)} (the site's certificate chain is incomplete, "
                                               "or this computer does not know the issuer)")
            if not self._issuer_warning:
                self._issuer_warning = True
                log.warning("A certificate could not be verified. If other networks accept the site, this computer lacks the root "
                            "certificate: run 'pip install certifi', or set SSL_CERT_FILE to a CA bundle.")
        elif isinstance(exc, ssl.SSLCertVerificationError):
            result.set_error("certificate", getattr(exc, "verify_message", None) or str(exc))
        elif isinstance(exc, ssl.SSLError):
            result.set_error("tls", f"no TLS connection ({exc.reason or exc})")
        elif isinstance(exc, (TimeoutError, socket.timeout)):
            result.set_error("timeout", str(exc) or "timed out")
        elif isinstance(exc, (ConnectionError, http.client.RemoteDisconnected)):
            result.set_error("connection", f"{type(exc).__name__}: {exc}")
        elif isinstance(exc, (http.client.HTTPException, zlib.error)):
            result.set_error("bad_response", f"{type(exc).__name__}: {exc}")
        else:
            result.set_error("network", f"{type(exc).__name__}: {exc}")

    def fetch_follow(self, url: str, method: str = "GET", max_hops: int = MAX_HOPS) -> FetchResult:
        """Follow HTTP redirects one by one and record every hop, loops included."""
        hops: List[Hop] = []
        seen: Set[str] = set()
        current = url
        while True:
            result = self.fetch(current, method)
            result.requested_url = url
            hop = Hop(result.url, result.status, result.location, None, result.elapsed_ms)
            hops.append(hop)
            result.hops = hops
            if result.error_type or result.status not in REDIRECT_CODES:
                return result
            if not result.location:
                return result.set_error("bad_redirect", f"HTTP {result.status} without a Location header")
            try:
                hop.next_url = normalize_url(result.location, result.url)
            except UrlError as exc:
                return result.set_error("bad_redirect", f"invalid Location {result.location!r}: {exc}")
            seen.add(result.url)
            if hop.next_url in seen:
                result.loop = True
                return result.set_error("redirect_loop", f"redirects back to {hop.next_url}")
            if len(hops) > max_hops:
                result.too_many_hops = True
                return result.set_error("too_many_redirects", f"more than {max_hops} redirects")
            current = hop.next_url


def parse_retry_after(value: Optional[str]) -> Optional[float]:
    """Parse a Retry-After header given as seconds or an HTTP date."""
    if not value:
        return None
    text = value.strip()
    if text.isdigit():
        return float(text)
    try:
        return max(0.0, parsedate_to_datetime(text).timestamp() - time.time())
    except (TypeError, ValueError):
        return None


_META_CHARSET = re.compile(rb"<meta[^>]+charset\s*=\s*[\"']?\s*([A-Za-z0-9_\-:.]+)", re.I)


def decode_body(body: bytes, content_type_header: Optional[str]) -> Tuple[str, str, str]:
    """Decode HTML bytes. Returns (text, charset, where the charset came from)."""
    candidates: List[Tuple[str, str]] = []
    if body.startswith(b"\xef\xbb\xbf"):
        candidates.append(("utf-8-sig", "bom"))
    elif body.startswith((b"\xff\xfe", b"\xfe\xff")):
        candidates.append(("utf-16", "bom"))
    header = re.search(r"charset\s*=\s*[\"']?([A-Za-z0-9_\-:.]+)", content_type_header or "", re.I)
    if header:
        candidates.append((header.group(1), "header"))
    meta = _META_CHARSET.search(body[:4096])
    if meta:
        candidates.append((meta.group(1).decode("ascii", "replace"), "meta"))
    for charset, source in candidates:
        try:
            return body.decode(charset, errors="replace"), charset.lower(), source
        except LookupError:
            log.debug("unknown charset %r from %s", charset, source)
    try:
        return body.decode("utf-8"), "utf-8", "assumed"
    except UnicodeDecodeError:
        return body.decode("cp1252", errors="replace"), "windows-1252", "assumed"


# --------------------------------------------------------------------------- CLI options

def add_http_args(parser: argparse.ArgumentParser) -> None:
    """Add the network options shared by scripts that send requests."""
    group = parser.add_argument_group("network")
    group.add_argument("--timeout", type=non_negative_float, default=DEFAULT_TIMEOUT, metavar="SECONDS",
                       help=f"time allowed per connection or read (default: {DEFAULT_TIMEOUT:g})")
    group.add_argument("--delay", type=non_negative_float, default=DEFAULT_DELAY, metavar="SECONDS",
                       help=f"minimum gap between requests to one host (default: {DEFAULT_DELAY:g})")
    group.add_argument("--concurrency", type=positive_int, default=4, metavar="N",
                       help="parallel requests, at most 16; --delay still applies (default: 4)")
    group.add_argument("--retries", type=int, default=1, metavar="N",
                       help="retries after timeouts, dropped connections, 429 and 503 (default: 1)")
    group.add_argument("--user-agent", default="default", metavar="NAME_OR_STRING",
                       help="a preset (%s) or a literal string" % ", ".join(USER_AGENT_PRESETS))
    group.add_argument("--allow-private", action="store_true",
                       help="permit localhost, private and link-local addresses (local or staging sites)")
    group.add_argument("--insecure", action="store_true",
                       help="skip TLS certificate checks; only for a staging host you control")
    group.add_argument("--basic-auth-env", metavar="VAR",
                       help="environment variable holding user:password for a protected staging site")


def client_from_args(args: argparse.Namespace, auth_url: Optional[str] = None) -> HttpClient:
    """Build an HttpClient from the options added by add_http_args."""
    if args.concurrency > 16:
        raise InputError("--concurrency is limited to 16 to protect the target site")
    if args.retries < 0 or args.retries > 5:
        raise InputError("--retries must be between 0 and 5")
    if args.timeout <= 0:
        raise InputError("--timeout must be greater than 0")
    credentials = None
    if args.basic_auth_env:
        credentials = os.environ.get(args.basic_auth_env)
        if not credentials or ":" not in credentials:
            raise InputError(f"environment variable {args.basic_auth_env} must hold user:password")
        if not auth_url:
            raise InputError("--basic-auth-env needs a --url, so credentials are bound to that host only")
    return HttpClient(
        user_agent=USER_AGENT_PRESETS.get(args.user_agent, args.user_agent),
        timeout=args.timeout,
        delay=args.delay,
        retries=args.retries,
        allow_private=args.allow_private,
        insecure=args.insecure,
        basic_auth=credentials,
        auth_host=host_of(normalize_url(auth_url)) if credentials and auth_url else None,
    )
