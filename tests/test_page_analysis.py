"""Status, indexability, canonical, metadata, image and duplicate checks on page records."""
import unittest

from support import FILLER, codes, html_record, page, plain_record
from tseo.canonical import analyze_canonicals, canonical_rows, follow_canonicals
from tseo.metadata import analyze_images, analyze_metadata, duplicate_content, duplicate_groups, image_rows, near_duplicate_groups
from tseo.records import index_by_url
from tseo.statuses import analyze_indexability, analyze_statuses, indexable_share, status_rows

SITE = "https://example.com"


def found_urls(issues, code):
    """Paths affected by one issue."""
    return sorted(url.replace(SITE, "") for issue in issues if issue["code"] == code for url in issue["affected_urls"])


class StatusTests(unittest.TestCase):
    def setUp(self):
        self.records = [
            html_record(SITE + "/", page("Home", body='<a href="/old">o</a><a href="/gone">g</a><a href="/err">e</a><a href="/ok">k</a>')),
            html_record(SITE + "/ok", page("Fine")),
            plain_record(SITE + "/old", 301, redirect_to=SITE + "/older"),
            plain_record(SITE + "/older", 302, redirect_to=SITE + "/ok"),
            plain_record(SITE + "/a", 301, redirect_to=SITE + "/b"),
            plain_record(SITE + "/b", 301, redirect_to=SITE + "/a"),
            plain_record(SITE + "/nowhere", 301),
            plain_record(SITE + "/to-gone", 308, redirect_to=SITE + "/gone"),
            plain_record(SITE + "/gone", 410),
            plain_record(SITE + "/err", 503),
            plain_record(SITE + "/dead", None, error={"type": "timeout", "message": "timed out"}),
        ]
        self.issues = analyze_statuses(self.records, SITE + "/")

    def test_each_fault_is_reported_once_and_only_where_it_occurs(self):
        self.assertEqual(found_urls(self.issues, "redirect_loop"), ["/a", "/b"])
        self.assertEqual(found_urls(self.issues, "redirect_chain"), ["/old"])
        self.assertEqual(found_urls(self.issues, "redirect_bad_location"), ["/nowhere"])
        self.assertEqual(found_urls(self.issues, "redirect_to_error"), ["/to-gone"])
        self.assertEqual(found_urls(self.issues, "redirect_temporary"), ["/older"])
        self.assertEqual(found_urls(self.issues, "server_error"), ["/err"])
        self.assertEqual(found_urls(self.issues, "network_error"), ["/dead"])
        self.assertEqual(found_urls(self.issues, "broken_internal_link"), ["/err", "/gone"])
        self.assertEqual(found_urls(self.issues, "link_to_redirect"), ["/old"])

    def test_link_advice_names_the_final_url(self):
        issue = next(item for item in self.issues if item["code"] == "link_to_redirect")
        self.assertEqual(issue["evidence"][0]["expected"], f"link straight to {SITE}/ok")

    def test_redirect_that_drops_https(self):
        records = [html_record(SITE + "/", page("Home", body='<a href="/author">Author</a>')), plain_record(SITE + "/author", 301, redirect_to="http://example.com/author/"),
                   plain_record(SITE + "/partner", 301, redirect_to="http://other.example/")]
        issues = analyze_statuses(records)
        self.assertEqual(found_urls(issues, "redirect_https_to_http"), ["/author"])
        advice = next(item for item in issues if item["code"] == "link_to_redirect")["evidence"][0]["expected"]
        self.assertEqual(advice, "link straight to https://example.com/author/", "never recommend the insecure address")

    def test_rows_show_where_a_chain_ends(self):
        row = next(item for item in status_rows(self.records) if item["url"].endswith("/old"))
        self.assertEqual((row["hops"], row["final_url"], row["final_status"], row["outcome"]), (2, SITE + "/ok", 200, "end"))

    def test_mass_redirects_to_the_home_page(self):
        redirects = [plain_record(f"{SITE}/shop/item-{number}", 301, redirect_to=SITE + "/") for number in range(6)]
        issues = analyze_statuses([html_record(SITE + "/", page("Home")), *redirects], SITE + "/")
        self.assertEqual(len(found_urls(issues, "redirect_to_home")), 6)
        # A host or index redirect is normal, and so is a handful of retired pages.
        issues = analyze_statuses([html_record(SITE + "/", page("Home")), *redirects[:3]], SITE + "/")
        self.assertEqual(found_urls(issues, "redirect_to_home"), [])

    def test_slow_responses_need_several_examples(self):
        slow = [html_record(f"{SITE}/{number}", page(f"Page {number}"), elapsed_ms=2500) for number in range(3)]
        self.assertEqual(len(found_urls(analyze_statuses(slow), "slow_response")), 3)
        self.assertEqual(found_urls(analyze_statuses(slow[:2]), "slow_response"), [])


class IndexabilityTests(unittest.TestCase):
    def test_directives_and_contradictions(self):
        records = [
            html_record(SITE + "/noindex", page("A", head='<meta name="robots" content="noindex">')),
            html_record(SITE + "/both", page("B", canonical=SITE + "/other", head='<meta name="robots" content="noindex">')),
            html_record(SITE + "/typo", page("C", head='<meta name="robots" content="no-index">')),
            html_record(SITE + "/nofollow", page("D", head='<meta name="googlebot" content="nofollow">')),
            html_record(SITE + "/hidden", page("E", head='<meta name="robots" content="noindex">'), inlinks=1,
                        robots={"googlebot_allowed": False, "explanation": "line 2: Disallow: /hidden"}),
            html_record(SITE + "/fine", page("F")),
        ]
        issues = analyze_indexability(records)
        self.assertEqual(found_urls(issues, "noindex_present"), ["/both", "/noindex"])
        self.assertEqual(found_urls(issues, "directive_conflict"), ["/both"])
        self.assertEqual(found_urls(issues, "robots_meta_unknown"), ["/typo"])
        self.assertEqual(found_urls(issues, "page_nofollow"), ["/nofollow"])
        self.assertEqual(found_urls(issues, "directive_unseen"), ["/hidden"])
        self.assertEqual(found_urls(issues, "robots_blocked_linked"), ["/hidden"])

    def test_noindex_is_only_a_potential_issue(self):
        """Many noindex pages are intended, so the toolkit must not call them faults."""
        issue = analyze_indexability([html_record(SITE + "/x", page("X", head='<meta name="robots" content="noindex">'))])[0]
        self.assertEqual(issue["evidence_class"], "potential")

    def test_soft_404_and_empty_app_shell(self):
        records = [html_record(SITE + "/lost", page("Page not found", text="Sorry.")),
                   html_record(SITE + "/app", '<html><head><title>App</title></head><body><div id="root"></div></body></html>')]
        issues = analyze_indexability(records)
        self.assertEqual(found_urls(issues, "soft_404"), ["/lost"])
        self.assertEqual(found_urls(issues, "content_requires_js"), ["/app"])

    def test_indexable_share(self):
        records = [html_record(SITE + "/a", page("A")), html_record(SITE + "/b", page("B", canonical=SITE + "/a")), plain_record(SITE + "/c", 404)]
        self.assertEqual(indexable_share(records), (1, 2))


class CanonicalTests(unittest.TestCase):
    def analyze(self, *records, **options):
        return analyze_canonicals(list(records), **options)

    def test_targets(self):
        records = [
            html_record(SITE + "/good", page("Good", canonical=SITE + "/good")),
            html_record(SITE + "/to-error", page("One", canonical=SITE + "/gone")),
            html_record(SITE + "/to-redirect", page("Two", canonical=SITE + "/moved")),
            html_record(SITE + "/to-noindex", page("Three", canonical=SITE + "/hidden")),
            html_record(SITE + "/to-blocked", page("Four", canonical=SITE + "/blocked")),
            html_record(SITE + "/chain", page("Good", canonical=SITE + "/middle")),
            html_record(SITE + "/middle", page("Good", canonical=SITE + "/good")),
            html_record(SITE + "/loop-a", page("Good", canonical=SITE + "/loop-b")),
            html_record(SITE + "/loop-b", page("Good", canonical=SITE + "/loop-a")),
            html_record(SITE + "/far", page("Far", canonical="https://other.example/far")),
            html_record(SITE + "/insecure", page("Http", canonical="http://example.com/insecure")),
            html_record(SITE + "/hidden", page("Three", head='<meta name="robots" content="noindex">')),
            plain_record(SITE + "/blocked", None, robots={"googlebot_allowed": False, "explanation": "line 1"}),
            plain_record(SITE + "/gone", 404), plain_record(SITE + "/moved", 301, redirect_to=SITE + "/good"),
        ]
        _, issues, unchecked = self.analyze(*records)
        expected = {"canonical_to_error": ["/to-error"], "canonical_to_redirect": ["/to-redirect"], "canonical_to_noindex": ["/to-noindex"],
                    "canonical_to_blocked": ["/to-blocked"], "canonical_chain": ["/chain"], "canonical_loop": ["/loop-a", "/loop-b"],
                    "canonical_cross_domain": ["/far"], "canonical_to_http": ["/insecure"], "canonical_missing": []}
        for code, urls in expected.items():
            with self.subTest(code=code):
                self.assertEqual(found_urls(issues, code), urls)
        self.assertEqual(unchecked, ["http://example.com/insecure", "https://other.example/far"])

    def test_declarations(self):
        records = [
            html_record(SITE + "/none", page("None")),
            html_record(SITE + "/two", page("Two", canonical=SITE + "/two", head=f'<link rel="canonical" href="{SITE}/other">')),
            html_record(SITE + "/late", page("Late", head=f'<div></div><link rel="canonical" href="{SITE}/late">')),
            html_record(SITE + "/fragment", page("Fragment", canonical=SITE + "/fragment#top")),
            html_record(SITE + "/relative", page("Relative", canonical="/relative")),
        ]
        rows, issues, _ = self.analyze(*records)
        self.assertEqual(found_urls(issues, "canonical_missing"), ["/none"])
        self.assertEqual(found_urls(issues, "canonical_multiple"), ["/two"])
        self.assertEqual(found_urls(issues, "canonical_outside_head"), ["/late"])
        self.assertEqual(found_urls(issues, "canonical_invalid"), ["/fragment"])
        self.assertEqual(found_urls(issues, "canonical_relative"), ["/relative"])
        self.assertEqual([row["relation"] for row in rows if row["url"].endswith("/none")], ["missing"])

    def test_one_canonical_for_many_different_pages(self):
        pages = [html_record(f"{SITE}/service-{number}", page(f"Service {number}", canonical=SITE + "/")) for number in range(6)]
        _, issues, _ = self.analyze(html_record(SITE + "/", page("Home", canonical=SITE + "/")), *pages)
        self.assertEqual(len(found_urls(issues, "canonical_many_to_one")), 6)

    def test_parameter_variants_may_share_a_canonical(self):
        pages = [html_record(f"{SITE}/list?sort={number}", page("List", canonical=SITE + "/list")) for number in range(8)]
        _, issues, _ = self.analyze(html_record(SITE + "/list", page("List", canonical=SITE + "/list")), *pages)
        self.assertEqual(issues, [])

    def test_different_content_behind_a_canonical(self):
        text = " ".join(f"unrelated{number} words{number % 7} about{number % 11} engines{number}" for number in range(60))
        records = [html_record(SITE + "/target", page("Target", canonical=SITE + "/target")),
                   html_record(SITE + "/other", page("Other", canonical=SITE + "/target", text=text))]
        self.assertEqual(found_urls(self.analyze(*records)[1], "canonical_different_content"), ["/other"])

    def test_follow(self):
        by_url = index_by_url([html_record(SITE + "/a", page("A", canonical=SITE + "/b")), html_record(SITE + "/b", page("B", canonical=SITE + "/c"))])
        self.assertEqual(follow_canonicals(SITE + "/a", by_url), ([SITE + "/a", SITE + "/b", SITE + "/c"], "unknown"))

    def test_relation_labels(self):
        rows = canonical_rows([html_record(SITE + "/p/", page("P", canonical=SITE + "/p")), html_record(SITE + "/q", page("Q", canonical=SITE + "/r"))])
        self.assertEqual([row["relation"] for row in rows], ["variant", "other page"])


class MetadataTests(unittest.TestCase):
    def test_missing_and_multiple(self):
        records = [
            html_record(SITE + "/ok", page("A clear title", canonical=SITE + "/ok")),
            html_record(SITE + "/empty", "<html><head><title></title></head><body><main>" + FILLER * 3 + "</main></body></html>"),
            html_record(SITE + "/two", page("One", head="<title>Two</title>")),
            html_record(SITE + "/long", page("Word " * 20)),
            html_record(SITE + "/noindex", page(None, head='<meta name="robots" content="noindex">')),
        ]
        issues = analyze_metadata(records)
        self.assertEqual(found_urls(issues, "title_missing"), ["/empty"], "pages that cannot be indexed are left out")
        self.assertEqual(found_urls(issues, "title_multiple"), ["/two"])
        self.assertEqual(found_urls(issues, "title_long"), ["/long"])
        for code in ("description_missing", "h1_missing", "lang_missing", "viewport_missing"):
            self.assertEqual(found_urls(issues, code), ["/empty"], code)

    def test_missing_description_never_gets_a_high_priority(self):
        from tseo.issues import rank
        records = [html_record(f"{SITE}/{number}", page(f"Page {number}", description=None)) for number in range(50)]
        ranked = rank(analyze_metadata(records), importance={f"{SITE}/1": 5})
        self.assertEqual({item["code"]: item["priority"] for item in ranked}, {"description_missing": "low"})

    def test_duplicates_ignore_case_and_spacing(self):
        records = [html_record(SITE + "/a", page("Red  Shoes")), html_record(SITE + "/b", page("red shoes")), html_record(SITE + "/c", page("Blue shoes"))]
        self.assertEqual(duplicate_groups(records, "title"), [("Red Shoes", [SITE + "/a", SITE + "/b"])])

    def test_images(self):
        body = '<img src="/x.jpg"><img src="/y.jpg" alt=""><a href="/z"><img src="/z.jpg" alt=""></a><img src="/w.jpg" alt="A boot" width="10" height="10">'
        records = [html_record(SITE + "/", page("Home", body=body))]
        self.assertEqual([(row["image"], row["in_link"]) for row in image_rows(records)], [("/x.jpg", False), ("/z.jpg", True)])
        self.assertEqual(codes(analyze_images(records)), {"image_alt_missing", "image_dimensions_missing"})


class DuplicateContentTests(unittest.TestCase):
    def test_exact_copies_and_near_copies(self):
        base = " ".join(f"word{number}" for number in range(300))
        records = [html_record(SITE + "/a", page("A", text=base, h1=None)), html_record(SITE + "/a?ref=1", page("A", text=base, h1=None)),
                   html_record(SITE + "/near", page("N", text=base.replace("word150", "changed"), h1=None)),
                   html_record(SITE + "/other", page("O", text=" ".join(f"different{number}" for number in range(300)), h1=None))]
        rows, issues = duplicate_content(records)
        self.assertEqual([(row["kind"], row["pages"]) for row in rows], [("identical", 2), ("near duplicate", 3)])
        self.assertEqual(found_urls(issues, "content_duplicate"), ["/a", "/a?ref=1"])
        self.assertNotIn("/other", found_urls(issues, "content_near_duplicate"))

    def test_canonicalized_copies_are_not_reported(self):
        records = [html_record(SITE + "/a", page("A", canonical=SITE + "/a")), html_record(SITE + "/b", page("A", canonical=SITE + "/a"))]
        self.assertEqual(duplicate_content(records), ([], []))

    def test_grouping_scales_to_many_identical_hashes(self):
        records = [{"url": f"{SITE}/{number}", "simhash": "00000000000000ff"} for number in range(5000)]
        groups = near_duplicate_groups(records)
        self.assertEqual([len(group) for group in groups], [5000])


if __name__ == "__main__":
    unittest.main()
