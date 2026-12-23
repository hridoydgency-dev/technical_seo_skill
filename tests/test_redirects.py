"""Live redirect tracing, host variants, missing pages and migration maps."""
import tempfile
import unittest
from pathlib import Path

from support import ROOT, FixtureSite, codes, html, page, redirect
from tseo.common import InputError
from tseo.net import FetchResult, Hop, HttpClient
from tseo.redirects import check_map, check_variants, map_problems, read_redirect_map, trace_issues, trace_many, trace_row


def client(**options):
    return HttpClient(**{"delay": 0, "retries": 0, "timeout": 5, "allow_private": True, **options})


ROUTES = {
    "/ok": html(page("Fine")), "/one": redirect("/ok"), "/temporary": redirect("/ok", 302), "/chain": redirect("/one"), "/loop": redirect("/loop"), "/to-error": redirect("/gone"),
    "/gone": html("", 410), "/nowhere": redirect(None), "/broken": html("", 500), "/post-redirect": redirect("/ok", 308)}


class TraceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with FixtureSite(ROUTES) as site:
            cls.base = site.base
            cls.results = trace_many(client(), [site.url(path) for path in ROUTES])

    def test_verdicts(self):
        verdicts = {row["url"].replace(self.base, ""): row["verdict"] for row in map(trace_row, self.results)}
        self.assertEqual(verdicts, {
            "/ok": "no redirect", "/one": "single redirect", "/temporary": "single temporary redirect", "/chain": "chain", "/loop": "loop", "/to-error": "ends in an error",
            "/gone": "error, no redirect", "/nowhere": "broken redirect", "/broken": "error, no redirect", "/post-redirect": "single redirect"})

    def test_issues(self):
        found = {issue["code"]: [url.replace(self.base, "") for url in issue["affected_urls"]] for issue in trace_issues(self.results)}
        self.assertEqual(found, {"redirect_temporary": ["/temporary"], "redirect_chain": ["/chain"], "redirect_loop": ["/loop"], "redirect_to_error": ["/to-error"],
                                 "client_error": ["/gone"], "redirect_bad_location": ["/nowhere"], "server_error": ["/broken"]})

    def test_redirect_that_drops_https(self):
        final = "http://example.com/a/"
        result = FetchResult("https://example.com/a", final, status=200, hops=[Hop("https://example.com/a", 301, final, final), Hop(final, 200)])
        self.assertEqual(codes(trace_issues([result])), {"redirect_https_to_http"})

    def test_the_path_is_the_evidence(self):
        row = trace_row(next(result for result in self.results if result.requested_url.endswith("/chain")))
        self.assertEqual((row["statuses"], row["hops"], [url.replace(self.base, "") for url in row["path"]]), ("301 > 301 > 200", 2, ["/chain", "/one", "/ok"]))


class VariantTests(unittest.TestCase):
    def test_healthy_site(self):
        with FixtureSite({"/": html(page("Home"))}) as site:
            rows, issues, template = check_variants(client(), site.base)
        self.assertEqual((issues, template, all(row["ok"] for row in rows)), ([], None, True))

    def test_missing_pages_that_answer_200(self):
        with FixtureSite({"/": html(page("Home")), "*": html(page("Page not found"))}) as site:
            _, issues, template = check_variants(client(), site.base)
        self.assertEqual(codes(issues), {"missing_page_not_404"})
        self.assertIsNotNone(template, "the template hash lets the audit find other soft 404 pages")

    def test_unknown_certificate_issuer_is_no_proven_fault(self):
        unknown = FetchResult("https://a.example/", "https://a.example/", hops=[Hop("https://a.example/", None)]).set_error("tls_unverified", "unable to get local issuer certificate")
        expired = FetchResult("https://b.example/", "https://b.example/", hops=[Hop("https://b.example/", None)]).set_error("certificate", "certificate has expired")
        self.assertEqual([issue["evidence_class"] for issue in trace_issues([unknown])], ["potential"])
        self.assertEqual([issue["evidence_class"] for issue in trace_issues([unknown, expired])], ["verified"])

    def test_certificate_that_misses_a_host_variant(self):
        def answer(url, method="GET", max_hops=10):
            if url.startswith("https://www."):
                return FetchResult(url, url, hops=[Hop(url, None)]).set_error("certificate", "Hostname mismatch")
            status = 404 if "tseo-check" in url else 200
            final = url.replace("http://", "https://").replace("www.", "")
            return FetchResult(url, final, status=status, headers=[("Content-Type", "text/html")], body=page("Home").encode(), hops=[Hop(url, 301, final, final), Hop(final, status)] if final != url else [Hop(url, status)])
        http = client()
        http.fetch_follow = answer
        rows, issues, _ = check_variants(http, "https://example.com/")
        self.assertEqual([row["url"] for row in rows if not row["ok"]], ["https://www.example.com/"])
        self.assertEqual(issues[0]["evidence"][0]["observed"], "Hostname mismatch")

    def test_home_page_shown_for_every_address(self):
        with FixtureSite({"*": html(page("Home"))}) as site:
            rows, issues, template = check_variants(client(), site.base)
        self.assertEqual((codes(issues), template), ({"missing_page_not_404"}, None), "the real home page is no soft 404")
        self.assertIn("it shows the home page", rows[-1]["note"])

    def test_missing_pages_that_redirect_home(self):
        with FixtureSite({"/": html(page("Home")), "*": redirect("/")}) as site:
            self.assertEqual(codes(check_variants(client(), site.base)[1]), {"missing_page_not_404"})

    def test_second_addresses_of_one_page(self):
        with FixtureSite({"/": html(page("Home")), "/shoes/": html(page("Shoes")), "/shoes": html(page("Shoes")), "/SHOES/": redirect("/shoes/")}) as site:
            rows, issues, _ = check_variants(client(), site.base, "/shoes/")
            self.assertEqual({row["check"]: row["ok"] for row in rows if row["check"] in ("trailing slash", "letter case")}, {"trailing slash": False, "letter case": True})
            self.assertEqual(codes(issues), {"url_variants"})
            site.routes["/shoes"] = html(page("Shoes", canonical=site.url("/shoes/")))
            self.assertEqual(check_variants(client(), site.base, "/shoes/")[1], [], "a canonical settles it")

    def test_unreachable_site(self):
        with self.assertRaisesRegex(InputError, "cannot reach"):
            check_variants(client(timeout=1), "https://no-such-host.invalid/")


class MapTests(unittest.TestCase):
    def entries(self, text):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "map.csv"
            path.write_text(text, encoding="utf-8")
            return read_redirect_map(str(path))

    def test_sample_map(self):
        problems = map_problems(read_redirect_map(str(ROOT / "examples" / "data" / "redirect-map.csv")))
        flagged = {line: notes[0] for line, notes in problems.items() if notes}
        self.assertEqual(sorted(flagged), [4, 5, 7, 9])
        self.assertIn("home page", flagged[5])
        self.assertIn("point it to https://shop.example.com/boots/", flagged[7])

    def test_loops_and_bad_rows(self):
        old = "https://old.example"
        entries = self.entries(f"from,to\n{old}/a,{old}/b\n{old}/b,{old}/a\n{old}/c,{old}/c\nnot a url,{old}/x\n")
        notes = map_problems(entries)
        self.assertEqual([notes[2], notes[3], notes[4]], [["forms a loop inside the map"], ["forms a loop inside the map"], ["redirects to itself"]])
        self.assertEqual(len(notes[5]), 1)

    def test_missing_columns(self):
        with self.assertRaisesRegex(InputError, "old_url and a new_url"):
            self.entries("a,b\n1,2\n")

    def test_live_results(self):
        with FixtureSite(ROUTES) as site:
            site.routes.update({"/still-here": html(page("Not moved")), "/hidden": html(page("Hidden", head='<meta name="robots" content="noindex">')), "/to-hidden": redirect("/hidden"),
                                "/copy": html(page("Copy", canonical=site.url("/ok"))), "/to-copy": redirect("/copy")})
            targets = {"/one": "/ok", "/temporary": "/ok", "/chain": "/ok", "/still-here": "/ok", "/gone": "", "/broken": "", "/to-error": "/gone", "/to-hidden": "/hidden", "/to-copy": "/copy",
                       "/loop": "/ok", "/post-redirect": "/other"}
            text = "old_url,new_url\n" + "\n".join(f"{site.url(old)},{site.url(new) if new else ''}" for old, new in targets.items())
            rows, issues = check_map(client(), self.entries(text))
            self.assertEqual({row["old_url"].replace(site.base, ""): row["result"] for row in rows}, {
                "/one": "ok", "/temporary": "temporary redirect", "/chain": "chain", "/still-here": "not redirected", "/gone": "ok", "/broken": "should return 404 or 410",
                "/to-error": "target does not return 200", "/to-hidden": "target is not indexable (noindex)", "/to-copy": "target is not indexable (canonicalized)",
                "/loop": "loop", "/post-redirect": "wrong target"})
        self.assertEqual((issues[0]["code"], issues[0]["affected_count"]), ("redirect_map_failure", 9))


if __name__ == "__main__":
    unittest.main()
