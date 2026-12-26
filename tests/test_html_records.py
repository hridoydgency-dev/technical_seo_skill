"""HTML extraction, robots directives, canonical selection and indexability classification."""
import unittest

import support
from tseo.crawler import record_from_html
from tseo.htmlparse import extract
from tseo.records import (classify, effective_canonical, hamming, parse_link_header, resolve_chain, robots_directives,
                          shingle_hash)

URL = "https://example.com/dir/page"


def parse(html, url=URL):
    return extract(html, url)


class HeadTests(unittest.TestCase):
    def test_basic_elements(self):
        page = parse('<!DOCTYPE html><html lang="en-GB"><head><title> A &amp; B\n title </title>'
                     '<META NAME="Description" CONTENT="Desc &quot;x&quot;"><meta name="viewport" content="width=device-width">'
                     '<link rel="canonical" href="/dir/page"></head><body><h1>Main <em>heading</em></h1><h2>Sub</h2></body></html>')
        self.assertEqual(page["title"], "A & B title")
        self.assertEqual(page["description"], 'Desc "x"')
        self.assertEqual(page["lang"], "en-GB")
        self.assertEqual(page["headings"], [[1, "Main heading"], [2, "Sub"]])
        canonical = page["canonicals"][0]
        self.assertEqual((canonical["url"], canonical["in_head"], canonical["relative"]), (URL, True, True))

    def test_element_not_allowed_in_head_moves_later_tags_to_the_body(self):
        page = parse('<html><head><title>T</title><div>banner</div><link rel="canonical" href="/x">'
                     '<link rel="alternate" hreflang="de" href="/de"></head><body>text</body></html>')
        self.assertEqual(page["head_closed_by"], "div")
        self.assertFalse(page["canonicals"][0]["in_head"])
        self.assertFalse(page["hreflang"][0]["in_head"])
        self.assertIn("banner", page["text"])

    def test_bare_text_closes_the_head(self):
        page = parse('<html><head>oops<link rel="canonical" href="/x"></head><body>b</body></html>')
        self.assertEqual(page["head_closed_by"], "text")
        self.assertFalse(page["canonicals"][0]["in_head"])
        self.assertEqual(page["text"], "oops b")

    def test_noscript_image_is_a_risk_not_a_verified_break(self):
        page = parse('<head><noscript><img src="/pixel.gif"></noscript><link rel="canonical" href="/x"></head><body></body>')
        self.assertIsNone(page["head_closed_by"])
        self.assertEqual(page["canonicals"][0]["head_risk"], "noscript > img")
        self.assertTrue(page["canonicals"][0]["in_head"])

    def test_scripts_styles_and_missing_head_tags_do_not_close_the_head(self):
        page = parse('<!doctype html><meta charset="utf-8"><script>var a = "<div>";</script><style>a{}</style>'
                     '<link rel="canonical" href="https://example.com/x"><p>Body starts</p>')
        self.assertTrue(page["canonicals"][0]["in_head"])
        self.assertEqual(page["head_closed_by"], "p")

    def test_svg_title_is_not_a_page_title(self):
        page = parse("<head><title>Real</title></head><body><svg><title>Icon</title></svg></body>")
        self.assertEqual([title["text"] for title in page["titles"]], ["Real"])

    def test_base_href_changes_resolution(self):
        page = parse('<head><base href="https://cdn.example.com/root/"></head><body><a href="x">x</a></body>')
        self.assertEqual(page["links"][0]["url"], "https://cdn.example.com/root/x")

    def test_canonical_problems(self):
        page = parse('<head><link rel="canonical" href=""><link rel="canonical" href="/a#frag">'
                     '<link rel="canonical" media="print" href="/b"></head>')
        first, second, third = page["canonicals"]
        self.assertEqual(first["problem"], "empty href")
        self.assertTrue(second["fragment"])
        self.assertEqual(third["ignored_attributes"], ["media"])

    def test_meta_refresh(self):
        page = parse('<head><meta http-equiv="refresh" content="0; url=\'/new\'"></head>')
        self.assertEqual((page["meta_refresh"]["delay"], page["meta_refresh"]["url"]), (0.0, "https://example.com/new"))


class LinkAndImageTests(unittest.TestCase):
    def test_links(self):
        page = parse('<nav><a href="/a" rel="nofollow">A</a></nav><main><a href="b?x=1&amp;y=2"><img alt="Boots"></a>'
                     '<a href="#top">t</a><a href="mailto:a@b.c">m</a><a href="javascript:go()">j</a><a onclick="go()">o</a>'
                     '<a href="#/route">r</a><a>plain</a><a href="http://">bad</a>'
                     '<button onclick="location.href=\'/x\'">b</button></main>')
        by_text = {link["text"]: link for link in page["links"]}
        self.assertEqual((by_text["A"]["region"], by_text["A"]["nofollow"]), ("nav", True))
        self.assertEqual(by_text["Boots"]["url"], "https://example.com/dir/b?x=1&y=2")
        self.assertEqual({text: by_text[text]["problem"] for text in "tmjor"},
                         {"t": "fragment", "m": "non-http", "j": "javascript", "o": "scripted-only", "r": "hash-route"})
        self.assertEqual(by_text["plain"]["problem"], "no-href")
        self.assertEqual(by_text["bad"]["problem"], "invalid")
        self.assertEqual(page["scripted_links"], ["<button onclick>"])

    def test_images_distinguish_missing_and_empty_alt(self):
        page = parse('<img src="a.jpg"><img src="b.jpg" alt=""><img data-src="c.jpg" alt="C" loading="lazy">')
        self.assertEqual([image["alt"] for image in page["images"]], [None, "", "C"])
        self.assertEqual(page["images"][2]["lazy_src"], "c.jpg")

    def test_insecure_resources(self):
        page = parse('<script src="http://cdn.example.com/a.js"></script><img src="https://example.com/i.png">')
        self.assertEqual(page["insecure_resources"], [["script", "http://cdn.example.com/a.js"]])


class RobustnessTests(unittest.TestCase):
    def test_malformed_html_still_yields_content(self):
        page = parse("<html><head><title>Broken & unclosed</title><meta name=description content='x'"
                     "><body><h1>Broken <b>heading</h1><p>Text <a href=/about>about<a href='/dup-a'>dup</a>"
                     "<![weird[ stuff <table><tr><td>cell")
        self.assertEqual(page["title"], "Broken & unclosed")
        self.assertEqual(page["h1"], ["Broken heading"])
        self.assertEqual([link["url"] for link in page["links"]], ["https://example.com/about", "https://example.com/dup-a"])
        self.assertIn("cell", page["text"])

    def test_empty_and_non_html_input(self):
        for text in ("", "just text", "<", "<!--", "<!-- unclosed", "\x00\x01", "<a href=", "<script>while(1)"):
            with self.subTest(text=text):
                self.assertIsInstance(parse(text)["links"], list)

    def test_jsonld_is_captured_even_when_unclosed(self):
        page = parse('<script type="application/ld+json">{"@type":"Thing"}</script><script type="application/ld+json">{"@type":')
        self.assertEqual(len(page["jsonld"]), 2)
        self.assertTrue(page["jsonld"][1]["unclosed"])

    def test_word_count_handles_cjk(self):
        self.assertEqual(parse("<p>one two three</p>")["word_count"], 3)
        self.assertEqual(parse("<p>\u65e5\u672c\u8a9e\u306e\u6587\u7ae0</p>")["word_count"], 3)

    def test_main_text_excludes_navigation(self):
        page = parse("<nav>Menu items</nav><main>Actual content</main><footer>Legal</footer>")
        self.assertEqual(page["main_text"], "Actual content")
        self.assertIn("Menu", page["text"])


class DirectiveTests(unittest.TestCase):
    def directives(self, *headers, meta=()):
        return robots_directives({"meta_robots": [{"name": name, "content": content, "in_head": True} for name, content in meta],
                                  "x_robots_tag": list(headers)})

    def test_sources_are_summed(self):
        result = self.directives("nosnippet", meta=[("robots", "index, follow"), ("googlebot", "noindex")])
        self.assertTrue(result["noindex"])
        self.assertEqual(result["directives"]["noindex"], ["meta googlebot"])
        self.assertIn("nosnippet", result["directives"])

    def test_agent_prefixes(self):
        self.assertFalse(self.directives("otherbot: noindex, nofollow")["noindex"])
        self.assertTrue(self.directives("googlebot: noindex")["noindex"])
        self.assertTrue(self.directives("otherbot: noindex", "noindex")["noindex"])
        self.assertFalse(self.directives(meta=[("bingbot", "noindex")])["noindex"])

    def test_none_and_values(self):
        result = self.directives(meta=[("robots", "NONE")])
        self.assertTrue(result["noindex"] and result["nofollow"])
        result = self.directives(meta=[("robots", "max-snippet:-1, max-image-preview:large")])
        self.assertEqual(set(result["directives"]), {"max-snippet:-1", "max-image-preview:large"})
        self.assertEqual(self.directives(meta=[("robots", "no-index")])["unknown"], ["no-index"])

    def test_unavailable_after(self):
        self.assertTrue(self.directives("unavailable_after: 25 Jun 2010 15:00:00 PST")["noindex"])
        self.assertTrue(self.directives("unavailable_after: Fri, 25 Jun 2010 15:00:00 GMT")["noindex"])
        self.assertFalse(self.directives("unavailable_after: 2999-01-01")["noindex"])


class ClassifyTests(unittest.TestCase):
    def state(self, html, **changes):
        record = record_from_html(html, URL)
        record.update(changes)
        return classify(record)

    def test_states(self):
        good = support.page("Good")
        self.assertEqual(self.state(good)["state"], "indexable")
        self.assertEqual(self.state(good, status=404)["state"], "client_error")
        self.assertEqual(self.state(good, status=503)["state"], "server_error")
        self.assertEqual(self.state(good, status=204)["state"], "other_status")
        self.assertEqual(self.state(good, status=301, redirect_to="https://example.com/x")["state"], "redirect")
        self.assertEqual(self.state(good, status=None, error={"type": "timeout", "message": "t"})["state"], "network_error")
        self.assertEqual(self.state(good, x_robots_tag=["noindex"])["state"], "noindex")
        self.assertEqual(self.state(support.page("C", canonical="https://example.com/other"))["state"], "canonicalized")
        self.assertEqual(self.state(support.page("C", canonical=URL))["state"], "indexable")

    def test_blocked_page_cannot_show_its_noindex(self):
        result = self.state(support.page("X"), x_robots_tag=["noindex"],
                            robots={"googlebot_allowed": False, "explanation": "line 2"})
        self.assertEqual(result["state"], "blocked_by_robots")
        self.assertTrue(any("noindex cannot be seen" in text for text in result["conflicts"]))

    def test_unreadable_robots_file_is_not_called_a_rule(self):
        robots = {"googlebot_allowed": False, "explanation": "robots.txt unreachable"}
        silent = self.state("", status=None, error={"type": "dns", "message": "host name did not resolve"}, robots=robots)
        self.assertEqual((silent["state"], silent["reasons"]), ("network_error", ["dns: host name did not resolve"]))
        answered = self.state(support.page("X"), robots=robots)
        self.assertEqual(answered["state"], "blocked_by_robots")
        self.assertIn("could not be read", answered["reasons"][0])
        rule = self.state("", status=None, error={"type": "timeout", "message": "t"}, robots={"googlebot_allowed": False, "explanation": "line 2: Disallow: /x"})
        self.assertEqual(rule["state"], "blocked_by_robots")

    def test_meta_refresh_counts_as_redirect_only_when_instant(self):
        self.assertEqual(self.state('<meta http-equiv="refresh" content="0;url=/new">text')["state"], "redirect")
        self.assertEqual(self.state('<meta http-equiv="refresh" content="30;url=/new">text')["state"], "indexable")

    def test_warnings(self):
        self.assertTrue(self.state(support.page("Page not found", text="Sorry."))["warnings"])
        self.assertTrue(self.state('<div id="root"></div><script src="/a.js"></script>')["warnings"])
        self.assertEqual(self.state(support.page("Boot repair"))["warnings"], [])

    def test_soft_404_detection_does_not_fire_on_normal_text(self):
        article = support.page("How to fix a 404 page", text="Error pages: when a page is not found. " + support.FILLER * 8)
        self.assertEqual(self.state(support.page("Lost and found office"))["warnings"], [])
        self.assertIn("404", self.state(article)["warnings"][0])  # an article about 404s is a known false positive

    def test_effective_canonical_ignores_unusable_tags(self):
        def canonical(html):
            return effective_canonical(record_from_html(html, URL))
        self.assertIsNone(canonical('<body><link rel="canonical" href="/x"></body>'))
        self.assertIsNone(canonical('<head><link rel="canonical" hreflang="en" href="/x"></head>'))
        self.assertIsNone(canonical('<head><link rel="canonical" href="/x"><link rel="canonical" href="/y"></head>'))
        self.assertEqual(canonical('<head><link rel="canonical" href="/x"><link rel="canonical" href="/x"></head>'),
                         "https://example.com/x")


class HelperTests(unittest.TestCase):
    def test_link_header(self):
        parsed = parse_link_header(['<https://example.com/a,b>; rel="canonical", </de>; rel=alternate; hreflang="de"'], URL)
        self.assertEqual(parsed[0]["url"], "https://example.com/a,b")
        self.assertEqual((parsed[1]["url"], parsed[1]["hreflang"]), ("https://example.com/de", "de"))

    def test_simhash_separates_similar_from_different(self):
        base = support.FILLER * 3
        similar = shingle_hash(base + "One extra sentence at the very end.")
        different = shingle_hash("Completely unrelated discussion of tax law, court filings and appeal deadlines. " * 8)
        self.assertLessEqual(hamming(shingle_hash(base), similar), 8)
        self.assertGreater(hamming(shingle_hash(base), different), 15)
        self.assertIsNone(shingle_hash("too short"))

    def test_resolve_chain(self):
        def hop(url, target):
            return {"url": url, "status": 301, "redirect_to": target}
        by_url = {"a": hop("a", "b"), "b": hop("b", "c"), "c": {"url": "c", "status": 200}, "x": hop("x", "y"), "y": hop("y", "x"),
                  "z": hop("z", "unknown")}
        self.assertEqual(resolve_chain("a", by_url), (["a", "b", "c"], "end"))
        self.assertEqual(resolve_chain("x", by_url), (["x", "y", "x"], "loop"))
        self.assertEqual(resolve_chain("z", by_url), (["z", "unknown"], "unknown"))


if __name__ == "__main__":
    unittest.main()
