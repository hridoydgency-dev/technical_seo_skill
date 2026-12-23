"""JSON-LD parsing and validation, hreflang codes, return links and targets."""
import json
import unittest

from support import codes, html_record, jsonld, page, plain_record
from tseo.hreflang import analyze_hreflang, code_problem, intent_notes
from tseo.sitemaps import parse_sitemap
from tseo.structured_data import analyze_structured_data, missing_paths, parse_page, rule_type, rules, validate_page, value_problems

SITE = "https://example.com"
CONTEXT = {"@context": "https://schema.org"}


def with_schema(*blocks, title="Red shoe", url=SITE + "/p"):
    return html_record(url, page(title, head="".join(jsonld(block) for block in blocks)))


def first_row(*blocks, **options):
    return validate_page(with_schema(*blocks, **options))["rows"][0]


class ParsingTests(unittest.TestCase):
    def errors(self, raw):
        return parse_page(with_schema(raw))["errors"]

    def test_syntax_errors_name_the_likely_cause(self):
        cases = {
            '{"@context": "https://schema.org", "@type": "Product",}': "trailing comma",
            '{"@context": "https://schema.org", "@type": "Product", "name": "a\nb"}': "raw line break",
            '{\u201c@context\u201d: \u201chttps://schema.org\u201d}': "curly quotes",
            "{'@context': 'https://schema.org'}": "single quotes",
            '{&quot;@context&quot;: 1}': "HTML-escaped quotes",
            '{"@context": "https://schema.org", // note\n "@type": "Product"}': "comments are not allowed",
            "": "empty script",
        }
        for raw, expected in cases.items():
            with self.subTest(expected=expected):
                self.assertIn(expected, self.errors(raw)[0])

    def test_context_and_type_are_checked(self):
        self.assertIn("@context is missing", self.errors({"@type": "Product"})[0])
        self.assertIn("no @type", self.errors({**CONTEXT, "name": "x"})[0])

    def test_graph_arrays_and_wrappers(self):
        page_data = parse_page(with_schema({**CONTEXT, "@graph": [{"@type": "Organization", "@id": "#o"}, {"@type": ["Person", "Thing"]}]},
                                           [{**CONTEXT, "@type": "WebSite"}], "<!-- " + json.dumps({**CONTEXT, "@type": "Event"}) + " -->"))
        self.assertEqual([item["types"] for item in page_data["items"]], [["Organization"], ["Person", "Thing"], ["WebSite"], ["Event"]])
        self.assertEqual(page_data["errors"], [])

    def test_extreme_nesting_does_not_crash(self):
        raw = '{"@context":"https://schema.org","@type":"Thing","a":' * 1500 + "1" + "}" * 1500
        self.assertIsInstance(parse_page(with_schema(raw))["errors"], list)


class RequirementTests(unittest.TestCase):
    def test_product_needs_a_name_and_one_of_three(self):
        row = first_row({**CONTEXT, "@type": "Product", "name": "Red shoe"})
        self.assertEqual((row["result"], row["missing_required"]), ("missing required", ["review|aggregateRating|offers"]))
        row = first_row({**CONTEXT, "@type": "Product", "name": "Red shoe", "offers": {"@type": "Offer", "price": 0}})
        self.assertEqual(row["result"], "requirements met", "a price of 0 is valid")
        self.assertEqual(row["merchant_listing"], "missing image, offers.priceCurrency|offers.priceSpecification.priceCurrency")

    def test_nested_rule_must_hold_for_every_value(self):
        node = {"offers": [{"price": 1}, {"availability": "InStock"}], "author": "Jane"}
        self.assertEqual(missing_paths(node, ["offers.price", "author.name"], {}), ["offers.price", "author.name"])

    def test_references_by_id_are_resolved(self):
        result = validate_page(with_schema({**CONTEXT, "@graph": [
            {"@type": "Product", "name": "Red shoe", "offers": {"@id": "#offer"}}, {"@type": "Offer", "@id": "#offer", "price": "5.00", "priceCurrency": "EUR"},
            {"@type": "Organization", "@id": "#nobody"}]}))
        by_type = {row["type"]: row for row in result["rows"]}
        self.assertEqual(by_type["Product"]["result"], "requirements met")
        self.assertEqual(by_type["Organization"]["result"], "unresolved reference")

    def test_subtypes_use_their_parents_rules(self):
        self.assertEqual((rule_type("Dentist"), rule_type("BlogPosting"), rule_type("WebPage")), ("LocalBusiness", "Article", None))
        self.assertEqual(first_row({**CONTEXT, "@type": "Dentist", "name": "D"})["missing_required"], ["address"])

    def test_breadcrumbs(self):
        good = {**CONTEXT, "@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Shoes", "item": SITE + "/shoes"}, {"@type": "ListItem", "position": 2, "name": "Red"}]}
        self.assertEqual(first_row(good)["result"], "requirements met")
        bad = {**CONTEXT, "@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 0, "name": "Shoes"}, {"@type": "ListItem", "position": 1, "item": SITE + "/x"}]}
        problems = " ".join(first_row(bad)["problems"])
        for text in ("position values should count 1, 2, 3", "entry 1 has no item URL", "entry 2 has no name"):
            self.assertIn(text, problems)

    def test_types_without_a_google_feature_are_not_called_faulty(self):
        row = first_row({**CONTEXT, "@type": "Service", "name": "Repairs"})
        self.assertEqual((row["result"], row["missing_required"]), ("no Google rich result documented", []))


class ValueTests(unittest.TestCase):
    def test_formats(self):
        good = {"datePublished": "2026-05-01T10:00:00+02:00", "price": "19.99", "priceCurrency": "EUR", "url": SITE, "gtin13": "4006381333931",
                "availability": "https://schema.org/InStock", "duration": "PT1M30S", "ratingValue": "4.5", "latitude": "52.5"}
        self.assertEqual(value_problems(good), [])
        bad = {"datePublished": "01.05.2026", "price": "1.299,00 \u20ac", "priceCurrency": "\u20ac", "url": "/p", "gtin13": "4006381333932", "availability": "In stock",
               "duration": "90 seconds", "ratingValue": 9, "latitude": 200, "reviewCount": 0, "sku": ""}
        self.assertEqual(len(value_problems(bad)), len(bad), value_problems(bad))

    def test_rating_scale(self):
        self.assertEqual(value_problems({"ratingValue": 88, "bestRating": 100, "worstRating": 0}), [])
        self.assertIn("outside 1 to 5", value_problems({"ratingValue": 88})[0])


class PageFindingTests(unittest.TestCase):
    def find(self, *records):
        return {issue["code"]: issue for issue in analyze_structured_data(records)[1]}

    def test_self_serving_reviews_are_a_policy_risk(self):
        found = self.find(with_schema({**CONTEXT, "@type": "Dentist", "name": "D", "address": "x", "aggregateRating": {"@type": "AggregateRating", "ratingValue": 5, "reviewCount": 9}}))
        self.assertEqual(found["schema_policy_risk"]["evidence_class"], "potential")

    def test_name_that_visitors_cannot_see(self):
        self.assertIn("schema_policy_risk", self.find(with_schema({**CONTEXT, "@type": "Product", "name": "Hidden thing", "offers": {"@type": "Offer", "price": 1}})))

    def test_two_sources_that_disagree(self):
        products = [{**CONTEXT, "@type": "Product", "name": "Red shoe", "offers": {"@type": "Offer", "price": price, "priceCurrency": "EUR"}} for price in (59, 49)]
        self.assertIn("with different values", self.find(with_schema(*products))["schema_conflict"]["evidence"][0]["observed"])

    def test_expired_job_and_retired_feature(self):
        job = {**CONTEXT, "@type": "JobPosting", "title": "Cobbler", "validThrough": "2020-01-01"}
        found = self.find(with_schema(job, {**CONTEXT, "@type": "HowTo", "name": "x"}))
        self.assertIn("schema_expired_job", found)
        self.assertEqual(found["schema_retired_feature"]["max_priority"], "low")

    def test_rule_file_is_complete(self):
        wanted = {"Organization", "LocalBusiness", "WebSite", "BreadcrumbList", "Article", "Product", "Offer", "AggregateRating", "Review", "Event", "JobPosting",
                  "VideoObject", "ImageObject", "Course", "Recipe", "ProfilePage", "SoftwareApplication"}
        self.assertEqual(wanted - set(rules()["types"]), set())
        self.assertEqual({"WebPage", "Service", "Person"} - set(rules()["valid_without_rich_result"]), set())


class HreflangTests(unittest.TestCase):
    def pages(self, **options):
        """English and German versions that link to each other, with one change applied."""
        tags = {"en": "/en/", "de": "/de/", "x-default": "/en/"}
        tags.update(options.get("tags", {}))
        head = "".join(f'<link rel="alternate" hreflang="{code}" href="{SITE}{path}">' for code, path in tags.items())
        german = options.get("german", head)
        return [html_record(SITE + "/en/", page("English", head=head, canonical=options.get("canonical"))), html_record(SITE + "/de/", page("Deutsch", head=german))]

    def test_codes(self):
        for good in ("en", "en-GB", "zh-Hant-TW", "zh-Hant", "x-default", "DE-at"):
            self.assertIsNone(code_problem(good), good)
        expected = {"en-UK": "use GB", "en_GB": "use a hyphen", "jp": "use ja", "us": "use en-US", "es-419": "unexpected part", "es-LATAM": "unexpected part", "eu-EU": "not an ISO 3166-1",
                    "": "empty value", "BE": None, "xx": "not an ISO 639-1"}
        for code, text in expected.items():
            with self.subTest(code=code):
                (self.assertIsNone(code_problem(code)) if text is None else self.assertIn(text, code_problem(code) or ""))

    def test_country_used_as_language(self):
        self.assertIn("is a country, not a language", code_problem("AT"))
        self.assertEqual(intent_notes([{"hreflang": "br"}, {"hreflang": "sv"}]), ["br means Breton; use pt-BR for Brazil"])

    def test_correct_set_has_no_findings(self):
        rows, issues, unchecked = analyze_hreflang(self.pages())
        self.assertEqual((len(rows), issues, unchecked), (6, [], []))

    def test_faults(self):
        self.assertEqual(codes(analyze_hreflang(self.pages(german=""))[1]), {"hreflang_no_return"})
        self.assertEqual(codes(analyze_hreflang(self.pages(canonical=SITE + "/"))[1]), {"hreflang_canonical_conflict"})
        self.assertEqual(codes(analyze_hreflang(self.pages(tags={"fr": "/fr/"}))[1]), set(), "an unknown target is reported, not judged")
        self.assertEqual(analyze_hreflang(self.pages(tags={"fr": "/fr/"}))[2], [SITE + "/fr/"])
        broken = self.pages(tags={"fr": "/fr/"}) + [plain_record(SITE + "/fr/", 404)]
        self.assertEqual(codes(analyze_hreflang(broken)[1]), {"hreflang_bad_target", "hreflang_no_return"})

    def test_missing_self_reference_and_double_code(self):
        head = f'<link rel="alternate" hreflang="de" href="{SITE}/de/"><link rel="alternate" hreflang="de" href="{SITE}/de2/">'
        found = codes(analyze_hreflang([html_record(SITE + "/en/", page("English", head=head))])[1])
        self.assertEqual(found, {"hreflang_no_self", "hreflang_conflict"})

    def test_tags_outside_the_head_do_not_count(self):
        records = self.pages(german=f'<div></div><link rel="alternate" hreflang="en" href="{SITE}/en/"><link rel="alternate" hreflang="de" href="{SITE}/de/">')
        found = codes(analyze_hreflang(records)[1])
        self.assertIn("hreflang_outside_head", found)
        self.assertIn("hreflang_no_return", found)

    def test_annotations_from_a_sitemap(self):
        entry = "".join(f'<url><loc>{SITE}{path}</loc><xhtml:link rel="alternate" hreflang="en" href="{SITE}/en/"/><xhtml:link rel="alternate" hreflang="de" href="{SITE}/de/"/></url>'
                        for path in ("/en/", "/de/"))
        sitemap = parse_sitemap(('<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">' + entry + "</urlset>").encode(), SITE + "/s.xml")
        records = [html_record(SITE + path, page(path)) for path in ("/en/", "/de/")]
        self.assertEqual(codes(analyze_hreflang(records, sitemap.entries)[1]), {"hreflang_no_x_default"})

    def test_reach_counts_all_pages_not_only_annotated_ones(self):
        others = [html_record(f"{SITE}/{number}", page(f"Page {number}")) for number in range(98)]
        issue = analyze_hreflang(self.pages(german="") + others)[1][0]
        self.assertEqual((issue["affected_count"], issue["affected_total"]), (1, 100))


if __name__ == "__main__":
    unittest.main()
