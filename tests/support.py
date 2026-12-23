"""Shared test helpers: import path, fixture site and command-line runner."""
from __future__ import annotations

import argparse
import contextlib
import gzip
import importlib.util
import json
import os
import re
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple, Union
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
LIB = SCRIPTS / "lib"
ALL_SCRIPTS = sorted(path.relative_to(SCRIPTS).as_posix() for path in SCRIPTS.rglob("*.py") if "lib" not in path.relative_to(SCRIPTS).parts)
if str(LIB) not in sys.path:
    sys.path.insert(0, str(LIB))

Response = Tuple[int, Dict[str, str], bytes]
Route = Union[Response, Callable[[BaseHTTPRequestHandler], Response]]

FILLER = ("Our workshop repairs leather boots and trail shoes by hand. Every pair is cleaned, resoled and tested "
          "before it leaves the bench, and the price is agreed before work starts. Most repairs take five working "
          "days and we post finished shoes back in a padded box with care instructions inside. ")


@lru_cache(maxsize=None)
def load_script(script: str) -> Any:
    """Import a command-line script as a module."""
    spec = importlib.util.spec_from_file_location("cli_" + re.sub(r"\W", "_", script), SCRIPTS / script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class _Captured(Exception):
    """Stops a script at the moment it would read its command line."""


@lru_cache(maxsize=None)
def script_parser(script: str) -> argparse.ArgumentParser:
    """The argument parser a script builds, without running the script."""
    parsers = []

    def stop(self: argparse.ArgumentParser, args: Any = None, namespace: Any = None) -> None:
        parsers.append(self)
        raise _Captured

    with mock.patch.object(argparse.ArgumentParser, "parse_args", stop), contextlib.suppress(_Captured):
        load_script(script).main([])
    return parsers[0]


def page(title: Optional[str] = "Page", *, head: str = "", body: str = "", description: Optional[str] = "auto",
         h1: Optional[str] = "auto", lang: str = "en", canonical: Optional[str] = None, text: Optional[str] = None) -> str:
    """Build a small HTML page. Arguments set to None leave the element out."""
    parts = ["<!doctype html>", f'<html lang="{lang}"><head><meta charset="utf-8">',
             '<meta name="viewport" content="width=device-width, initial-scale=1">']
    if title is not None:
        parts.append(f"<title>{title}</title>")
    if description is not None:
        value = f"About {title}: what it covers and who it helps." if description == "auto" else description
        parts.append(f'<meta name="description" content="{value}">')
    if canonical:
        parts.append(f'<link rel="canonical" href="{canonical}">')
    parts.append(head + "</head><body><main>")
    if h1 is not None:
        parts.append(f"<h1>{title if h1 == 'auto' else h1}</h1>")
    # A unique sentence keeps unrelated fixture pages from looking like near duplicates.
    unique = f"{title} " * 25
    parts.append(f"<p>{text if text is not None else FILLER + unique}</p>{body}</main></body></html>")
    return "\n".join(parts)


def html(content: str, status: int = 200, **headers: str) -> Response:
    named = {name.replace("_", "-"): value for name, value in headers.items()}
    return status, {"Content-Type": "text/html; charset=utf-8", **named}, content.encode("utf-8")


def redirect(target: Optional[str], status: int = 301) -> Response:
    return status, ({"Location": target} if target is not None else {}), b""


def links(*targets: str) -> str:
    return "<ul>" + "".join(f'<li><a href="{target}">Go to {target.strip("/") or "home"}</a></li>'
                            for target in targets) + "</ul>"


class FixtureSite:
    """A threaded local web server whose routes are a dictionary."""

    def __init__(self, routes: Optional[Dict[str, Route]] = None) -> None:
        self.routes: Dict[str, Route] = dict(routes or {})
        self.requests: List[Tuple[str, str, Dict[str, str]]] = []
        site = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def _serve(self) -> None:
                site.requests.append((self.command, self.path, dict(self.headers.items())))
                route = site.routes.get(self.path)
                if route is None:
                    route = site.routes.get(self.path.split("?", 1)[0], site.routes.get("*", html(page("Not found"), 404)))
                status, headers, body = route(self) if callable(route) else route
                self.send_response(status)
                for name, value in headers.items():
                    for item in value.split("\n"):
                        self.send_header(name, item)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                if self.command != "HEAD":
                    try:
                        self.wfile.write(body)
                    except (BrokenPipeError, ConnectionError):
                        pass

            do_GET = do_HEAD = _serve

            def log_message(self, *args: Any) -> None:
                """Keep test output quiet."""

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"
        # A short poll keeps shutdown fast; the default half second dominates the test run.
        self._thread = threading.Thread(target=self.server.serve_forever, args=(0.01,), daemon=True)

    def url(self, path: str = "/") -> str:
        return self.base + path

    def __enter__(self) -> "FixtureSite":
        self._thread.start()
        return self

    def __exit__(self, *exc: Any) -> None:
        self.server.shutdown()
        self.server.server_close()


def html_record(url: str, content: str, **fields: Any) -> Dict[str, Any]:
    """A page record built from HTML text, reclassified after extra fields are set."""
    from tseo.crawler import record_from_html
    from tseo.records import classify
    record = {**record_from_html(content, url), **fields}
    record["indexability"] = classify(record)
    return record


def plain_record(url: str, status: Optional[int], **fields: Any) -> Dict[str, Any]:
    """A record without HTML, such as a redirect or an error."""
    from tseo.records import classify
    record = {"url": url, "status": status, "error": None, "redirect_to": None, "headers": {}, "x_robots_tag": [], "robots": None, **fields}
    record["indexability"] = classify(record)
    return record


def codes(issues: Any) -> set:
    return {issue["code"] for issue in issues}


def slow(seconds: float) -> Route:
    def respond(_: BaseHTTPRequestHandler) -> Response:
        time.sleep(seconds)
        return html(page("Slow"))
    return respond


def jsonld(data: Any) -> str:
    return f'<script type="application/ld+json">{data if isinstance(data, str) else json.dumps(data)}</script>'


def audit_site(base: str) -> Dict[str, Route]:
    """Routes of the fixture site used by crawler, analysis and pipeline tests. Each page has one known fault."""
    def hreflang(**targets: str) -> str:
        return "".join(f'<link rel="alternate" hreflang="{lang.replace("_", "-")}" href="{base}{path}">'
                       for lang, path in targets.items())

    pages_sitemap = "".join(f"<url><loc>{base}{path}</loc><lastmod>2026-11-0{index % 9 + 1}</lastmod></url>" for index, path in
                            enumerate(["/", "/about", "/old-page", "/missing", "/noindex-page", "/canonicalized",
                                       "/orphan-page", "/private/secret"]))
    products_sitemap = "".join(f"<url><loc>{base}{path}</loc></url>" for path in ("/products/red-shoe/", "/products/blue-shoe/"))
    ns = 'xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"'
    product = {"@context": "https://schema.org", "@type": "Product", "name": "Red shoe",
               "image": f"{base}/red.jpg", "offers": {"@type": "Offer", "price": "59.00", "priceCurrency": "USD",
                                                    "availability": "https://schema.org/InStock"}}
    linked = [
        "/about", "/no-title", "/two-titles", "/dup-a", "/dup-b", "/canonicalized", "/chain-canonical-a", "/loop-canonical-a",
        "/loop-canonical-b", "/canonical-to-404", "/canonical-to-redirect", "/canonical-to-noindex", "/multi-canonical",
        "/canonical-in-body", "/header-canonical", "/noindex-page", "/noindex-header", "/noindex-otherbot", "/old-page",
        "/chain-1", "/loop-1", "/to-404", "/missing", "/gone", "/server-error", "/soft-404", "/js-only", "/bad-html", "/images",
        "/broken-schema", "/en/", "/caf\u00e9/", "/products/", "/private/secret", "/file.pdf", "https://example.org/partner",
        "mailto:help@example.org", "#top", "/deep/1"]
    return {
        "/robots.txt": (200, {"Content-Type": "text/plain"}, (
            "User-agent: *\nDisallow: /private/\nDisallow: /*?sort=\n\nUser-agent: GPTBot\nDisallow: /\n\n"
            f"Sitemap: {base}/sitemap.xml\n").encode()),
        "/sitemap.xml": (200, {"Content-Type": "application/xml"}, (
            f'<?xml version="1.0" encoding="UTF-8"?><sitemapindex {ns}><sitemap><loc>{base}/sitemap-pages.xml</loc></sitemap>'
            f"<sitemap><loc>{base}/sitemap-products.xml.gz</loc></sitemap></sitemapindex>").encode()),
        "/sitemap-pages.xml": (200, {"Content-Type": "application/xml"},
                               f'<?xml version="1.0" encoding="UTF-8"?><urlset {ns}>{pages_sitemap}</urlset>'.encode()),
        "/sitemap-products.xml.gz": (200, {"Content-Type": "application/gzip"}, gzip.compress(
            f'<?xml version="1.0" encoding="UTF-8"?><urlset {ns}>{products_sitemap}</urlset>'.encode())),
        "/": html(page("Fixture home", canonical=f"{base}/", body=links(*linked), head=jsonld(
            {"@context": "https://schema.org", "@type": "Organization", "name": "Fixture", "url": f"{base}/"}))),
        "/about": html(page("About us", canonical=f"{base}/about", body=links("/", "/old-page", "/missing"))),
        "/no-title": html(page(None, description=None, h1=None)),
        "/two-titles": html(page("First title", head="<title>Second title</title>")),
        "/dup-a": html(page("Same title", description="Same description.", body=links("/"))),
        "/dup-b": html(page("Same title", description="Same description.", body=links("/"))),
        "/canonicalized": html(page("Canonicalized", canonical=f"{base}/about")),
        "/chain-canonical-a": html(page("Chain A", canonical=f"{base}/chain-canonical-b", body=links("/chain-canonical-b"))),
        "/chain-canonical-b": html(page("Chain B", canonical=f"{base}/about")),
        "/loop-canonical-a": html(page("Loop A", canonical=f"{base}/loop-canonical-b")),
        "/loop-canonical-b": html(page("Loop B", canonical=f"{base}/loop-canonical-a")),
        "/canonical-to-404": html(page("Canonical to 404", canonical=f"{base}/missing")),
        "/canonical-to-redirect": html(page("Canonical to redirect", canonical=f"{base}/old-page")),
        "/canonical-to-noindex": html(page("Canonical to noindex", canonical=f"{base}/noindex-page")),
        "/multi-canonical": html(page("Two canonicals", canonical=f"{base}/multi-canonical",
                                      head=f'<link rel="canonical" href="{base}/about">')),
        "/canonical-in-body": html(page("Canonical in body", head='<div class="banner"></div>'
                                        f'<link rel="canonical" href="{base}/canonical-in-body">')),
        "/header-canonical": html(page("Header canonical"), Link=f'<{base}/header-canonical>; rel="canonical"'),
        "/noindex-page": html(page("Noindex", head='<meta name="robots" content="noindex, follow">')),
        "/noindex-header": html(page("Noindex header"), X_Robots_Tag="noindex"),
        "/noindex-otherbot": html(page("Noindex for another bot"), X_Robots_Tag="otherbot: noindex"),
        "/old-page": redirect("/about"),
        "/chain-1": redirect("/chain-2"),
        "/chain-2": redirect("/chain-3", 302),
        "/chain-3": redirect("/about"),
        "/loop-1": redirect("/loop-2"),
        "/loop-2": redirect("/loop-1"),
        "/to-404": redirect("/missing"),
        "/gone": html(page("Gone"), 410),
        "/server-error": html(page("Error"), 500),
        "/soft-404": html(page("Page not found", text="Sorry, that page does not exist.")),
        "/js-only": html('<!doctype html><html lang="en"><head><title>App</title></head><body><div id="root"></div>'
                         '<script src="/app.js"></script></body></html>'),
        "/bad-html": html("<html><head><title>Broken & unclosed</title><meta name=description content='x'"
                          "><body><h1>Broken <b>heading</h1><p>Text <a href=/about>about<a href='/dup-a'>dup</a>"
                          "<![weird[ stuff <table><tr><td>cell"),
        "/images": html(page("Images", body='<img src="/a.jpg" alt="A boot"><img src="/b.jpg"><img src="/c.jpg" alt="">'
                             '<a href="/about"><img src="/d.jpg" alt=""></a>')),
        "/broken-schema": html(page("Broken schema", head=jsonld('{"@context": "https://schema.org", "@type": "Product",}'))),
        "/en/": html(page("English", head=hreflang(en="/en/", de="/de/", en_UK="/en/"), body=links("/de/"))),
        "/de/": html(page("Deutsch", lang="de", head=hreflang(de="/de/"))),
        "/caf%C3%A9/": html(page("Caf\u00e9")),
        "/products/": html(page("Products", body=links("/products/red-shoe/", "/products/blue-shoe/?utm_source=nav",
                                                       "/products/?sort=price", "/products/?color=red&amp;size=9",
                                                       "/products/?add-to-cart=7"))),
        "/products/red-shoe/": html(page("Red shoe", head=jsonld(product), canonical=f"{base}/products/red-shoe/")),
        "/products/blue-shoe/": html(page("Blue shoe", canonical=f"{base}/products/blue-shoe/")),
        "/orphan-page": html(page("Orphan")),
        "/private/secret": html(page("Secret")),
        "/deep/1": html(page("Deep one", body=links("/deep/2"))),
        "/deep/2": html(page("Deep two", body=links("/deep/3"))),
        "/deep/3": html(page("Deep three")),
        "/app.js": (200, {"Content-Type": "application/javascript"}, b"document.getElementById('root')"),
    }


def run_cli(script: str, *args: str, env: Optional[Dict[str, str]] = None, stdin: Optional[str] = None,
            timeout: float = 90) -> "subprocess.CompletedProcess[str]":
    """Run a toolkit script in a new process, as a user would."""
    return subprocess.run([sys.executable, str(SCRIPTS / script), *args], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, input=stdin, env={**os.environ, **(env or {})})


def cli_json(script: str, *args: str, **kwargs: Any) -> Dict[str, Any]:
    """Run a script with --format json and return the parsed report."""
    result = run_cli(script, *args, "--format", "json", **kwargs)
    if result.returncode not in (0, 1):
        raise AssertionError(f"{script} exited with {result.returncode}\n{result.stderr}\n{result.stdout}")
    return json.loads(result.stdout)


def in_parallel(jobs: Dict[str, Tuple[str, List[str]]]) -> "Dict[str, subprocess.CompletedProcess[str]]":
    """Run {name: (script, args)} side by side and return {name: finished process}."""
    with ThreadPoolExecutor(6) as pool:
        return dict(zip(jobs, pool.map(lambda job: run_cli(job[0], *job[1]), jobs.values())))
