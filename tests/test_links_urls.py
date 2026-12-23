"""Internal link graph, orphan candidates, parameters, crawl traps, URL variants and secure delivery."""
import unittest

from support import codes, html_record, links, page, plain_record
from tseo.links import broken_links, compute_depths, count_inlinks, link_scores, orphan_candidates, uncrawlable_links
from tseo.urlchecks import analyze_links, analyze_security, analyze_urls, directory_summary, known_urls, parameter_rows

SITE = "https://example.com"


def site_page(path, *targets, canonical=None, **fields):
    """A page that links to the given paths; other keywords become record fields such as depth."""
    return html_record(SITE + path, page(path, body=links(*targets), canonical=canonical), **fields)


class GraphTests(unittest.TestCase):
    def setUp(self):
        self.records = [site_page("/", "/a", "/old"), site_page("/a", "/b", "/b", "/a"), site_page("/b", "/"), site_page("/c"),
                        plain_record(SITE + "/old", 301, redirect_to=SITE + "/c")]

    def test_inlinks_count_pages_not_links(self):
        self.assertEqual(count_inlinks(self.records), {SITE + "/a": 1, SITE + "/old": 1, SITE + "/b": 1, SITE + "/": 1})

    def test_depth_ignores_redirect_hops(self):
        depths = compute_depths(self.records, SITE + "/")
        self.assertEqual([depths[SITE + path] for path in ("/", "/a", "/b", "/old", "/c")], [0, 1, 2, 1, 1])

    def test_scores_are_relative_and_reward_links(self):
        hub = [site_page("/", *[f"/p{number}" for number in range(5)])] + [site_page(f"/p{number}", "/p0") for number in range(5)]
        scores = link_scores(hub)
        self.assertEqual(max(scores.values()), 100.0)
        self.assertGreater(scores[SITE + "/p0"], scores[SITE + "/p1"])

    def test_empty_input(self):
        self.assertEqual((link_scores([]), count_inlinks([])), ({}, {}))


class LinkFindingTests(unittest.TestCase):
    def test_broken_links_include_unreachable_targets(self):
        records = [site_page("/", "/gone", "/dead", "/fine"), plain_record(SITE + "/gone", 404), plain_record(SITE + "/dead", None, error={"type": "dns", "message": "x"}),
                   site_page("/fine")]
        self.assertEqual([(row["target"], row["status"]) for row in broken_links(records)], [(SITE + "/gone", 404), (SITE + "/dead", "dns")])
        self.assertEqual(broken_links([records[0]], {SITE + "/fine": 500})[0]["status"], 500)

    def test_navigation_without_urls(self):
        body = '<a onclick="go(1)">Shop</a><a href="javascript:go(2)">Sale</a><a href="#/about">About</a><a href="">Empty</a><a href="/real">Real</a><a href="#top">Top</a>'
        rows = uncrawlable_links([html_record(SITE + "/", page("Home", body=body))])
        self.assertEqual([row["anchor"] for row in rows], ["Shop", "Sale", "About", "Empty"])

    def test_orphans(self):
        records = [site_page("/", "/linked", "/product?utm_source=nav"), site_page("/linked"), site_page("/product?utm_source=nav", canonical=SITE + "/product")]
        known = {"sitemap": {SITE + path for path in ("/", "/linked", "/product", "/lonely")}, "gsc": {SITE + "/lonely"}}
        rows = orphan_candidates(records, known, SITE + "/")
        self.assertEqual([(row["url"], row["known_from"], row["indexability"]) for row in rows], [(SITE + "/lonely", ["gsc", "sitemap"], "unknown")])

    def test_page_level_findings(self):
        records = [site_page("/", "/1"), *[site_page(f"/{number}", f"/{number + 1}", depth=number) for number in range(1, 7)],
                   html_record(SITE + "/icons", page("Icons", body='<a href="/1"><img src="x.png" alt=""></a>'))]
        issues = analyze_links(records, SITE + "/", {SITE + "/lonely"})
        found = {issue["code"]: issue for issue in issues}
        self.assertEqual(set(found), {"deep_page", "link_without_text", "orphan_candidate"})
        self.assertEqual(found["deep_page"]["affected_urls"], [SITE + "/6", SITE + "/5"], "deepest first")
        self.assertEqual(found["orphan_candidate"]["evidence_class"], "potential")

    def test_imported_crawls_are_not_judged_on_links_they_lack(self):
        self.assertEqual(analyze_links([site_page("/", imported=True)], SITE + "/", {SITE + "/x"}), [])


class ParameterTests(unittest.TestCase):
    def test_inventory(self):
        rows = {row["parameter"]: row for row in parameter_rows([f"{SITE}/list?sort=price&page={number}" for number in range(3)] + [f"{SITE}/?p=12", f"{SITE}/list?p=2"])}
        self.assertEqual((rows["sort"]["category"], rows["sort"]["urls"], rows["page"]["distinct_values"]), ("sort", 3, 3))
        self.assertEqual({row["category"] for row in parameter_rows([f"{SITE}/?p=12", f"{SITE}/list?p=2"])}, {"content-id", "pagination"})

    def test_urls_skipped_by_the_crawler_are_still_known(self):
        self.assertIn(SITE + "/?add-to-cart=1", known_urls([site_page("/")], {"skipped_examples": {"action": [SITE + "/?add-to-cart=1"]}}))

    def test_findings(self):
        combinations = [f"/list?color={number}&size=1" for number in range(60)]
        records = [site_page("/", "/list?utm_campaign=menu", "/x?sid=9f8", *combinations), site_page("/list?sort=price"), site_page("/About/"), site_page("/about"),
                   site_page("/a/b/a/b/page"), site_page("/old_page")]
        found = {issue["code"]: issue for issue in analyze_urls(records, {})}
        self.assertEqual(found["url_session_id"]["affected_urls"], [SITE + "/x?sid=9f8"])
        self.assertEqual(found["url_parameters_indexable"]["affected_urls"], [SITE + "/list?sort=price"])
        self.assertEqual(found["internal_tracking_links"]["affected_urls"], [SITE + "/list?utm_campaign=menu"])
        self.assertEqual(sorted(found["url_variants"]["affected_urls"]), [SITE + "/About/", SITE + "/about"])
        self.assertEqual({item["observed"].split(" of ")[0] for item in found["url_crawl_trap"]["evidence"]}, {"path segments repeat", "60 variations"})
        self.assertEqual((found["url_structure"]["max_priority"], found["url_structure"]["risk"]), ("low", "high"), "renaming existing URLs is rarely worth it")

    def test_clean_site(self):
        self.assertEqual(analyze_urls([site_page("/", "/shoes/"), site_page("/shoes/", "/shoes/?page=2"), site_page("/shoes/?page=2")], {}), [])


class SecurityTests(unittest.TestCase):
    def test_findings(self):
        records = [html_record(SITE + "/", page("Home", body='<script src="http://cdn.example.net/x.js"></script>')), html_record("http://example.com/plain", page("Plain"))]
        self.assertEqual(codes(analyze_security(records, SITE + "/")), {"mixed_content", "http_page", "hsts_missing"})

    def test_local_hosts_need_no_https(self):
        self.assertEqual(analyze_security([html_record("http://localhost:3000/", page("Dev"))], "http://localhost:3000/"), [])

    def test_hsts_present(self):
        record = html_record(SITE + "/", page("Home"), headers={"strict-transport-security": "max-age=300"})
        self.assertEqual(analyze_security([record], SITE + "/"), [])


class DirectoryTests(unittest.TestCase):
    def test_summary(self):
        rows = directory_summary([site_page("/blog/a", depth=1), site_page("/blog/b", depth=2), site_page("/shop/x")])
        self.assertEqual((rows[0]["directory"], rows[0]["urls"], rows[0]["indexable"], rows[0]["average_depth"]), ("/blog/", 2, 2, 1.5))


if __name__ == "__main__":
    unittest.main()
