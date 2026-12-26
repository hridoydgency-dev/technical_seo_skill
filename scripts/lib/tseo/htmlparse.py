"""Extract SEO-relevant elements from HTML, tolerating malformed markup.

The parser tracks where the document head really ends. A browser closes the head at the
first element that is not allowed there, so a stray <div> or a tracking <img> above the
canonical tag moves that tag into the body, where Google ignores it. That failure is
invisible in the page source and is reported here as ``head_closed_by``.
"""
from __future__ import annotations

import re
from html.parser import HTMLParser
from typing import Any, Dict, List, Optional, Tuple

from .urls import UrlError, normalize_url

HEAD_ELEMENTS = {"base", "basefont", "bgsound", "link", "meta", "title", "noscript", "noframes",
                 "script", "style", "template", "head", "html"}
VOID_ELEMENTS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param",
                 "source", "track", "wbr"}
INVISIBLE = {"script", "style", "template", "svg", "title", "noscript"}
REGION_TAGS = {"nav", "header", "footer", "main", "aside"}
REGION_ROLES = {"navigation": "nav", "banner": "header", "contentinfo": "footer", "main": "main",
                "complementary": "aside"}
NON_HTTP_SCHEMES = re.compile(r"^(mailto|tel|sms|data|blob|whatsapp|viber|skype|callto|geo|maps|intent|market|"
                              r"file|ftp|webcal|javascript)\s*:", re.I)
SCRIPTED_NAVIGATION = re.compile(r"(location(\.href)?\s*=|location\.(assign|replace)\s*\(|window\.open\s*\(|"
                                 r"router\.(push|navigate)|navigate\s*\()", re.I)
# Containers that frameworks mount into. An empty one in the raw HTML means the content needs JavaScript.
APP_ROOT_IDS = {"root", "app", "__next", "__nuxt", "___gatsby", "svelte", "q-app"}
ROBOTS_META_NAMES = {"robots", "googlebot", "googlebot-news", "bingbot", "otherbot"}
_TRAIL = re.compile(r"breadcrumb", re.I)
_BAD_MARKED_SECTION = re.compile(r"<!\[(?!CDATA|if|endif|else|temp|ignore|include|rcdata)", re.I)
_SPACE = re.compile(r"\s+")


def clean_text(text: str) -> str:
    """Collapse whitespace and trim."""
    return _SPACE.sub(" ", text).strip()


class PageParser(HTMLParser):
    """Single-pass extractor. Call ``extract`` rather than using this class directly."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.doctype: Optional[str] = None
        self.lang: Optional[str] = None
        self.base_href: Optional[str] = None
        self.titles: List[Dict[str, Any]] = []
        self.metas: List[Dict[str, Any]] = []
        self.link_tags: List[Dict[str, Any]] = []
        self.headings: List[Tuple[int, str]] = []
        self.anchors: List[Dict[str, Any]] = []
        self.images: List[Dict[str, Any]] = []
        self.scripts: List[Dict[str, Any]] = []
        self.jsonld: List[Dict[str, Any]] = []
        self.itemtypes: List[str] = []
        self.rdfa_types: List[str] = []
        self.iframes: List[str] = []
        self.subresources: List[Tuple[str, str]] = []
        self.scripted_links: List[str] = []
        self.app_roots: List[str] = []
        self.inline_script_bytes = 0
        self.head_closed_by: Optional[str] = None
        self.head_risk: Optional[str] = None
        self.in_head = True
        self._stack: List[Tuple[str, Optional[str]]] = []
        self._text: List[str] = []
        self._main_text: List[str] = []
        self._article_text: List[str] = []
        self._content_text: List[str] = []
        self._capture: Optional[Dict[str, Any]] = None
        self._capture_tag: Optional[str] = None
        self._anchor: Optional[Dict[str, Any]] = None
        self._heading: Optional[Tuple[int, List[str]]] = None
        self._trail_depth: Optional[int] = None  # height of the stack where a breadcrumb trail opened

    # ------------------------------------------------------------------ context

    def _inside(self, *tags: str) -> bool:
        return any(tag in tags for tag, _ in self._stack)

    def _region(self) -> str:
        for _, region in reversed(self._stack):
            if region:
                return region
        return "body"

    def _update_head_state(self, tag: str) -> None:
        if not self.in_head or tag in HEAD_ELEMENTS or self._inside("svg", "template"):
            return
        if self._inside("noscript"):
            # A parser with scripting on treats <noscript> content as plain text and stays in the
            # head. One with scripting off closes the head here. Report the risk, assume the head.
            self.head_risk = self.head_risk or f"noscript > {tag}"
            return
        self._close_head(None if tag == "body" else tag)

    def _close_head(self, cause: Optional[str]) -> None:
        self.in_head = False
        self.head_closed_by = self.head_closed_by or cause
        # The element is no longer open, so later content belongs to the body.
        self._stack = [item for item in self._stack if item[0] != "head"]

    # ------------------------------------------------------------------ handlers

    def handle_decl(self, decl: str) -> None:
        if decl.lower().startswith("doctype") and self.doctype is None:
            self.doctype = clean_text(decl)

    def handle_startendtag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        # HTML ignores the slash on non-void elements, but closing them here keeps
        # XHTML-style markup such as <a .../> from swallowing the rest of the page.
        self.handle_starttag(tag, attrs)
        if tag not in VOID_ELEMENTS:
            self.handle_endtag(tag)

    def handle_starttag(self, tag: str, attr_list: List[Tuple[str, Optional[str]]]) -> None:
        attrs: Dict[str, str] = {}
        for name, value in attr_list:
            attrs.setdefault(name.lower(), value if value is not None else "")
        self._update_head_state(tag)

        if tag not in VOID_ELEMENTS:
            region = tag if tag in REGION_TAGS else REGION_ROLES.get(attrs.get("role", "").lower())
            self._stack.append((tag, region))
            if self._trail_depth is None and _TRAIL.search(" ".join(attrs.get(name, "") for name in ("class", "id", "aria-label", "itemtype"))):
                self._trail_depth = len(self._stack)
        if attrs.get("itemtype"):
            self.itemtypes.extend(attrs["itemtype"].split())
        if attrs.get("typeof"):
            self.rdfa_types.extend(attrs["typeof"].split())
        if attrs.get("id", "").lower() in APP_ROOT_IDS:
            self.app_roots.append(attrs["id"])

        handler = getattr(self, f"_start_{tag}", None)
        if handler:
            handler(attrs)
        elif re.fullmatch(r"h[1-6]", tag):
            self._heading = (int(tag[1]), [])
        if tag != "a" and SCRIPTED_NAVIGATION.search(attrs.get("onclick", "")):
            self.scripted_links.append(f"<{tag} onclick>")

    def _start_html(self, attrs: Dict[str, str]) -> None:
        if self.lang is None:
            self.lang = attrs.get("lang") or attrs.get("xml:lang") or None

    def _start_base(self, attrs: Dict[str, str]) -> None:
        if self.base_href is None and attrs.get("href"):
            self.base_href = attrs["href"].strip()

    def _start_title(self, attrs: Dict[str, str]) -> None:
        if not self._inside("svg"):
            self._capture = {"text": [], "in_head": self.in_head}
            self._capture_tag = "title"

    def _start_meta(self, attrs: Dict[str, str]) -> None:
        name = attrs.get("name") or attrs.get("property") or attrs.get("http-equiv") or attrs.get("itemprop") or ""
        self.metas.append({
            "name": name.strip().lower(),
            "content": attrs.get("content", "").strip(),
            "http_equiv": "http-equiv" in attrs,
            "in_head": self.in_head,
            "in_noscript": self._inside("noscript"),
        })

    def _start_link(self, attrs: Dict[str, str]) -> None:
        self.link_tags.append({**attrs, "_rel": attrs.get("rel", "").lower().split(), "_in_head": self.in_head,
                               "_risk": self.head_risk})
        rel = attrs.get("rel", "").lower().split()
        if "stylesheet" in rel and attrs.get("href"):
            self.subresources.append(("stylesheet", attrs["href"]))

    def _start_a(self, attrs: Dict[str, str]) -> None:
        self._finish_anchor()  # anchors cannot nest; a new one closes the previous one
        self._anchor = {
            "raw": attrs.get("href"),
            "rel": attrs.get("rel", "").lower().split(),
            "title": clean_text(attrs.get("title", "")),
            "aria": clean_text(attrs.get("aria-label", "")),
            "scripted": bool(attrs.get("onclick") or attrs.get("routerlink") or attrs.get("ng-click")
                             or attrs.get("data-href")),
            "hreflang": attrs.get("hreflang"),
            "region": self._region(),
            "noscript": self._inside("noscript"),
            "breadcrumb": self._trail_depth is not None,
            "tag": "a",
            "_text": [],
        }

    def _start_area(self, attrs: Dict[str, str]) -> None:
        self.anchors.append({
            "raw": attrs.get("href"), "rel": attrs.get("rel", "").lower().split(), "title": "", "aria": "",
            "scripted": False, "hreflang": None, "region": self._region(), "noscript": self._inside("noscript"),
            "tag": "area", "text": clean_text(attrs.get("alt", "")),
        })

    def _start_img(self, attrs: Dict[str, str]) -> None:
        self.images.append({
            "src": attrs.get("src", "").strip(),
            "lazy_src": (attrs.get("data-src") or attrs.get("data-lazy-src") or attrs.get("data-original") or "").strip(),
            "srcset": bool(attrs.get("srcset") or attrs.get("data-srcset")),
            "alt": attrs.get("alt"),
            "width": attrs.get("width") or None,
            "height": attrs.get("height") or None,
            "loading": attrs.get("loading", "").lower() or None,
            "fetchpriority": attrs.get("fetchpriority", "").lower() or None,
            "decorative": attrs.get("role", "").lower() in ("presentation", "none") or attrs.get("aria-hidden") == "true",
            "in_link": self._anchor is not None,
            "region": self._region(),
            "noscript": self._inside("noscript"),
        })
        if attrs.get("src"):
            self.subresources.append(("image", attrs["src"]))
        if self._anchor is not None and attrs.get("alt"):
            self._anchor.setdefault("_alts", []).append(attrs["alt"])

    def _start_script(self, attrs: Dict[str, str]) -> None:
        kind = attrs.get("type", "").split(";")[0].strip().lower()
        if kind == "application/ld+json":
            self._capture = {"text": [], "in_head": self.in_head}
            self._capture_tag = "script"
            return
        self.scripts.append({"src": attrs.get("src", "").strip(), "async": "async" in attrs, "defer": "defer" in attrs,
                             "type": kind, "in_head": self.in_head})
        if attrs.get("src"):
            self.subresources.append(("script", attrs["src"]))

    def _start_iframe(self, attrs: Dict[str, str]) -> None:
        if attrs.get("src"):
            self.iframes.append(attrs["src"].strip())
            self.subresources.append(("iframe", attrs["src"]))

    def _start_form(self, attrs: Dict[str, str]) -> None:
        if attrs.get("action"):
            self.subresources.append(("form", attrs["action"]))

    def _start_source(self, attrs: Dict[str, str]) -> None:
        if attrs.get("src"):
            self.subresources.append(("media", attrs["src"]))

    _start_video = _start_source
    _start_audio = _start_source

    def handle_endtag(self, tag: str) -> None:
        if self._capture is not None and tag == self._capture_tag:
            text = "".join(self._capture["text"])
            if tag == "title":
                self.titles.append({"text": clean_text(text), "in_head": self._capture["in_head"]})
            else:
                self.jsonld.append({"raw": text.strip(), "in_head": self._capture["in_head"]})
            self._capture = self._capture_tag = None
        if tag == "a":
            self._finish_anchor()
        elif re.fullmatch(r"h[1-6]", tag) and self._heading:
            level, parts = self._heading
            self.headings.append((level, clean_text("".join(parts))))
            self._heading = None
        elif tag == "head":
            self.in_head = False
        # Pop to the matching open element. An unmatched end tag is ignored, as browsers do.
        for index in range(len(self._stack) - 1, -1, -1):
            if self._stack[index][0] == tag:
                del self._stack[index:]
                break
        if self._trail_depth is not None and len(self._stack) < self._trail_depth:
            self._trail_depth = None

    def handle_data(self, data: str) -> None:
        if self._capture is not None:
            self._capture["text"].append(data)
            return
        if self._stack and self._stack[-1][0] == "script":
            self.inline_script_bytes += len(data)
            return
        if not data.strip():
            if self._anchor is not None:
                self._anchor["_text"].append(" ")
            if self._heading:
                self._heading[1].append(" ")
            return
        if self._inside(*INVISIBLE):
            return
        if self.in_head:
            self._close_head("text")  # bare text also ends the head in a browser
        if self._anchor is not None:
            self._anchor["_text"].append(data)
        if self._heading:
            self._heading[1].append(data)
        self._text.append(data)
        region = self._region()
        if region == "main":
            self._main_text.append(data)
        if self._inside("article"):
            self._article_text.append(data)
        if region in ("body", "main"):
            self._content_text.append(data)

    def _finish_anchor(self) -> None:
        if self._anchor is None:
            return
        anchor, self._anchor = self._anchor, None
        text = clean_text("".join(anchor.pop("_text")))
        alts = clean_text(" ".join(anchor.pop("_alts", [])))
        # The same fallback order Google documents: link text, image alt, title attribute.
        anchor["text"] = text or alts or anchor["aria"] or anchor["title"]
        self.anchors.append(anchor)

    def finish(self) -> None:
        """Flush state left open by truncated or malformed documents."""
        self.close()
        self._finish_anchor()
        if self._heading:
            level, parts = self._heading
            self.headings.append((level, clean_text("".join(parts))))
            self._heading = None
        if self._capture is not None and self._capture_tag == "script":
            self.jsonld.append({"raw": "".join(self._capture["text"]).strip(), "in_head": self._capture["in_head"],
                                "unclosed": True})

    @property
    def text(self) -> str:
        return clean_text(" ".join(self._text))

    @property
    def main_text(self) -> str:
        """Text of <main>, else <article>, else everything outside nav, header, footer and aside."""
        for parts in (self._main_text, self._article_text, self._content_text):
            text = clean_text(" ".join(parts))
            if text:
                return text
        return self.text


def _link_state(raw: Optional[str], scripted: bool) -> Optional[str]:
    """Return why a link is not a normal crawlable URL, or None when it is."""
    if raw is None:
        return "scripted-only" if scripted else "no-href"
    value = raw.strip()
    if not value:
        return "empty-href"
    if value.startswith("#"):
        return "hash-route" if re.match(r"^#!?/", value) else "fragment"
    if value.lower().startswith("javascript:"):
        return "javascript"
    if NON_HTTP_SCHEMES.match(value):
        return "non-http"
    return None


def extract(html: str, url: str) -> Dict[str, Any]:
    """Parse ``html`` served at ``url`` and return a JSON-serialisable dictionary."""
    parser = PageParser()
    warnings: List[str] = []
    try:
        parser.feed(_BAD_MARKED_SECTION.sub("&lt;![", html))
    except (AssertionError, ValueError) as exc:
        # Python's parser gives up on a few kinds of broken markup. Keep what was read and say so.
        warnings.append(f"HTML parsing stopped early: {exc}")
    parser.finish()

    base = url
    if parser.base_href:
        try:
            base = normalize_url(parser.base_href, url, keep_fragment=False)
        except UrlError as exc:
            warnings.append(f"invalid <base href>: {exc}")

    def resolve(raw: str) -> Tuple[Optional[str], Optional[str]]:
        try:
            return normalize_url(raw, base), None
        except UrlError as exc:
            return None, str(exc)

    canonicals, hreflang, alternates_media, preloads = [], [], [], []
    amphtml = None
    for tag in parser.link_tags:
        rel, href = tag["_rel"], (tag.get("href") or "").strip()
        if "canonical" in rel:
            resolved, problem = resolve(href) if href else (None, "empty href")
            ignored = [name for name in ("hreflang", "lang", "media", "type") if name in tag]
            canonicals.append({"href": href, "url": resolved, "in_head": tag["_in_head"], "source": "html",
                               "relative": not re.match(r"^https?://", href, re.I), "fragment": "#" in href,
                               "ignored_attributes": ignored, "problem": problem, "head_risk": tag["_risk"]})
        if "alternate" in rel and "hreflang" in tag:
            resolved, problem = resolve(href) if href else (None, "empty href")
            hreflang.append({"lang": tag["hreflang"].strip(), "href": href, "url": resolved, "source": "html",
                             "in_head": tag["_in_head"], "relative": not re.match(r"^https?://", href, re.I),
                             "problem": problem, "media": tag.get("media")})
        elif "alternate" in rel and tag.get("media"):
            alternates_media.append({"media": tag["media"], "url": resolve(href)[0]})
        if "amphtml" in rel:
            amphtml = resolve(href)[0]
        if "preload" in rel or "preconnect" in rel:
            preloads.append({"rel": " ".join(rel), "as": tag.get("as"), "href": href,
                             "fetchpriority": tag.get("fetchpriority")})

    links = []
    for anchor in parser.anchors:
        raw = anchor["raw"]
        state = _link_state(raw, anchor["scripted"])
        resolved, problem = (None, None) if state else resolve(raw or "")
        if state is None and resolved is None:
            state = "invalid"
        links.append({
            "url": resolved, "raw": raw, "text": anchor["text"][:200], "rel": anchor["rel"],
            "nofollow": bool({"nofollow", "sponsored", "ugc"} & set(anchor["rel"])),
            "region": anchor["region"], "noscript": anchor["noscript"], "problem": state, "detail": problem,
            **({"breadcrumb": True} if anchor.get("breadcrumb") else {}),
        })

    metas = [meta for meta in parser.metas if not meta["in_noscript"]]

    def meta_values(name: str) -> List[str]:
        return [meta["content"] for meta in metas if meta["name"] == name]

    refresh = next((meta["content"] for meta in metas if meta["name"] == "refresh" and meta["http_equiv"]), None)
    text, main_text = parser.text, parser.main_text
    return {
        "doctype": parser.doctype,
        "lang": parser.lang,
        "base_href": parser.base_href,
        "titles": parser.titles,
        "title": parser.titles[0]["text"] if parser.titles else None,
        "descriptions": meta_values("description"),
        "description": next(iter(meta_values("description")), None),
        "meta_robots": [{"name": meta["name"], "content": meta["content"], "in_head": meta["in_head"]}
                        for meta in metas if meta["name"] in ROBOTS_META_NAMES],
        "viewport": next(iter(meta_values("viewport")), None),
        "generator": next(iter(meta_values("generator")), None),
        "open_graph": {meta["name"]: meta["content"] for meta in reversed(metas) if meta["name"].startswith(("og:", "article:", "product:"))},
        "meta_refresh": parse_meta_refresh(refresh, base) if refresh is not None else None,
        "canonicals": canonicals,
        "hreflang": hreflang,
        "alternate_media": alternates_media,
        "amphtml": amphtml,
        "preloads": preloads,
        "headings": [[level, heading[:300]] for level, heading in parser.headings],
        "h1": [heading for level, heading in parser.headings if level == 1],
        "links": links,
        "scripted_links": parser.scripted_links,
        "images": parser.images,
        "scripts": parser.scripts,
        "stylesheets": [resolve(src)[0] or src for kind, src in parser.subresources if kind == "stylesheet"],
        "inline_script_bytes": parser.inline_script_bytes,
        "jsonld": parser.jsonld,
        "microdata_types": sorted(set(parser.itemtypes)),
        "rdfa_types": sorted(set(parser.rdfa_types)),
        "iframes": parser.iframes,
        "insecure_resources": [[kind, src] for kind, src in parser.subresources
                               if url.startswith("https://") and src.strip().lower().startswith("http://")],
        "app_roots": parser.app_roots,
        "head_closed_by": parser.head_closed_by,
        "head_risk": parser.head_risk,
        "text": text,
        "main_text": main_text,
        "word_count": count_words(text),
        "main_word_count": count_words(main_text),
        "warnings": warnings,
    }


def parse_meta_refresh(content: str, base: str) -> Dict[str, Any]:
    """Parse the content of a meta refresh tag into delay and target."""
    match = re.match(r"^\s*(\d+(?:\.\d+)?)\s*(?:[;,]\s*(?:url\s*=\s*)?[\"']?(.*?)[\"']?\s*)?$", content, re.I | re.S)
    if not match:
        return {"raw": content, "delay": None, "url": None}
    target = None
    if match.group(2):
        try:
            target = normalize_url(match.group(2), base)
        except UrlError:
            target = None
    return {"raw": content, "delay": float(match.group(1)), "url": target}


_CJK = re.compile(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\u0e00-\u0e7f]")
_WORD = re.compile(r"\w+(?:['\u2019\-]\w+)*", re.UNICODE)


def count_words(text: str) -> int:
    """Count words. Chinese, Japanese and Thai have no spaces, so characters are counted at half a word."""
    cjk = len(_CJK.findall(text))
    return len(_WORD.findall(_CJK.sub(" ", text))) + cjk // 2
