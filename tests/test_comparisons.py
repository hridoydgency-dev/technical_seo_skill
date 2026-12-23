"""Sitemap versus crawl, crawl versus Search Console, crawl versus crawl, and the Search Console API client."""
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

from support import ROOT, codes, html_record, links, page, plain_record
from tseo import gsc
from tseo.common import InputError, ToolError
from tseo.compare import compare_crawls, compare_findings, main_origin
from tseo.coverage import analyze_gsc, compare_sitemap, gsc_inventory, normalize_reason, segment, sitemap_file_issues
from tseo.issues import make_issue
from tseo.sitemaps import SitemapCollection, parse_sitemap

SITE = "https://example.com"
DATA = ROOT / "examples" / "data"
NS = 'xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"'


def sitemap(*paths, name="/sitemap.xml"):
    entries = "".join(f"<url><loc>{SITE}{path}</loc></url>" for path in paths)
    return parse_sitemap(f"<urlset {NS}>{entries}</urlset>".encode(), SITE + name)


def findings(rows):
    return {row["url"].replace(SITE, ""): row["finding"] for row in rows}


class SitemapCoverageTests(unittest.TestCase):
    def test_each_url_gets_one_finding(self):
        records = [
            html_record(SITE + "/", page("Home", body=links("/a", "/new", "/list?sort=price"))), html_record(SITE + "/a", page("A")), html_record(SITE + "/new", page("New")),
            html_record(SITE + "/list?sort=price", page("List")), html_record(SITE + "/lonely", page("Lonely")),
            html_record(SITE + "/hidden", page("Hidden", head='<meta name="robots" content="noindex">')),
            plain_record(SITE + "/moved", 301, redirect_to=SITE + "/a"), plain_record(SITE + "/dead", None, error={"type": "timeout", "message": "timed out"})]
        rows, issues = compare_sitemap(records, SitemapCollection([sitemap("/", "/a", "/lonely", "/hidden", "/moved", "/dead", "/unseen")]), SITE + "/")
        self.assertEqual(findings(rows), {
            "/": "ok", "/a": "ok", "/lonely": "no internal link found (orphan candidate)", "/hidden": "not indexable (noindex)", "/moved": "does not return 200 (redirect)",
            "/dead": "does not return 200 (network error)", "/unseen": "not reached by the crawl; request it to check its status",
            "/new": "indexable but missing from the sitemaps", "/list?sort=price": "parameter URL, rightly absent if it should not rank"})
        found = {issue["code"]: [url.replace(SITE, "") for url in issue["affected_urls"]] for issue in issues}
        self.assertEqual(found, {"sitemap_non_200": ["/moved", "/dead"], "sitemap_not_indexable": ["/hidden"], "sitemap_missing_pages": ["/new"]})

    def test_empty_sitemap_does_not_blame_every_page(self):
        self.assertEqual(compare_sitemap([html_record(SITE + "/", page("Home"))], SitemapCollection([sitemap()]))[1], [])

    def test_file_problems(self):
        broken = parse_sitemap(b"<!doctype html><html></html>", SITE + "/broken.xml")
        self.assertEqual(codes(sitemap_file_issues(SitemapCollection([broken, sitemap("/a", "/a")]))), {"sitemap_invalid"})


class SearchConsoleTests(unittest.TestCase):
    def setUp(self):
        self.records = [html_record(SITE + path, page(path)) for path in ("/ok", "/skipped", "/fixed")] + [
            html_record(SITE + "/hidden", page("Hidden", head='<meta name="robots" content="noindex">')), html_record(SITE + "/copy", page("Copy", canonical=SITE + "/ok")),
            plain_record(SITE + "/gone", 404), plain_record(SITE + "/moved", 301, redirect_to=SITE + "/ok")]

    def analyze(self, **sources):
        return analyze_gsc(gsc_inventory(self.records, **sources))

    def test_disagreements_are_explained(self):
        rows, issues = self.analyze(
            indexed={SITE + path: None for path in ("/ok", "/hidden", "/copy", "/unlinked")},
            excluded={"Crawled \u2013 currently not indexed": {SITE + "/skipped": None}, "Excluded by \u2018noindex\u2019 tag": {SITE + "/fixed": None}},
            performance={SITE + "/gone": {"clicks": 12.0, "impressions": 90.0}, SITE + "/moved": {"clicks": 3.0, "impressions": 9.0}},
            landing={SITE + "/campaign": 40.0})
        self.assertEqual(findings(rows), {
            "/ok": None, "/skipped": "technically eligible, not indexed", "/fixed": "Google's reason does not match the page today", "/hidden": "in search, but not indexable now",
            "/copy": "in search, although it names another page as canonical", "/unlinked": "in search, not found by the crawl", "/gone": "earns clicks but cannot stay indexed",
            "/moved": "earned clicks, now redirects: check that the target is the replacement", "/campaign": "receives visits, not found by the crawl"})
        self.assertEqual(codes(issues), {"gsc_eligible_not_indexed", "gsc_reason_outdated", "gsc_indexed_not_indexable", "gsc_indexed_not_in_crawl", "gsc_traffic_lost"})

    def test_absence_from_the_export_proves_nothing(self):
        rows, issues = self.analyze(indexed={SITE + "/ok": None})
        self.assertEqual((issues, {row["gsc_status"] for row in rows}), ([], {"indexed", "not in the supplied data"}))

    def test_canonical_chosen_by_google(self):
        inspections = {SITE + "/ok": {"verdict": "PASS", "google_canonical": SITE + "/other", "user_canonical": SITE + "/ok"}}
        _, issues = self.analyze(inspections=inspections)
        self.assertIn(f"Google selected {SITE}/other", issues[0]["evidence"][0]["observed"])

    def test_reasons_and_segments(self):
        self.assertEqual(normalize_reason("Discovered \u2013  currently not indexed"), "discovered - currently not indexed")
        rows, _ = self.analyze(indexed={SITE + "/ok": None})
        self.assertEqual(sum(row["urls"] for row in segment(rows, "directory")), len(rows))


class ExportTests(unittest.TestCase):
    def read(self, reader, text, *args):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "export.csv"
            path.write_text(text, encoding="utf-8")
            return reader(str(path), *args)

    def test_numbers_in_different_locales(self):
        cases = {"1,234": 1234, "1.234,5": 1234.5, "3.4%": 3.4, "3,4 %": 3.4, "12\u00a0345": 12345, "-": None, "": None, "n/a": None, "1,234,567": 1234567}
        self.assertEqual({text: gsc.parse_number(text) for text in cases}, cases)

    def test_sample_exports(self):
        pages = gsc.read_performance(str(DATA / "gsc-performance-pages.csv"))
        self.assertEqual(pages["https://shop.example.com/"]["clicks"], 1240)
        landing = gsc.read_landing_pages(str(DATA / "ga4-landing-pages.csv"), "https://shop.example.com/")
        self.assertEqual(landing, {"https://shop.example.com" + path: count for path, count in (("/", 1380), ("/boots/", 905), ("/boots/trail-boot", 433), ("/spring-campaign", 150))})
        self.assertEqual(len(gsc.read_url_export(str(DATA / "gsc-crawled-not-indexed.csv"))), 6)

    def test_unusable_files_are_refused(self):
        for reader, text, args in ((gsc.read_performance, "Query,Clicks\nboots,1\n", ()), (gsc.read_performance, f"Page,Title\n{SITE}/,x\n", ()),
                                   (gsc.read_performance, "Page,Clicks\nnot a url,1\n", ()), (gsc.read_landing_pages, "Landing page,Sessions\n(not set),3\n", (SITE,)),
                                   (gsc.read_url_export, "Name\nx\n", ())):
            with self.subTest(text=text), mock.patch.object(gsc.log, "warning"), self.assertRaises(InputError):
                self.read(reader, text, *args)

    def test_rows_for_the_same_page_are_added_up(self):
        pages = self.read(gsc.read_performance, f"page,device,clicks,impressions\n{SITE}/,mobile,3,10\n{SITE}/,desktop,4,20\n")
        self.assertEqual((pages[SITE + "/"]["clicks"], pages[SITE + "/"]["impressions"]), (7, 30))


class ApiTests(unittest.TestCase):
    def test_property_names(self):
        for good in ("sc-domain:example.com", "https://example.com/", "http://example.com/shop/"):
            self.assertEqual(gsc.check_property(good), good)
        for bad in ("example.com", "https://example.com", "sc-domain:https://example.com"):
            with self.subTest(bad=bad), self.assertRaises(InputError):
                gsc.check_property(bad)
        self.assertTrue(gsc.in_property("https://shop.example.com/x", "sc-domain:example.com"))
        self.assertFalse(gsc.in_property("https://notexample.com/", "sc-domain:example.com"))
        self.assertFalse(gsc.in_property("http://example.com/", "https://example.com/"))

    def test_token_comes_from_the_environment(self):
        with mock.patch.dict("os.environ", {"GSC_ACCESS_TOKEN": ""}), self.assertRaisesRegex(InputError, "GSC_ACCESS_TOKEN"):
            gsc.access_token()

    def test_inspection_keeps_unknown_fields_empty(self):
        row = gsc.flatten_inspection(SITE, {"inspectionResult": {"indexStatusResult": {"verdict": "NEUTRAL"}}})
        self.assertEqual((row["verdict"], row["coverage_state"], row["google_canonical"], row["sitemaps"]), ("NEUTRAL", None, None, []))

    def test_inspection_stops_when_the_quota_is_used_up(self):
        answers = [{"inspectionResult": {}}, gsc.ApiError(429, "Quota exceeded")]
        with mock.patch.object(gsc, "post_json", side_effect=answers) as post:
            rows, failures = gsc.inspect_urls("sc-domain:example.com", [f"{SITE}/{number}" for number in range(5)], "token", delay=0)
        self.assertEqual((len(rows), len(failures), post.call_count), (1, 4, 2))
        self.assertIn("not requested", failures[-1][1])

    def test_inspection_continues_after_a_single_failure(self):
        with mock.patch.object(gsc, "post_json", side_effect=[ToolError("connection reset"), {"inspectionResult": {}}]):
            rows, failures = gsc.inspect_urls("sc-domain:example.com", [SITE + "/a", SITE + "/b"], "token", delay=0)
        self.assertEqual(([row["url"] for row in rows], failures), ([SITE + "/b"], [(SITE + "/a", "connection reset")]))

    def test_analytics_follows_pages_of_results(self):
        batch = [{"keys": [str(number)], "clicks": 1} for number in range(3)]
        with mock.patch.object(gsc, "ROWS_PER_REQUEST", 3), mock.patch.object(gsc, "post_json", side_effect=[{"rows": batch}, {"rows": batch[:1]}]) as post:
            rows = list(gsc.search_analytics("sc-domain:example.com", {"dimensions": ["page"]}, "token"))
        self.assertEqual(([row["page"] for row in rows], post.call_args_list[1].args[1]["startRow"]), (["0", "1", "2", "0"], 3))
        self.assertIn("sc-domain%3Aexample.com", post.call_args_list[0].args[0])

    def test_dates(self):
        first, last = gsc.date_range(None, None)
        self.assertEqual((last - first, date.today() - last), (timedelta(days=27), timedelta(days=3)))
        for start, end in (("2026-05-02", "2026-05-01"), ("1 May", None)):
            with self.assertRaises(InputError):
                gsc.date_range(start, end)

    def test_periods_show_the_largest_loss_first(self):
        before = [{"page": "a", "clicks": 10, "impressions": 100, "position": 3.0}, {"page": "b", "clicks": 5, "impressions": 50, "position": 8.0}]
        rows = gsc.compare_periods(before, [{"page": "b", "clicks": 9, "impressions": 60, "position": 6.0}], ["page"])
        self.assertEqual([(row["page"], row["clicks_change"], row["position"]) for row in rows], [("a", -10, None), ("b", 4, 6.0)])


class CrawlComparisonTests(unittest.TestCase):
    def test_regressions(self):
        schema = '<script type="application/ld+json">{"@context":"https://schema.org","@type":"Product","name":"x"}</script>'
        before = [html_record(SITE + "/p", page("Shoe", canonical=SITE + "/p", head=schema, text="A long description of one shoe. " * 40), inlinks=20), html_record(SITE + "/gone", page("Gone")),
                  html_record(SITE + "/fixed", page("Fixed", head='<meta name="robots" content="noindex">'))]
        after = [html_record(SITE + "/p", page(None, canonical=SITE + "/", text="Short."), inlinks=2), html_record(SITE + "/fixed", page("Fixed")), html_record(SITE + "/new", page("New"))]
        rows, issues, summary = compare_crawls(before, after)
        regressions = {(row["url"].replace(SITE, ""), row["field"]) for row in rows if row["change"] == "regression"}
        self.assertEqual(regressions, {("/p", name) for name in ("state", "canonical", "title", "words", "inlinks", "structured_data")} | {("/gone", "missing")})
        self.assertEqual((summary["improvements"], summary["new_urls"]), (1, 1))
        self.assertIn("regression_indexability", codes(issues))

    def test_an_incomplete_crawl_cannot_prove_a_page_is_gone(self):
        rows, issues, summary = compare_crawls([html_record(SITE + "/a", page("A"))], [], after_complete=False)
        self.assertEqual((rows[0]["change"], issues, summary["not_reached"]), ("not reached", [], 1))

    def test_same_crawl_has_no_changes(self):
        records = [html_record(SITE + "/", page("Home", body=links("/a"))), plain_record(SITE + "/a", 404)]
        self.assertEqual(compare_crawls(records, records)[:2], ([], []))

    def test_migration_map_pairs_old_and_new(self):
        new = "https://new.example"
        before = [html_record(SITE + "/a", page("A", canonical=SITE + "/a")), html_record(SITE + "/b", page("B", canonical=SITE + "/b"))]
        after = [html_record(new + "/a", page("A", canonical=new + "/a")), html_record(new + "/b", page("B", canonical=SITE + "/b"))]
        rows, _, _ = compare_crawls(before, after, mapping={SITE + "/a": new + "/a", SITE + "/b": new + "/b"})
        self.assertEqual([(row["url"], row["field"], row["change"]) for row in rows], [(new + "/b", "canonical", "regression"), (new + "/b", "state", "regression")])

    def test_live_and_staging_are_paired_by_path(self):
        staging = "https://staging.example.com"
        before = [html_record(SITE + "/", page("Home", canonical=SITE + "/")), html_record(SITE + "/a?x=1", page("A", canonical=SITE + "/a")), html_record(SITE + "/b", page("B", canonical=SITE + "/b")),
                  plain_record(SITE + "/old", 301, redirect_to=SITE + "/a"), html_record(SITE + "/gone", page("Gone"))]
        after = [html_record(staging + "/", page("Home", canonical=staging + "/")), html_record(staging + "/a?x=1", page("A", canonical=SITE + "/a")), html_record(staging + "/b", page("B", canonical=SITE + "/b")),
                 plain_record(staging + "/old", 301, redirect_to=staging + "/a")]
        origins = main_origin(before, {}), main_origin(after, {"home_url": staging + "/"})
        self.assertEqual(origins, (SITE, staging))
        rows, issues, summary = compare_crawls(before, after, origins=origins)
        self.assertEqual([(row["url"], row["field"], row["change"]) for row in rows if row["change"] == "regression" and row["field"] != "state"], [(SITE + "/gone", "missing", "regression")])
        # A staging page that names the live address as canonical is noted, but it is no fault.
        self.assertIn((staging + "/b", "canonical", "changed"), [(row["url"], row["field"], row["change"]) for row in rows])
        self.assertEqual((summary["pairs_compared"], summary["new_urls"]), (4, 0))
        missing = next(issue for issue in issues if issue["code"] == "regression_missing")
        self.assertEqual((missing["affected_count"], missing["affected_total"]), (1, 5))

    def test_findings(self):
        def item(code, count, **more):
            return {**make_issue(code, [f"{SITE}/{number}" for number in range(count)]), **more}
        rows = compare_findings([item("server_error", 3), item("title_missing", 2), item("soft_404", 1), item("h1_missing", 1, status="resolved")],
                                [item("server_error", 5), item("title_missing", 1), item("h1_missing", 1)])
        self.assertEqual({row["code"]: row["change"] for row in rows}, {"server_error": "grown", "title_missing": "reduced", "soft_404": "resolved", "h1_missing": "new"})
        self.assertEqual({row["code"]: row["newly_affected"] for row in rows}, {"server_error": 2, "title_missing": 0, "soft_404": 0, "h1_missing": 1})


if __name__ == "__main__":
    unittest.main()
