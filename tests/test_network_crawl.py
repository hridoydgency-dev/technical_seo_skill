"""HTTP client, sitemap reader and crawler, tested against local servers."""
import gzip
import ssl
import tempfile
import time
import unittest
from pathlib import Path

import support
from support import FixtureSite, html, page, redirect
from tseo.common import InputError
from tseo.crawler import CrawlConfig, Crawler, fetch_records
from tseo.net import FetchResult, HttpClient, decode_body, is_public_address, parse_retry_after, trusted_context
from tseo.records import read_records, write_records
from tseo.robots import load_robots
from tseo.sitemaps import discover_sitemaps, parse_lastmod, parse_sitemap, valid_lastmod

NS = 'xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"'


def client(**options):
    settings = {"delay": 0, "retries": 0, "timeout": 5, "allow_private": True, **options}
    return HttpClient(**settings)


class HttpTests(unittest.TestCase):
    def test_redirects_are_recorded_hop_by_hop(self):
        with FixtureSite({"/a": redirect("/b"), "/b": redirect("c", 302), "/c": html(page("C"))}) as site:
            result = client().fetch_follow(site.url("/a"))
        self.assertEqual([hop.status for hop in result.hops], [301, 302, 200])
        self.assertEqual((result.status, result.url, result.redirect_count), (200, site.url("/c"), 2))

    def test_loops_and_bad_redirects(self):
        routes = {"/a": redirect("/b"), "/b": redirect("/a"), "/none": redirect(None), "/bad": redirect("http://"),
                  **{f"/{n}": redirect(f"/{n + 1}") for n in range(20)}}
        with FixtureSite(routes) as site:
            self.assertEqual(client().fetch_follow(site.url("/a")).error_type, "redirect_loop")
            self.assertEqual(client().fetch_follow(site.url("/none")).error_type, "bad_redirect")
            self.assertEqual(client().fetch_follow(site.url("/bad")).error_type, "bad_redirect")
            self.assertEqual(client().fetch_follow(site.url("/0")).error_type, "too_many_redirects")

    def test_network_failures_are_reported(self):
        with FixtureSite({"/slow": support.slow(1.5)}) as site:
            self.assertEqual(client(timeout=0.3).fetch(site.url("/slow")).error_type, "timeout")
            self.assertEqual(client().fetch(site.base.replace("http:", "https:")).error_type, "tls", "a plain HTTP port is no certificate fault")
            closed = site.base
        self.assertIn(client(timeout=2).fetch(closed).error_type, ("connection", "network", "timeout"))
        self.assertEqual(client().fetch("https://no-such-host.invalid/").error_type, "dns")
        self.assertEqual(client().fetch("not a url").error_type, "invalid_url")

    def test_certificate_errors(self):
        def classify(code, message):
            failure, result = ssl.SSLCertVerificationError(1, "certificate verify failed"), FetchResult("https://example.com/", "https://example.com/")
            failure.verify_code, failure.verify_message = code, message
            client()._classify(result, failure)
            return result
        self.assertEqual(classify(10, "certificate has expired").error_type, "certificate")
        with self.assertLogs("tseo", "WARNING") as logs:
            unknown = classify(20, "unable to get local issuer certificate")
        self.assertEqual(unknown.error_type, "tls_unverified", "may be the fault of this computer")
        self.assertIn("pip install certifi", logs.output[0])
        context = trusted_context()
        self.assertEqual((context.verify_mode, context.check_hostname), (ssl.CERT_REQUIRED, True))
        self.assertGreaterEqual(context.cert_store_stats()["x509_ca"], ssl.create_default_context().cert_store_stats()["x509_ca"])

    def test_private_addresses_are_refused_by_default(self):
        with FixtureSite({"/": html(page())}) as site:
            self.assertEqual(client(allow_private=False).fetch(site.base).error_type, "blocked_address")
            self.assertEqual(site.requests, [])
        for address, public in (("8.8.8.8", True), ("10.0.0.1", False), ("169.254.169.254", False), ("::1", False),
                                ("::ffff:127.0.0.1", False), ("2001:4860:4860::8888", True)):
            self.assertEqual(is_public_address(address), public, address)

    def test_retry_only_when_useful(self):
        calls = []

        def flaky(_):
            calls.append(1)
            return html(page(), 200) if len(calls) > 1 else (503, {"Retry-After": "0"}, b"")
        with FixtureSite({"/flaky": flaky, "/later": (503, {"Retry-After": "3600"}, b""), "/404": html("x", 404)}) as site:
            self.assertEqual(client(retries=1).fetch(site.url("/flaky")).status, 200)
            self.assertEqual(client(retries=3).fetch(site.url("/later")).attempts, 1)
            self.assertEqual(client(retries=3).fetch(site.url("/404")).attempts, 1)

    def test_compression_and_size_limit(self):
        body = page("Zip").encode() + b" " * 200_000
        with FixtureSite({"/gz": (200, {"Content-Type": "text/html", "Content-Encoding": "gzip"}, gzip.compress(body)),
                          "/bad": (200, {"Content-Encoding": "gzip"}, b"not gzip")}) as site:
            self.assertEqual(client().fetch(site.url("/gz")).body, body)
            limited = client(max_body=1000).fetch(site.url("/gz"))
            self.assertEqual((len(limited.body), limited.truncated), (1000, True))
            self.assertEqual(client().fetch(site.url("/bad")).error_type, "bad_response")

    def test_credentials_stay_on_their_host(self):
        with FixtureSite({"/": html(page())}) as other, FixtureSite({"/out": redirect(other.url("/")), "/": html(page())}) as site:
            http = client(basic_auth="u:p", auth_host=site.base.split("//")[1])
            http.fetch_follow(site.url("/out"))
            self.assertIn("Authorization", site.requests[0][2])
            self.assertNotIn("Authorization", other.requests[0][2])

    def test_throttle_spaces_requests(self):
        with FixtureSite({"/": html(page())}) as site:
            http = client(delay=0.15)
            started = time.monotonic()
            for _ in range(3):
                http.fetch(site.base)
        self.assertGreaterEqual(time.monotonic() - started, 0.3)

    def test_decoding(self):
        self.assertEqual(decode_body("caf\u00e9".encode("latin-1"), "text/html; charset=ISO-8859-1")[0], "caf\u00e9")
        self.assertEqual(decode_body(b'<meta charset="windows-1251">\xcf', None)[0][-1], "\u041f")
        self.assertEqual(decode_body(b"\xef\xbb\xbfhi", None)[0], "hi")
        self.assertEqual(decode_body(b"caf\xe9", "text/html; charset=made-up")[1:], ("windows-1252", "assumed"))
        self.assertEqual(parse_retry_after("120"), 120.0)
        self.assertIsNone(parse_retry_after("soon"))


class SitemapTests(unittest.TestCase):
    def codes(self, data, url="https://example.com/sitemap.xml"):
        return {finding["code"] for finding in parse_sitemap(data, url).findings}

    def urlset(self, *locs, extra=""):
        entries = "".join(f"<url><loc>{loc}</loc>{extra}</url>" for loc in locs)
        return f"<urlset {NS}>{entries}</urlset>".encode()

    def test_formats(self):
        good = parse_sitemap(self.urlset("https://example.com/a?x=1&amp;y=2"), "https://example.com/sitemap.xml")
        self.assertEqual((good.kind, good.entries[0].url, good.findings), ("urlset", "https://example.com/a?x=1&y=2", []))
        self.assertEqual(parse_sitemap(gzip.compress(self.urlset("https://example.com/a")), "https://example.com/s.gz").kind, "urlset")
        self.assertEqual(len(parse_sitemap(b"https://example.com/a\r\nhttps://example.com/b\n", "https://example.com/s.txt").entries), 2)
        rss = b"<rss><channel><item><link>https://example.com/post</link></item></channel></rss>"
        self.assertEqual(parse_sitemap(rss, "https://example.com/feed").entries[0].url, "https://example.com/post")

    def test_invalid_files(self):
        self.assertIn("html_content", self.codes(b"<!DOCTYPE html><html></html>"))
        self.assertIn("empty", self.codes(b"  "))
        self.assertIn("corrupt_gzip", self.codes(b"\x1f\x8bnot really gzip"))
        self.assertIn("wrong_root", self.codes(b"<foo/>"))
        self.assertIn("doctype", self.codes(b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "b">]><urlset/>'))
        self.assertIn("not_a_sitemap", self.codes(b"hello world"))

    def test_invalid_xml_is_reported_and_still_read(self):
        broken = parse_sitemap(b"<urlset><url><loc>https://example.com/a?x=1&y=2</loc></url>", "https://example.com/sitemap.xml")
        self.assertEqual(broken.kind, "invalid")
        self.assertEqual([entry.url for entry in broken.entries], ["https://example.com/a?x=1&y=2"])
        self.assertTrue({"invalid_xml", "unescaped_ampersand"} <= {finding["code"] for finding in broken.findings})

    def test_entry_problems(self):
        self.assertIn("not_absolute", self.codes(self.urlset("/relative")))
        self.assertIn("fragments", self.codes(self.urlset("https://example.com/a#b")))
        self.assertIn("duplicates", self.codes(self.urlset("https://example.com/a", "https://example.com/a")))
        self.assertIn("namespace", self.codes(b"<urlset><url><loc>https://example.com/a</loc></url></urlset>"))
        self.assertIn("invalid_lastmod", self.codes(self.urlset("https://example.com/a", extra="<lastmod>12/05/2026</lastmod>")))
        self.assertIn("future_lastmod", self.codes(self.urlset("https://example.com/a", extra="<lastmod>2999-01-01</lastmod>")))
        self.assertIn("outside_scope", self.codes(self.urlset("https://example.com/a"), "https://example.com/blog/sitemap.xml"))
        many = self.urlset(*[f"https://example.com/{n}" for n in range(25)], extra="<lastmod>2026-01-01</lastmod>")
        self.assertIn("identical_lastmod", self.codes(many))

    def test_large_sitemap(self):
        data = self.urlset(*[f"https://example.com/p/{n}" for n in range(50_001)])
        sitemap = parse_sitemap(data, "https://example.com/sitemap.xml")
        self.assertEqual(len(sitemap.entries), 50_001)
        self.assertIn("too_many", {finding["code"] for finding in sitemap.findings})

    def test_lastmod(self):
        for value in ("2026", "2026-05", "2026-05-01", "2026-05-01T10:00Z", "2026-05-01T10:00:00.5+02:00"):
            self.assertTrue(valid_lastmod(value), value)
            self.assertIsNotNone(parse_lastmod(value), value)
        for value in ("2026-05-01T10:00:00", "2026-13-01", "yesterday", ""):
            self.assertFalse(valid_lastmod(value), value)
        self.assertIsNone(parse_lastmod("2026-02-30"))

    def test_discovery(self):
        with FixtureSite() as site:
            site.routes.update(support.audit_site(site.base))
            collection = discover_sitemaps(client(), site.base, load_robots(client(), site.base))
            self.assertEqual([item.kind for item in collection.files], ["index", "urlset", "urlset"])
            self.assertEqual(len(collection.urls), 10)
            del site.routes["/robots.txt"]
            self.assertEqual(len(discover_sitemaps(client(), site.base, load_robots(client(), site.base)).urls), 10)
        with FixtureSite() as site:
            self.assertEqual(discover_sitemaps(client(), site.base, load_robots(client(), site.base)).files, [])


class CrawlerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.site = FixtureSite()
        cls.site.__enter__()
        cls.site.routes.update(support.audit_site(cls.site.base))
        cls.result = Crawler(client(), CrawlConfig()).crawl(cls.site.base)
        cls.pages = {record["url"]: record for record in cls.result.records}

    @classmethod
    def tearDownClass(cls):
        cls.site.__exit__()

    def get(self, path):
        return self.pages[self.site.url(path)]

    def test_finds_linked_pages_and_reports_completeness(self):
        self.assertTrue(self.result.meta["complete"], self.result.meta)
        self.assertEqual(self.get("/deep/3")["depth"], 3)
        self.assertEqual(self.get("/")["depth"], 0)
        self.assertNotIn(self.site.url("/orphan-page"), self.pages)

    def test_redirects_have_their_own_records(self):
        self.assertEqual((self.get("/chain-1")["status"], self.get("/chain-1")["redirect_to"]), (301, self.site.url("/chain-2")))
        self.assertEqual(self.get("/chain-3")["status"], 301)
        self.assertEqual(self.get("/loop-1")["indexability"]["state"], "redirect")

    def test_robots_rules_are_obeyed(self):
        self.assertIsNone(self.get("/private/secret")["status"])
        self.assertEqual(self.get("/private/secret")["indexability"]["state"], "blocked_by_robots")
        requested = {path for _, path, _ in self.site.requests}
        self.assertNotIn("/private/secret", requested)
        self.assertNotIn("/products/?sort=price", requested)

    def test_action_links_and_files_are_never_requested(self):
        requested = {path for _, path, _ in self.site.requests}
        self.assertNotIn("/products/?add-to-cart=7", requested)
        self.assertEqual(self.result.meta["skipped"]["action parameter (never requested)"], 1)
        self.assertIn(self.site.url("/file.pdf"), self.pages)

    def test_states(self):
        expected = {"/about": "indexable", "/missing": "client_error", "/server-error": "server_error", "/noindex-page": "noindex",
                    "/noindex-header": "noindex", "/noindex-otherbot": "indexable", "/canonicalized": "canonicalized",
                    "/header-canonical": "indexable", "/multi-canonical": "indexable", "/caf%C3%A9/": "indexable"}
        for path, state in expected.items():
            self.assertEqual(self.get(path)["indexability"]["state"], state, path)

    def test_inlinks(self):
        self.assertEqual(self.get("/about")["inlinks"], 3)  # home, /bad-html and /images
        self.assertGreater(self.get("/")["inlinks"], 0)

    def test_limits_are_reported(self):
        result = Crawler(client(), CrawlConfig(max_pages=5)).crawl(self.site.base)
        self.assertEqual(len(result.records), 5)
        self.assertTrue(result.meta["limit_reached"])
        self.assertFalse(result.meta["complete"])
        shallow = Crawler(client(), CrawlConfig(max_depth=1)).crawl(self.site.base)
        self.assertNotIn(self.site.url("/deep/2"), {record["url"] for record in shallow.records})
        self.assertIn("deeper than 1 clicks", shallow.meta["skipped"])

    def test_round_trip_through_files(self):
        with tempfile.TemporaryDirectory() as folder:
            for name in ("pages.jsonl", "pages.jsonl.gz"):
                target = Path(folder) / name
                write_records(target, self.result.records)
                self.assertEqual(len(read_records(str(target))), len(self.result.records))
            bad = Path(folder) / "bad.jsonl"
            bad.write_text('{"url": "https://example.com/"}\n{broken', encoding="utf-8")
            with self.assertRaises(InputError):
                read_records(str(bad))

    def test_specific_urls_are_fetched_even_when_blocked(self):
        record = fetch_records(client(), [self.site.url("/private/secret")])[0]
        self.assertEqual(record["status"], 200)
        self.assertEqual(record["indexability"]["state"], "blocked_by_robots")


class CrawlerSafetyTests(unittest.TestCase):
    def test_infinite_spaces_are_contained(self):
        def calendar(handler):
            number = int(handler.path.rsplit("=", 1)[-1]) if "=" in handler.path else 0
            return html(page(f"Day {number}", body=support.links(f"/calendar?day={number + 1}")))

        def trap(handler):
            return html(page("Trap", body='<a href="trap/">deeper</a>'))
        with FixtureSite({"/": html(page("Home", body=support.links("/calendar", "/trap/"))), "/calendar": calendar, "*": trap}) as site:
            result = Crawler(client(), CrawlConfig(max_per_pattern=10, max_depth=100)).crawl(site.base)
        self.assertLess(len(result.records), 25)
        self.assertIn("possible crawl trap (repeated path segments)", result.meta["skipped"])
        self.assertIn("more than 10 variations of one parameter pattern", result.meta["skipped"])

    def test_stops_when_the_site_refuses(self):
        routes = {"/": html(page("Home", body=support.links(*[f"/p{n}" for n in range(40)]))), "/robots.txt": html("", 404),
                  "*": (429, {}, b"")}
        with FixtureSite(routes) as site:
            result = Crawler(client(), CrawlConfig(concurrency=1)).crawl(site.base)
        self.assertIn("consecutive refusals", result.meta["aborted"])
        self.assertLess(len(result.records), 10)

    def test_host_redirect_sets_the_scope(self):
        with FixtureSite() as target, FixtureSite({"/": redirect(target.url("/"))}) as site:
            target.routes["/"] = html(page("Home", body=support.links("/a")))
            target.routes["/a"] = html(page("A"))
            result = Crawler(client(), CrawlConfig()).crawl(site.base)
        self.assertIn(target.url("/a"), {record["url"] for record in result.records})

    def test_subdomains_are_opt_in(self):
        home = html(page("Home", body='<a href="http://shop.localtest.invalid/">shop</a>'))
        with FixtureSite({"/": home}) as site:
            result = Crawler(client(), CrawlConfig()).crawl(site.base)
        self.assertEqual(len(result.records), 1)

    def test_unreachable_site_raises_a_clear_error(self):
        from tseo.common import ToolError
        with self.assertRaisesRegex(ToolError, "cannot reach"):
            Crawler(client(timeout=1), CrawlConfig()).crawl("https://no-such-host.invalid/")


if __name__ == "__main__":
    unittest.main()
