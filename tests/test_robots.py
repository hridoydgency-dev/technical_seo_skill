"""Robots.txt parsing and matching against the documented rules."""
import unittest

import support
from tseo.net import HttpClient
from tseo.robots import RobotsFile, access_matrix, interpret_status, load_robots

HOST = "https://example.com"


def allowed(text, path, agent="Googlebot"):
    return RobotsFile(text).check(HOST + path, agent).allowed


class MatchingTests(unittest.TestCase):
    def test_examples_from_googles_specification(self):
        # (allow rule, disallow rule, path, allowed?) from the "Order of precedence for rules" section.
        cases = [("/p", "/", "/page", True), ("/folder", "/folder", "/folder/page", True), ("/page", "/*.htm", "/page.htm", False),
                 ("/page", "/*.ph", "/page.php5", True), ("/$", "/", "/", True), ("/$", "/", "/page.htm", False)]
        for allow, disallow, path, expected in cases:
            with self.subTest(allow=allow, disallow=disallow, path=path):
                self.assertEqual(allowed(f"user-agent: *\ndisallow: {disallow}\nallow: {allow}", path), expected)

    def test_path_patterns(self):
        rules = "User-agent: *\nDisallow: "
        self.assertFalse(allowed(rules + "/fish", "/fishheads/yummy.html"))
        self.assertTrue(allowed(rules + "/fish", "/Fish.asp"))
        self.assertTrue(allowed(rules + "/fish/", "/fish"))
        self.assertFalse(allowed(rules + "/*.php$", "/folder/filename.php"))
        self.assertTrue(allowed(rules + "/*.php$", "/filename.php?parameters"))
        self.assertFalse(allowed(rules + "/*?sort=", "/shop?sort=price"))
        self.assertTrue(allowed(rules + "/*?sort=", "/shop?color=red&sort=price"))
        self.assertTrue(allowed(rules, "/anything"))

    def test_escapes_are_compared_in_one_form(self):
        self.assertFalse(allowed("User-agent: *\nDisallow: /caf\u00e9", "/caf%C3%A9/menu"))
        self.assertFalse(allowed("User-agent: *\nDisallow: /%7Euser", "/~user/x"))
        self.assertFalse(allowed("User-agent: *\nDisallow: /a%2fb", "/a%2Fb"))

    def test_group_selection(self):
        text = ("User-agent: googlebot-news\nDisallow: /news\n\nUser-agent: *\nDisallow: /all\n\n"
                "User-agent: Googlebot\nDisallow: /google\n\nUser-agent: googlebot\nDisallow: /more")
        self.assertTrue(allowed(text, "/all"))          # a specific group replaces the * group
        self.assertFalse(allowed(text, "/google"))
        self.assertFalse(allowed(text, "/more"))        # groups for one agent merge
        self.assertFalse(allowed(text, "/news", "Googlebot-News"))
        self.assertTrue(allowed(text, "/google", "Googlebot-News"))
        self.assertFalse(allowed(text, "/google", "Googlebot-Image"))  # falls back to Googlebot
        self.assertFalse(allowed(text, "/all", "Bingbot"))
        self.assertTrue(allowed(text, "/all", "AdsBot-Google"))        # ignores the * group

    def test_applebot_follows_googlebot_without_its_own_group(self):
        text = "User-agent: Googlebot\nDisallow: /g\n\nUser-agent: *\nDisallow: /x"
        self.assertFalse(allowed(text, "/g", "Applebot"))
        self.assertTrue(allowed(text, "/g", "Applebot-Extended"))
        self.assertFalse(allowed(text, "/x", "Applebot-Extended"))

    def test_shared_group_and_other_fields(self):
        text = "User-agent: a\nCrawl-delay: 5\nSitemap: https://example.com/s.xml\nFoo: bar\nUser-agent: b\nDisallow: /x"
        robots = RobotsFile(text)
        self.assertFalse(robots.check(HOST + "/x", "a").allowed)
        self.assertFalse(robots.check(HOST + "/x", "b").allowed)
        self.assertEqual(robots.crawl_delay("a"), 5.0)
        self.assertEqual(robots.sitemaps, [("https://example.com/s.xml", 3)])

    def test_lenient_syntax_accepted_by_google(self):
        self.assertFalse(allowed("User-agent *\nDisallow /x", "/x"))
        self.assertFalse(allowed("Useragent: *\nDissallow: /x", "/x"))
        codes = [finding["code"] for finding in RobotsFile("Useragent: *\nDissallow: /x").findings]
        self.assertEqual(codes, ["misspelled", "misspelled"])
        self.assertTrue(allowed("User-agent: *\nDisallow: /\nAllow: /index.html", "/"))

    def test_unrecognised_agent_does_not_leak_rules_into_the_previous_group(self):
        text = "User-agent: *\nDisallow: /tmp\n\nUser-agent: 360Spider\nDisallow: /"
        self.assertTrue(allowed(text, "/page"))
        self.assertIn("bad_agent", [finding["code"] for finding in RobotsFile(text).findings])

    def test_explains_the_deciding_line(self):
        decision = RobotsFile("User-agent: *\nDisallow: /private/").check(HOST + "/private/a")
        self.assertEqual(decision.explain(), "line 2: Disallow: /private/ (group: *)")

    def test_robots_txt_itself_is_always_allowed(self):
        self.assertTrue(allowed("User-agent: *\nDisallow: /", "/robots.txt"))


class FindingTests(unittest.TestCase):
    def codes(self, text):
        return {finding["code"] for finding in RobotsFile(text).findings}

    def test_reports_mistakes(self):
        self.assertIn("rule_without_group", self.codes("Disallow: /x"))
        self.assertIn("unsupported", self.codes("User-agent: *\nNoindex: /x"))
        self.assertIn("missing_slash", self.codes("User-agent: *\nDisallow: private"))
        self.assertIn("absolute_url_rule", self.codes("User-agent: *\nDisallow: https://example.com/x"))
        self.assertIn("relative_sitemap", self.codes("Sitemap: /sitemap.xml"))
        self.assertIn("misspelled", self.codes("User-agent: *\nDissalllow: /x"))
        self.assertIn("html_content", self.codes("<!DOCTYPE html><html><body>Not found</body></html>"))
        self.assertIn("no_colon", self.codes("this is not a rule"))

    def test_clean_file_has_no_findings(self):
        self.assertEqual(self.codes("\ufeffUser-agent: *\r\nDisallow: /cart/ # basket\r\n\r\nSitemap: https://example.com/s.xml\r\n"),
                         set())

    def test_size_limit(self):
        text = "User-agent: *\n" + "Disallow: /filler-path\n" * 30_000 + "Disallow: /late\n"
        robots = RobotsFile(text)
        self.assertEqual(robots.findings[0]["code"], "too_large")
        self.assertTrue(robots.check(HOST + "/late").allowed)

    def test_blocks_everything(self):
        self.assertTrue(RobotsFile("User-agent: *\nDisallow: /").blocks_everything())
        self.assertFalse(RobotsFile("User-agent: *\nDisallow: /\nUser-agent: Googlebot\nAllow: /").blocks_everything())


class AvailabilityTests(unittest.TestCase):
    def test_status_interpretation(self):
        expected = {200: "ok", 404: "absent", 403: "absent", 401: "absent", 429: "unreachable", 500: "unreachable", 503: "unreachable",
                    None: "unreachable"}
        for status, availability in expected.items():
            self.assertEqual(interpret_status(status)[0], availability, status)

    def test_loading(self):
        client = HttpClient(delay=0, retries=0, allow_private=True, timeout=5)
        with support.FixtureSite({"/robots.txt": (200, {}, b"User-agent: *\nDisallow: /x")}) as site:
            state = load_robots(client, site.url("/some/page"))
            self.assertEqual(state.availability, "ok")
            self.assertFalse(state.check(site.url("/x")).allowed)
        with support.FixtureSite({"/robots.txt": (503, {}, b"")}) as site:
            state = load_robots(client, site.base)
            self.assertEqual(state.availability, "unreachable")
            self.assertFalse(state.check(site.url("/x")).allowed)
            self.assertEqual(state.check(site.url("/x")).explain(), "robots.txt unreachable")
        with support.FixtureSite({"/robots.txt": support.redirect("/robots.txt")}) as site:
            state = load_robots(client, site.base)
            self.assertEqual(state.availability, "absent")
            self.assertTrue(state.check(site.url("/x")).allowed)

    def test_crawler_matrix(self):
        client = HttpClient(delay=0, allow_private=True)
        text = b"User-agent: GPTBot\nDisallow: /\n\nUser-agent: *\nDisallow: /private/"
        with support.FixtureSite({"/robots.txt": (200, {}, text)}) as site:
            rows = {row["crawler"]: row for row in access_matrix(load_robots(client, site.base), [site.url("/"), site.url("/private/")])}
        self.assertEqual(rows["GPTBot"]["access"], "blocked")
        self.assertEqual(rows["Googlebot"]["access"], "partly blocked")
        self.assertEqual(rows["OAI-SearchBot"]["group_used"], "*")


if __name__ == "__main__":
    unittest.main()
