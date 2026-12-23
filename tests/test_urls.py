"""URL normalization, parameter classification and pattern signatures."""
import unittest

import support  # noqa: F401 - sets the import path
from tseo.urls import (UrlError, classify_param, has_repeated_segments, is_internal, normalize_url, param_categories,
                       top_directory, try_normalize, url_findings, url_signature, variant_key)


class NormalizeTests(unittest.TestCase):
    def check(self, given, expected, **options):
        self.assertEqual(normalize_url(given, **options), expected)

    def test_safe_normalizations(self):
        self.check("HTTPS://Example.COM:443/a/../b/./c", "https://example.com/b/c")
        self.check("http://example.com:80", "http://example.com/")
        self.check("http://example.com:8080/x", "http://example.com:8080/x")
        self.check("https://example.com/%7euser/%e4%bd%a0", "https://example.com/~user/%E4%BD%A0")
        self.check("https://example.com/caf\u00e9?q=\u00fc", "https://example.com/caf%C3%A9?q=%C3%BC")
        self.check("https://example.com/a b", "https://example.com/a%20b")
        self.check("https://example.com/100%", "https://example.com/100%25")
        self.check("https://example.com/#section", "https://example.com/")

    def test_differences_that_matter_are_kept(self):
        for url in ("https://example.com/Path", "https://example.com/path/", "https://example.com/path?b=2&a=1",
                    "https://example.com/path?utm_source=x", "https://example.com//double//slash"):
            self.assertEqual(normalize_url(url), url)

    def test_encoded_reserved_characters_stay_encoded(self):
        # %2F is data, / is a separator. Decoding it would change which resource is meant.
        self.check("https://example.com/a%2fb", "https://example.com/a%2Fb")
        self.check("https://example.com/?u=a%26b", "https://example.com/?u=a%26b")

    def test_optional_normalizations(self):
        url = "https://example.com/Shop/?utm_source=x&b=2&a=1&gclid=9"
        self.check(url, "https://example.com/Shop/?b=2&a=1", drop_tracking=True)
        self.check(url, "https://example.com/shop?a=1&b=2", drop_tracking=True, sort_params=True, lowercase_path=True,
                   trailing_slash="remove")
        self.check("https://example.com/a", "https://example.com/a/", trailing_slash="add")
        self.check("https://example.com/a.pdf", "https://example.com/a.pdf", trailing_slash="add")
        self.check("https://example.com/", "https://example.com/", trailing_slash="remove")
        self.check("https://example.com/?filter_a=1&x=2", "https://example.com/?x=2", drop_params=["filter_*"])

    def test_relative_resolution(self):
        base = "https://example.com/dir/page"
        self.assertEqual(normalize_url("other", base), "https://example.com/dir/other")
        self.assertEqual(normalize_url("//cdn.example.com/x", base), "https://cdn.example.com/x")
        self.assertEqual(normalize_url("?p=2", base), "https://example.com/dir/page?p=2")
        self.assertEqual(normalize_url("../../../up", base), "https://example.com/up")
        self.assertEqual(normalize_url(" \n/trim\t", base), "https://example.com/trim")

    def test_international_host(self):
        self.check("https://b\u00fccher.example/", "https://xn--bcher-kva.example/")

    def test_rejects_unusable_input(self):
        for bad in ("", "   ", "example.com/page", "ftp://example.com", "javascript:void(0)", "https://", "http://[::1",
                    "https://exa mple.com/", "https://user:secret@example.com/", "https://example.com:notaport/"):
            with self.subTest(bad=bad), self.assertRaises(UrlError):
                normalize_url(bad)
        self.assertIsNone(try_normalize("mailto:a@example.com"))

    def test_normalization_is_idempotent(self):
        for url in ("https://example.com/%E2%9C%93/a%2Fb?x=%20y&z", "https://example.com/a;b=1,c/(d)'?[]=1", "http://a.example/%"):
            once = normalize_url(url)
            self.assertEqual(normalize_url(once), once)


class ClassificationTests(unittest.TestCase):
    def test_parameter_categories(self):
        expected = {"utm_source": "tracking", "gclid": "tracking", "PHPSESSID": "session", "orderby": "sort", "paged": "pagination",
                    "variant": "variant", "q": "search", "per_page": "view", "currency": "locale", "filter_color": "filter",
                    "filter.p.m.custom.material": "filter", "add-to-cart": "action", "page_id": "content-id", "xyz": "unknown"}
        for name, category in expected.items():
            self.assertEqual(classify_param(name), category, name)

    def test_p_depends_on_path(self):
        self.assertEqual(param_categories("https://example.com/?p=12"), {"p": "content-id"})
        self.assertEqual(param_categories("https://example.com/shoes?p=2"), {"p": "pagination"})

    def test_internal_scope(self):
        hosts = {"www.example.com"}
        self.assertTrue(is_internal("https://example.com/a", hosts))
        self.assertFalse(is_internal("https://shop.example.com/", hosts))
        self.assertTrue(is_internal("https://shop.example.com/", hosts, include_subdomains=True))
        self.assertFalse(is_internal("https://notexample.com/", hosts, include_subdomains=True))


class StructureTests(unittest.TestCase):
    def test_repeated_segments(self):
        self.assertTrue(has_repeated_segments("/a/b/a/b/"))
        self.assertTrue(has_repeated_segments("/x/x/x"))
        self.assertFalse(has_repeated_segments("/shop/shoes/shop-now/"))
        self.assertFalse(has_repeated_segments("/2024/2024/report"))

    def test_findings(self):
        self.assertEqual(url_findings("https://example.com/clean-path/"), [])
        found = url_findings("https://example.com/A_b//c%20d;jsessionid=1?a=1&a=2&b&c=3")
        for code in ("uppercase", "underscore", "double_slash", "space_in_path", "session_in_path", "param_without_value",
                     "many_params", "repeated_param"):
            self.assertIn(code, found)
        self.assertNotIn("uppercase", url_findings("https://example.com/caf%C3%A9"))

    def test_signatures_group_templates(self):
        self.assertEqual(url_signature("https://example.com/blog/2024/my-post/"), "/blog/{n}/{slug}/")
        self.assertEqual(url_signature("https://example.com/product/red-shoe.html"), "/product/{slug}.html")
        self.assertEqual(url_signature("https://example.com/shop/?b=1&a=2"), "/{slug}/?a=&b=")
        self.assertEqual(url_signature("https://example.com/"), "/")
        self.assertEqual(top_directory("https://example.com/blog/post"), "/blog/")
        self.assertEqual(top_directory("https://example.com/about"), "/")

    def test_variant_key(self):
        keys = {variant_key(url) for url in ("http://example.com/About", "https://www.example.com/about/",
                                             "https://example.com/about/index.html")}
        self.assertEqual(len(keys), 1)
        self.assertNotEqual(variant_key("https://example.com/a?x=1"), variant_key("https://example.com/a"))


if __name__ == "__main__":
    unittest.main()
