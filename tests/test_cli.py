"""Every script, started as a user starts it: results on a site with known faults, and output files."""
import contextlib
import csv
import importlib.util
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from support import ALL_SCRIPTS, ROOT, SCRIPTS, FixtureSite, audit_site, in_parallel, run_cli
from tseo.common import InputError, ToolError

DATA = ROOT / "examples" / "data"
SHOP = "https://shop.example.com"
NET = ["--allow-private", "--delay", "0"]
PHONE = "Mozilla/5.0 (Linux; Android 6.0.1; Nexus 5X) Mobile Safari/537.36 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"
# API scripts need a token or a key. ApiScriptTests runs them with a stubbed network.
API_SCRIPTS = {"gsc/inspect_urls.py", "gsc/fetch_search_analytics.py"}


def jobs_for(base, folder):
    """One or more realistic calls per script."""
    crawl = str(folder / "crawl")
    ranges = f"google={DATA / 'googlebot-ranges.json'}"
    return {
        "extract_sitemap": ("sitemap/extract_sitemap.py", ["--site", base, *NET]),
        "validate_sitemap": ("sitemap/validate_sitemap.py", ["--site", base, "--check-urls", *NET]),
        "compare_sitemap_crawl": ("sitemap/compare_sitemap_crawl.py", ["--crawl", crawl, *NET]),
        "parse_robots": ("robots/parse_robots.py", ["--site", base, "--test", f"{base}/private/x", "--test", f"{base}/products/", "--proposed", str(folder / "robots.txt"), *NET]),
        "check_status": ("redirects/check_status.py", ["--url", f"{base}/about", "--url", f"{base}/old-page", "--url", f"{base}/gone", *NET]),
        "trace_redirects": ("redirects/trace_redirects.py", ["--url", f"{base}/chain-1", "--url", f"{base}/loop-1", "--compare-agents", "browser-mobile", *NET]),
        "check_host_variants": ("redirects/check_host_variants.py", ["--site", base, "--sample", f"{base}/products/", *NET]),
        "validate_redirect_map": ("redirects/validate_redirect_map.py", ["--map", str(folder / "map.csv"), *NET]),
        "validate_redirect_map_offline": ("redirects/validate_redirect_map.py", ["--map", str(DATA / "redirect-map.csv"), "--offline"]),
        "extract_canonicals": ("canonical/extract_canonicals.py", ["--crawl", crawl]),
        "check_canonicals": ("canonical/check_canonicals.py", ["--crawl", crawl]),
        "check_canonicals_live": ("canonical/check_canonicals.py", ["--url", f"{base}/chain-canonical-a", "--fetch-targets", "5", *NET]),
        "extract_metadata": ("metadata/extract_metadata.py", ["--crawl", crawl, "--fields", "title,h1"]),
        "find_duplicates": ("metadata/find_duplicates.py", ["--crawl", crawl]),
        "find_missing": ("metadata/find_missing.py", ["--crawl", crawl]),
        "check_image_alt": ("metadata/check_image_alt.py", ["--crawl", crawl]),
        "extract_links": ("links/extract_links.py", ["--crawl", crawl, "--summary"]),
        "find_broken_links": ("links/find_broken_links.py", ["--url", base, "--check-missing", "60", *NET]),
        "find_orphans": ("links/find_orphans.py", ["--crawl", crawl, "--site", base, "--known", f"gsc={folder / 'performance.csv'}", "--landing-pages", str(folder / "ga4.csv"), *NET]),
        "extract_jsonld": ("structured-data/extract_jsonld.py", ["--crawl", crawl]),
        "generate_jsonld": ("structured-data/generate_jsonld.py", ["--data", str(DATA / "schema-product.json")]),
        "validate_structured_data": ("structured-data/validate_structured_data.py", ["--html", str(DATA / "product.html"), "--base-url", f"{SHOP}/boots/trail-boot"]),
        "check_hreflang": ("hreflang/check_hreflang.py", ["--url", f"{base}/en/", "--fetch-targets", "5", *NET]),
        "normalize_urls": ("urls/normalize_urls.py", ["--url", "HTTPS://Example.com:443/a/../b?utm_source=x#top", "--url", "https://example.com/B/", "--url", "nonsense", "--drop-tracking"]),
        "detect_parameters": ("urls/detect_parameters.py", ["--crawl", crawl]),
        "classify_indexability": ("indexability/classify_indexability.py", ["--crawl", crawl]),
        "compare_rendered": ("rendering/compare_rendered.py", ["--raw-file", str(DATA / "app-raw.html"), "--rendered-file", str(DATA / "app-rendered.html"), "--base-url", f"{SHOP}/boots/trail-boot"]),
        "compare_user_agents": ("rendering/compare_user_agents.py", ["--url", f"{base}/about", *NET]),
        "psi_report": ("performance/psi_report.py", ["--input", str(DATA / "psi-response.json")]),
        "crux_report": ("performance/crux_report.py", ["--input", str(DATA / "crux-response.json")]),
        "analyze_logs": ("logs/analyze_logs.py", [str(DATA / "access.*og"), "--site", SHOP, "--ranges", ranges, "--urls", str(DATA / "urls.txt")]),
        "verify_bots": ("logs/verify_bots.py", ["--ip", "66.249.66.1", "--ip", "203.0.113.5", "--agent", PHONE, "--ranges", ranges]),
        "compare_crawl_gsc": ("gsc/compare_crawl_gsc.py", ["--crawl", crawl, "--indexed", str(folder / "indexed.csv"), "--not-indexed", f"Crawled - currently not indexed={folder / 'crawled.csv'}",
                                                           "--performance", str(folder / "performance.csv"), "--landing-pages", str(folder / "ga4.csv")]),
        "compare_crawls": ("reporting/compare_crawls.py", ["--before", crawl, "--after", crawl]),
    }


class ScriptResultTests(unittest.TestCase):
    """Run every script once and compare its output with the faults planted in the fixture site."""

    @classmethod
    def setUpClass(cls):
        cls.site = FixtureSite()
        cls.site.__enter__()
        cls.addClassCleanup(cls.site.__exit__)
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.folder, cls.base = Path(folder.name), cls.site.base
        base = cls.base
        cls.site.routes.update(audit_site(base))
        files = {
            "robots.txt": "User-agent: *\nDisallow: /products/\n", "map.csv": f"old_url,new_url\n{base}/old-page,{base}/about\n{base}/chain-1,{base}/about\n{base}/gone,\n{base}/loop-1,{base}/about\n",
            "performance.csv": f"Top pages,Clicks,Impressions\n{base}/about,120,4000\n{base}/noindex-page,40,900\n{base}/not-crawled,9,100\n",
            "indexed.csv": f"URL,Last crawled\n{base}/about,2026-12-01\n{base}/canonicalized,2026-11-01\n", "crawled.csv": f"URL,Last crawled\n{base}/dup-a,2026-12-01\n",
            "ga4.csv": "# Landing page\nLanding page,Sessions\n/about,300\n/orphan-page,50\n(not set),4\n"}
        for name, text in files.items():
            (cls.folder / name).write_text(text, encoding="utf-8")
        cls.crawl = run_cli("crawler/crawl_site.py", "--url", base, "--out-dir", str(cls.folder / "crawl"), *NET, "--format", "json")
        cls.jobs = jobs_for(base, cls.folder)
        cls.done = in_parallel({name: (script, [*args, "--format", "json"]) for name, (script, args) in cls.jobs.items()})

    def report(self, name):
        done = self.crawl if name == "crawl_site" else self.done[name]
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def assertSummary(self, name, **expected):
        summary = self.report(name)["summary"]
        self.assertEqual({key: summary.get(key) for key in expected}, expected)

    def paths(self, rows, column="url"):
        return sorted(row[column].replace(self.base, "") for row in rows)

    def test_every_script_is_covered(self):
        covered = {script for script, _ in self.jobs.values()} | API_SCRIPTS | {"crawler/crawl_site.py", "run_audit.py", "reporting/generate_report.py", "reporting/score_issues.py"}
        self.assertEqual(sorted(set(ALL_SCRIPTS) - covered), [])

    def test_reports_share_one_shape(self):
        for name in self.jobs:
            report = self.report(name)
            with self.subTest(name=name):
                self.assertEqual(list(report), ["tool", "version", "generated_at", "inputs", "summary", "issues", "rows", "errors", "limitations"])
                self.assertTrue(all(issue["priority"] and issue["evidence_class"] for issue in report["issues"]))

    def test_crawl(self):
        self.assertSummary("crawl_site", urls=48, complete=True, html_pages=35, indexable_pages=24, state_redirect=7, state_noindex=2, state_blocked_by_robots=2, state_server_error=1)

    def test_sitemaps(self):
        self.assertSummary("extract_sitemap", sitemap_files=3, urls=10)
        self.assertSummary("validate_sitemap", urls_checked=10, urls_ok=5)
        rows = {row["url"].replace(self.base, ""): row["finding"] for row in self.report("compare_sitemap_crawl")["rows"]}
        self.assertEqual((rows["/old-page"], rows["/noindex-page"]), ("does not return 200 (redirect)", "not indexable (noindex)"))

    def test_robots(self):
        report = self.report("parse_robots")
        self.assertEqual([(row["url"].replace(self.base, ""), row["access"], row["change"]) for row in report["rows"]],
                         [("/products/", "allowed", "NEWLY BLOCKED"), ("/private/x", "blocked", "newly allowed")])
        self.assertEqual(report["summary"]["access_changes"], 2)

    def test_redirects(self):
        self.assertEqual([row["status"] for row in self.report("check_status")["rows"]], [200, 301, 410])
        self.assertEqual([(row["verdict"], row["hops"], row["differs"]) for row in self.report("trace_redirects")["rows"]], [("chain", 3, False), ("loop", 2, False)])
        self.assertSummary("check_host_variants", failed=0)
        self.assertSummary("validate_redirect_map", entries=4, ok=2, chain=1, loop=1)
        self.assertSummary("validate_redirect_map_offline", entries=8, problem=4)

    def test_canonicals(self):
        self.assertSummary("extract_canonicals", missing=20)
        found = {issue["code"] for issue in self.report("check_canonicals")["issues"]}
        self.assertTrue({"canonical_loop", "canonical_chain", "canonical_to_error", "canonical_to_redirect", "canonical_to_noindex", "canonical_multiple", "canonical_outside_head"} <= found, found)
        self.assertSummary("check_canonicals_live", pages=1, targets_not_checked=0)

    def test_metadata(self):
        self.assertSummary("find_duplicates", title_groups=2, description_groups=2, h1_groups=2, content_groups=2)
        self.assertSummary("find_missing", title_missing=1, description_missing=2, h1_missing=2, title_multiple=1, lang_missing=1, viewport_missing=2)
        self.assertSummary("check_image_alt", images=4)
        self.assertSummary("extract_metadata", pages=35)

    def test_links(self):
        self.assertEqual(self.report("extract_links")["rows"][0]["link_score"], 100.0)
        self.assertSummary("find_broken_links", broken_internal=6)
        rows = {row["url"].replace(self.base, ""): row["known_from"] for row in self.report("find_orphans")["rows"]}
        self.assertEqual(rows, {"/not-crawled": ["gsc"], "/orphan-page": ["analytics", "sitemap"]})

    def test_structured_data(self):
        report = self.report("extract_jsonld")
        self.assertEqual([row["type"] for row in report["rows"]], ["Organization", "Product"])
        self.assertIn("trailing comma", report["errors"][0]["message"])
        self.assertSummary("validate_structured_data", objects=2, **{"invalid values": 2})
        self.assertSummary("generate_jsonld", pages=1, ready=1)
        self.assertEqual(self.report("generate_jsonld")["rows"][0]["markup"]["offers"]["priceCurrency"], "EUR")

    def test_hreflang(self):
        self.assertEqual({issue["code"] for issue in self.report("check_hreflang")["issues"]}, {"hreflang_invalid_code", "hreflang_no_return", "hreflang_no_x_default"})

    def test_urls_and_indexability(self):
        report = self.report("normalize_urls")
        self.assertEqual([row["normalized"] for row in report["rows"]], ["https://example.com/b", "https://example.com/B/"])
        self.assertEqual((report["errors"][0]["subject"], report["summary"]["invalid"]), ("nonsense", 1))
        self.assertIn("sort", {row["category"] for row in self.report("detect_parameters")["rows"]})
        self.assertSummary("classify_indexability", urls=48, indexable=24, canonicalized=9)

    def test_rendering(self):
        self.assertSummary("compare_rendered", pages_compared=1, elements_that_differ=6)
        self.assertSummary("compare_user_agents", user_agents=4, different=0)

    def test_performance(self):
        self.assertSummary("psi_report", tests=1, failed=1)
        self.assertEqual(self.report("crux_report")["rows"][0]["LCP"], "2.9 s (needs improvement)")

    def test_logs(self):
        self.assertSummary("analyze_logs", requests=175, googlebot_requests=141, googlebot_verified=141)
        self.assertEqual([row["result"] for row in self.report("verify_bots")["rows"]], ["verified", "spoofed"])

    def test_search_console_comparison(self):
        rows = {row["url"].replace(self.base, ""): row["finding"] for row in self.report("compare_crawl_gsc")["rows"] if row["finding"]}
        self.assertEqual(rows["/noindex-page"], "earns clicks but cannot stay indexed")
        self.assertEqual(rows["/dup-a"], "technically eligible, not indexed")
        self.assertEqual(rows["/not-crawled"], "in search, not found by the crawl")

    def test_a_crawl_compared_with_itself(self):
        self.assertSummary("compare_crawls", regressions=0, improvements=0, new_urls=0)


class OutputFileTests(unittest.TestCase):
    def test_formats_and_log_file(self):
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            source = ["--html", str(DATA / "product.html"), "--base-url", f"{SHOP}/boots/trail-boot"]
            for suffix in ("csv", "json", "md", "txt"):
                done = run_cli("metadata/extract_metadata.py", *source, "--out", str(folder / "deep" / f"out.{suffix}"), "--log-file", str(folder / "run.log"))
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertIn("Wrote 1 row(s)", done.stdout)
            with open(folder / "deep" / "out.csv", encoding="utf-8", newline="") as handle:
                self.assertEqual(next(csv.DictReader(handle))["title"], "Trail boot | Shop")
            self.assertEqual(json.loads((folder / "deep" / "out.json").read_text(encoding="utf-8"))["summary"]["pages"], 1)
            self.assertIn("### Rows", (folder / "deep" / "out.md").read_text(encoding="utf-8"))
            self.assertTrue((folder / "run.log").exists())


class ApiScriptTests(unittest.TestCase):
    """The API scripts with the network replaced, so arguments, paging and output are tested without credentials."""

    def start(self, script, *args, env=None, **stubs):
        spec = importlib.util.spec_from_file_location("script_under_test", SCRIPTS / script)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        output = io.StringIO()
        with contextlib.ExitStack() as stack:
            stack.enter_context(mock.patch.dict("os.environ", env or {}))
            for target, value in stubs.items():
                stack.enter_context(mock.patch(target.replace("__", "."), side_effect=value))
            stack.enter_context(contextlib.redirect_stdout(output))
            code = module.main([*args, "--format", "json"])
        return code, json.loads(output.getvalue())

    def test_inspect_urls(self):
        reply = json.loads((DATA / "url-inspection-response.json").read_text(encoding="utf-8"))
        code, report = self.start("gsc/inspect_urls.py", "--site", "sc-domain:example.com", "--url", f"{SHOP}/boots/?color=red", env={"GSC_ACCESS_TOKEN": "t"}, tseo__gsc__post_json=[reply])
        self.assertEqual((code, report["rows"][0]["google_canonical"], report["rows"][0]["user_canonical"]), (0, f"{SHOP}/boots/", f"{SHOP}/boots/?color=red"))

    def test_inspect_urls_refuses_foreign_urls(self):
        with self.assertRaisesRegex(InputError, "outside"):
            self.start("gsc/inspect_urls.py", "--site", "sc-domain:example.com", "--url", "https://other.example/", env={"GSC_ACCESS_TOKEN": "t"})

    def test_search_analytics_with_previous_period(self):
        replies = [{"rows": [{"keys": ["/a"], "clicks": 5, "impressions": 50, "ctr": 0.1, "position": 4.0}]}, {"rows": [{"keys": ["/a"], "clicks": 9, "impressions": 80, "ctr": 0.1, "position": 3.0}]}]
        code, report = self.start("gsc/fetch_search_analytics.py", "--site", "sc-domain:example.com", "--start", "2026-11-01", "--end", "2026-11-28", "--compare-previous",
                                  env={"GSC_ACCESS_TOKEN": "t"}, tseo__gsc__post_json=replies)
        self.assertEqual((code, report["rows"][0]["clicks_change"], report["summary"]["previous_period"]), (0, -4, "2026-10-04 to 2026-10-31"))

    def test_psi_continues_after_a_failed_page(self):
        reply = json.dumps(json.loads((DATA / "psi-response.json").read_text(encoding="utf-8"))).encode()
        answers = [OSError("connection reset"), contextlib.nullcontext(io.BytesIO(reply))]
        code, report = self.start("performance/psi_report.py", "--url", f"{SHOP}/", "--url", f"{SHOP}/boots/", urllib__request__urlopen=answers)
        self.assertEqual((code, len(report["rows"]), len(report["errors"])), (0, 1, 1))

    def test_psi_without_any_result_fails(self):
        with self.assertRaisesRegex(ToolError, "no result"):
            self.start("performance/psi_report.py", "--url", f"{SHOP}/", urllib__request__urlopen=OSError("offline"))

    def test_crux_without_data(self):
        from tseo.gsc import ApiError
        code, report = self.start("performance/crux_report.py", "--origin", SHOP, env={"CRUX_API_KEY": "k"}, tseo__performance__post_json=ApiError(404, "not found"))
        self.assertEqual((code, report["rows"][0]["core_web_vitals"], report["summary"]["without_data"]), (0, "no field data", 1))


if __name__ == "__main__":
    unittest.main()
