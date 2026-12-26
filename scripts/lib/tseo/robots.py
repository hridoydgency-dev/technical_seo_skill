"""Robots.txt parsing and matching according to RFC 9309 and Google's published rules.

Python's urllib.robotparser applies the first matching rule and has no wildcard support,
so its answers differ from Googlebot's. This module uses longest-match precedence with
allow winning ties, wildcards, group merging and the documented 500 KiB limit. Where
Google's open source parser (github.com/google/robotstxt) is more forgiving than the
standard, the line is applied as Google applies it and reported, because other crawlers
may ignore it.
"""
from __future__ import annotations

import difflib
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple
from urllib.parse import quote, urlsplit

from .net import FetchResult, HttpClient
from .urls import UrlError, normalize_url

MAX_ROBOTS_BYTES = 500 * 1024
UNREACHABLE = "robots.txt unreachable"
_UNRESERVED = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~")
SUPPORTED_BY_GOOGLE = {"user-agent", "allow", "disallow", "sitemap"}
# Recognised by at least one other crawler, or historically common.
KNOWN_UNSUPPORTED = {"crawl-delay", "noindex", "nofollow", "noarchive", "host", "clean-param", "request-rate",
                     "visit-time", "content-signal", "content-usage"}
# The exact typos Google's parser accepts.
ACCEPTED_TYPOS = {"useragent": "user-agent", "user agent": "user-agent", "dissallow": "disallow",
                  "dissalow": "disallow", "disalow": "disallow", "diasllow": "disallow", "disallaw": "disallow",
                  "site-map": "sitemap"}

# Tokens tried in order for crawlers that obey a more general group when they have none of their own.
AGENT_FALLBACKS = {
    "googlebot-image": ["googlebot-image", "googlebot"],
    "googlebot-news": ["googlebot-news", "googlebot"],
    "googlebot-video": ["googlebot-video", "googlebot"],
    "google-inspectiontool": ["google-inspectiontool", "googlebot"],
    "applebot": ["applebot", "googlebot"],
}
# Google documents that these crawlers ignore the * group and must be named explicitly.
IGNORE_WILDCARD_GROUP = {"adsbot-google", "adsbot-google-mobile", "mediapartners-google"}

# Vendor-documented crawlers and what each one is for (see references/ai-search-discoverability.md).
DOCUMENTED_CRAWLERS: Tuple[Tuple[str, str, str], ...] = (
    ("Googlebot", "Google", "search index, including Search AI features"),
    ("Google-Extended", "Google", "control token: Gemini training and grounding outside Search"),
    ("Bingbot", "Microsoft", "search index"),
    ("OAI-SearchBot", "OpenAI", "ChatGPT search results"),
    ("GPTBot", "OpenAI", "model training"),
    ("ChatGPT-User", "OpenAI", "user-triggered fetch; robots.txt may not apply"),
    ("Claude-SearchBot", "Anthropic", "search quality"),
    ("ClaudeBot", "Anthropic", "model training"),
    ("Claude-User", "Anthropic", "user-triggered fetch"),
    ("PerplexityBot", "Perplexity", "Perplexity search results"),
    ("Perplexity-User", "Perplexity", "user-triggered fetch; generally ignores robots.txt"),
    ("Applebot", "Apple", "Siri, Spotlight and Safari search"),
    ("Applebot-Extended", "Apple", "control token: Apple model training"),
)


@dataclass
class Rule:
    """One allow or disallow line."""

    allow: bool
    path: str
    line: int
    pattern: "re.Pattern[str]" = field(repr=False, default=re.compile(""))
    length: int = 0

    def __post_init__(self) -> None:
        normalized = _normalize_match_path(self.path)
        self.length = len(normalized)
        anchored = normalized.endswith("$")
        body = normalized[:-1] if anchored else normalized
        regex = ".*".join(re.escape(part) for part in re.split(r"\*+", body))
        self.pattern = re.compile(regex + ("$" if anchored else ""), re.S)

    def text(self) -> str:
        return f"{'Allow' if self.allow else 'Disallow'}: {self.path}"


def _normalize_match_path(path: str) -> str:
    """Put a rule path and a URL path into one comparable percent-encoded form."""
    def fix(match: "re.Match[str]") -> str:
        char = chr(int(match.group(1), 16))
        return char if char in _UNRESERVED else "%" + match.group(1).upper()

    path = re.sub(r"%([0-9A-Fa-f]{2})", fix, path)
    return quote(path, safe="/:@!$&'()*+,;=?[]|%~#", encoding="utf-8", errors="replace")


@dataclass
class Decision:
    """Result of checking one URL for one crawler."""

    allowed: bool
    rule: Optional[Rule] = None
    group: Optional[str] = None

    def explain(self) -> str:
        if self.rule is None:
            # Only an unreadable file blocks without a rule.
            return ("no matching rule" if self.group else "no group applies") if self.allowed else UNREACHABLE
        return f"line {self.rule.line}: {self.rule.text()} (group: {self.group})"


class RobotsFile:
    """A parsed robots.txt file."""

    def __init__(self, text: str = "", url: str = "") -> None:
        self.url = url
        self.text = text
        self.groups: Dict[str, List[Rule]] = {}
        self.agent_names: Dict[str, str] = {}
        self.sitemaps: List[Tuple[str, int]] = []
        self.crawl_delays: Dict[str, float] = {}
        self.findings: List[Dict[str, Any]] = []
        self._parse(text)

    def _note(self, severity: str, line: int, code: str, message: str) -> None:
        self.findings.append({"severity": severity, "line": line, "code": code, "message": message})

    def _parse(self, text: str) -> None:
        encoded = text.encode("utf-8", errors="replace")
        if len(encoded) > MAX_ROBOTS_BYTES:
            self._note("high", 0, "too_large",
                       f"The file is {len(encoded):,} bytes. Google ignores everything after {MAX_ROBOTS_BYTES:,} bytes.")
            text = encoded[:MAX_ROBOTS_BYTES].decode("utf-8", errors="ignore")
        if text.startswith("\ufeff"):
            text = text[1:]
        if re.match(r"\s*<(!doctype|html|head|body)", text, re.I):
            self._note("high", 1, "html_content", "The response is an HTML page, not a robots.txt file.")
            return
        current: List[str] = []
        collecting_agents = False
        for number, raw in enumerate(re.split(r"\r\n|\r|\n", text), start=1):
            line = raw.split("#", 1)[0].strip()
            if not line:
                continue
            name, colon, value = line.partition(":")
            if not colon:
                words = line.split()
                if len(words) != 2:
                    self._note("medium", number, "no_colon", f"Ignored, no colon separator: {line[:80]!r}")
                    continue
                name, value = words
                self._note("medium", number, "no_colon",
                           "The colon is missing. Google's parser accepts the line; other crawlers may ignore it.")
            name, value = name.strip(), value.strip()
            key = name.lower()
            if key in ACCEPTED_TYPOS:
                self._note("medium", number, "misspelled", f"{name!r} should be {ACCEPTED_TYPOS[key]!r}. Google's parser "
                                                           "accepts this typo; other crawlers may ignore the line.")
                key = ACCEPTED_TYPOS[key]
            if key == "user-agent":
                token = self._product_token(value)
                if not token:
                    # The group still starts here. Its rules apply to no crawler Google knows by name.
                    self._note("medium", number, "bad_agent",
                               f"{value[:60]!r} is not a valid product token (letters, hyphen and underscore).")
                    token = f"invalid:{value.lower()[:60]}"
                if not collecting_agents:
                    current = []
                collecting_agents = True
                current.append(token)
                self.groups.setdefault(token, [])
                self.agent_names.setdefault(token, value)
            elif key in ("allow", "disallow"):
                collecting_agents = False
                if not current:
                    self._note("high", number, "rule_without_group", f"Ignored, no User-agent line above it: {line[:80]!r}")
                    continue
                if not value:
                    continue  # an empty Disallow means nothing is disallowed
                path = value
                if re.match(r"^https?://", value, re.I):
                    self._note("high", number, "absolute_url_rule",
                               "Rules take a path, not a full URL. This line matches nothing useful.")
                elif value[0] not in "/*$":
                    self._note("high", number, "missing_slash",
                               f"The path should start with '/': {value[:80]!r}. Behaviour differs between crawlers.")
                    path = "/" + value
                rules = [Rule(key == "allow", path, number)]
                folder, slash, page = path.rpartition("/")
                if key == "allow" and slash and page.startswith("index.htm"):
                    # Google's parser also lets "Allow: /index.html" open the folder URL itself.
                    rules.append(Rule(True, folder + "/$", number))
                for token in current:
                    self.groups[token].extend(rules)
            elif key == "sitemap":
                self.sitemaps.append((value, number))
                if not re.match(r"^https?://", value, re.I):
                    self._note("medium", number, "relative_sitemap", "Sitemap must be a full URL including the protocol.")
            elif key == "crawl-delay":
                # Fields other than allow and disallow do not end a run of User-agent lines.
                try:
                    delay = float(value)
                    for token in current or ["*"]:
                        self.crawl_delays[token] = delay
                except ValueError:
                    self._note("low", number, "bad_crawl_delay", f"Crawl-delay is not a number: {value!r}")
                self._note("info", number, "crawl_delay", "Google ignores Crawl-delay. Bing and Anthropic honour it.")
            elif key in KNOWN_UNSUPPORTED:
                severity = "high" if key in ("noindex", "nofollow") else "info"
                self._note(severity, number, "unsupported", f"Google does not support {name!r} in robots.txt.")
            else:
                similar = difflib.get_close_matches(key, sorted(SUPPORTED_BY_GOOGLE), n=1, cutoff=0.75)
                if similar:
                    self._note("high", number, "misspelled", f"{name!r} is ignored. Did you mean {similar[0]!r}?")
                else:
                    self._note("low", number, "unknown_field", f"Unknown field {name!r} is ignored.")

    @staticmethod
    def _product_token(value: str) -> str:
        if re.match(r"\*(\s|$)", value.strip()):
            return "*"
        match = re.match(r"[A-Za-z_-]+", value.strip())
        return match.group(0).lower() if match else ""

    def group_for(self, agent: str) -> Optional[str]:
        """Return the token of the group a crawler obeys, or None when none applies."""
        token = self._product_token(agent)
        for candidate in AGENT_FALLBACKS.get(token, [token]):
            if candidate in self.groups:
                return candidate
        if "*" in self.groups and token not in IGNORE_WILDCARD_GROUP:
            return "*"
        return None

    def check(self, url: str, agent: str = "Googlebot") -> Decision:
        """Decide whether ``agent`` may crawl ``url``."""
        parts = urlsplit(url)
        path = parts.path or "/"
        if path == "/robots.txt":
            return Decision(True, None, "always allowed")
        target = _normalize_match_path(path + ("?" + parts.query if parts.query else ""))
        group = self.group_for(agent)
        if group is None:
            return Decision(True)
        best: Optional[Rule] = None
        for rule in self.groups[group]:
            if rule.pattern.match(target) and (
                    best is None or rule.length > best.length
                    or (rule.length == best.length and rule.allow and not best.allow)):
                best = rule
        return Decision(best.allow if best else True, best, group)

    def crawl_delay(self, agent: str) -> Optional[float]:
        group = self.group_for(agent)
        return self.crawl_delays.get(group) if group else None

    def blocks_everything(self, agent: str = "Googlebot") -> bool:
        return not self.check("https://example.com/", agent).allowed and \
            not self.check("https://example.com/any-page", agent).allowed


@dataclass
class RobotsState:
    """Robots.txt as a crawler experiences it, including unavailable files."""

    url: str
    status: Optional[int]
    robots: RobotsFile
    availability: str  # "ok", "absent", "unreachable" or "blocked_address"
    detail: str

    def check(self, url: str, agent: str = "Googlebot") -> Decision:
        if self.availability in ("unreachable", "blocked_address"):
            return Decision(False)
        return self.robots.check(url, agent)


def interpret_status(status: Optional[int], error: Optional[str] = None) -> Tuple[str, str]:
    """Map a robots.txt response to (availability, explanation) using Google's documented handling."""
    if status is None:
        return "unreachable", (f"No response ({error}). Google generally stops crawling the site until this is resolved.")
    if 200 <= status < 300:
        return "ok", "Parsed as served."
    if status == 429 or status >= 500:
        return "unreachable", (f"HTTP {status}. Google stops crawling for 12 hours, then uses its last good copy for up "
                               "to 30 days.")
    if 400 <= status < 500:
        return "absent", f"HTTP {status}. Google treats this as no robots.txt: everything may be crawled."
    return "absent", f"HTTP {status} after redirects. Google treats an unresolved redirect as a 404."


def load_robots(client: HttpClient, site_url: str) -> RobotsState:
    """Fetch and parse robots.txt for the protocol, host and port of ``site_url``."""
    try:
        parts = urlsplit(normalize_url(site_url))
    except UrlError as exc:
        return RobotsState(site_url, None, RobotsFile(), "unreachable", str(exc))
    robots_url = f"{parts.scheme}://{parts.netloc}/robots.txt"
    result: FetchResult = client.fetch_follow(robots_url, max_hops=5)
    if result.error_type == "blocked_address":
        return RobotsState(robots_url, None, RobotsFile(url=robots_url), "blocked_address", result.error or "")
    if result.error_type in ("redirect_loop", "too_many_redirects", "bad_redirect"):
        return RobotsState(robots_url, result.status, RobotsFile(url=robots_url), "absent",
                           f"{result.error}. Google treats this as a 404.")
    availability, detail = interpret_status(result.status, result.error)
    text = result.body.decode("utf-8", errors="replace") if availability == "ok" else ""
    return RobotsState(robots_url, result.status, RobotsFile(text, robots_url), availability, detail)


def access_matrix(state: RobotsState, urls: Sequence[str]) -> List[Dict[str, Any]]:
    """Check documented search and AI crawlers against a list of URLs."""
    rows = []
    for token, vendor, purpose in DOCUMENTED_CRAWLERS:
        decisions = [state.check(url, token) for url in urls]
        blocked = [url for url, decision in zip(urls, decisions) if not decision.allowed]
        group = state.robots.group_for(token)
        rows.append({
            "crawler": token, "vendor": vendor, "purpose": purpose,
            "access": "allowed" if not blocked else ("blocked" if len(blocked) == len(urls) else "partly blocked"),
            "group_used": group or "none", "blocked_examples": blocked[:3],
        })
    return rows
