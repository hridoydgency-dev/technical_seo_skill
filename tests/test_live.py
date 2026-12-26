"""Opt-in checks against public services: python tests/run_tests.py live --live

They show that real certificates, DNS, vendor files and an unknown website work with the
toolkit. A failure can also mean that a service is down or changed, so they are not part of
the normal run.
"""
import json
import os
import tempfile
import unittest
from pathlib import Path

from support import cli_json, run_cli
from tseo.logs import RANGE_URLS, parse_ranges
from tseo.net import HttpClient
from tseo.robots import load_robots


@unittest.skipUnless(os.environ.get("TSEO_LIVE_TESTS") == "1", "needs the internet, run with --live")
class LiveTests(unittest.TestCase):
    def test_audit_of_a_public_site(self):
        with tempfile.TemporaryDirectory() as name:
            done = run_cli("run_audit.py", "--url", "https://example.com", "--out-dir", name, "--force")
            self.assertEqual(done.returncode, 0, done.stderr)
            findings = json.loads((Path(name) / "findings.json").read_text(encoding="utf-8"))
        self.assertEqual(findings["site"], "https://example.com/")
        self.assertGreaterEqual(findings["summary"]["html_pages"], 1)

    def test_markup_for_a_public_page(self):
        data = cli_json("structured-data/generate_jsonld.py", "--type", "Product", "--type", "BreadcrumbList", "--set", "price=51.77", "--set", "currency=GBP",
                                "--url", "https://books.toscrape.com/catalogue/a-light-in-the-attic_1000/index.html")
        self.assertEqual((data["rows"][0]["result"], data["rows"][0]["not_visible"]), ("ready", []))
        trail = next(node for node in data["rows"][0]["markup"]["@graph"] if node["@type"] == "BreadcrumbList")
        self.assertEqual([entry["name"] for entry in trail["itemListElement"]], ["Home", "Books", "Poetry", "A Light in the Attic"])

    def test_googlebot_verification_by_dns(self):
        agent = "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"
        rows = cli_json("logs/verify_bots.py", "--ip", "66.249.66.1", "--ip", "8.8.8.8", "--agent", agent, "--dns")["rows"]
        self.assertEqual([row["result"] for row in rows], ["verified", "spoofed"])

    def test_vendor_ip_ranges_can_be_read(self):
        client = HttpClient(delay=0)
        for vendor, urls in RANGE_URLS.items():
            for url in [urls] if isinstance(urls, str) else urls:
                with self.subTest(vendor=vendor, url=url):
                    result = client.fetch_follow(url)
                    self.assertEqual(result.status, 200, result.error)
                    self.assertTrue(parse_ranges(json.loads(result.body)))

    def test_real_robots_file(self):
        state = load_robots(HttpClient(delay=0), "https://www.google.com/")
        self.assertEqual(state.availability, "ok")
        self.assertFalse(state.check("https://www.google.com/search?q=x", "Googlebot").allowed)
        self.assertTrue(state.check("https://www.google.com/search/about", "Googlebot").allowed)


if __name__ == "__main__":
    unittest.main()
