"""Exit codes of every script, and the whole route from the first audit to the validation report."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from support import ALL_SCRIPTS, ROOT, FixtureSite, audit_site, html, in_parallel, page, run_cli

DATA = ROOT / "examples" / "data"
SHOP = "https://shop.example.com"
NET = ["--allow-private", "--delay", "0"]


class ExitCodeTests(unittest.TestCase):
    def test_help_and_missing_arguments(self):
        helps = in_parallel({name: (name, ["--help"]) for name in ALL_SCRIPTS})
        bare = in_parallel({name: (name, []) for name in ALL_SCRIPTS})
        for name in ALL_SCRIPTS:
            with self.subTest(script=name):
                self.assertEqual(helps[name].returncode, 0)
                self.assertIn("examples:", helps[name].stdout)
                self.assertEqual(bare[name].returncode, 2)
                self.assertNotIn("Traceback", bare[name].stderr)
                self.assertIn("error:", bare[name].stderr)

    def test_threshold_and_failures(self):
        psi = str(DATA / "psi-response.json")
        jobs = {
            "threshold reached": ("performance/psi_report.py", ["--input", psi, "--fail-on", "medium"]), "threshold not reached": ("performance/psi_report.py", ["--input", psi, "--fail-on", "critical"]),
            "wrong file": ("performance/psi_report.py", ["--input", str(DATA / "urls.txt")]), "missing file": ("performance/psi_report.py", ["--input", "no-such-file.json"]),
            "two inputs": ("metadata/find_missing.py", ["--crawl", "x", "--url", SHOP]), "relative URL": ("redirects/check_status.py", ["--url", "/about"]),
            "no such host": ("metadata/extract_metadata.py", ["--url", "https://no-such-host.invalid/", "--retries", "0"]), "private address": ("metadata/extract_metadata.py", ["--url", "http://127.0.0.1:9/"]),
            "too parallel": ("redirects/check_status.py", ["--url", SHOP, "--concurrency", "99"]), "no token": ("gsc/inspect_urls.py", ["--site", "sc-domain:example.com", "--url", "https://example.com/"]),
            "wrong property": ("gsc/fetch_search_analytics.py", ["--site", "example.com"]), "no key": ("performance/crux_report.py", ["--origin", "https://example.com"])}
        with mock.patch.dict("os.environ", {"GSC_ACCESS_TOKEN": "", "CRUX_API_KEY": ""}):
            done = in_parallel(jobs)
        expected = {name: 2 for name in jobs} | {"threshold reached": 1, "threshold not reached": 0, "no such host": 3, "private address": 3}
        self.assertEqual({name: item.returncode for name, item in done.items()}, expected)
        self.assertIn("--allow-private", done["private address"].stderr)
        self.assertIn("GSC_ACCESS_TOKEN", done["no token"].stderr)
        self.assertFalse([name for name, item in done.items() if "Traceback" in item.stderr])


class AuditWorkflowTests(unittest.TestCase):
    """Audit, combine, report, change the site, audit again, validate: the whole route a consultant takes."""

    def test_from_audit_to_validation(self):
        with FixtureSite() as site, tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            site.routes.update(audit_site(site.base))
            first = run_cli("run_audit.py", "--url", site.base, "--out-dir", str(folder / "before"), *NET, "--fail-on", "high")
            self.assertEqual(first.returncode, 1, first.stderr)
            written = {path.relative_to(folder / "before").as_posix() for path in (folder / "before").rglob("*") if path.is_file()}
            self.assertTrue({"report.md", "executive-summary.md", "developer-tickets.md", "findings.json", "issues.csv", "inventory.csv", "pages.jsonl", "crawl.json", "tables/canonicals.csv"} <= written, written)
            again = run_cli("run_audit.py", "--url", site.base, "--out-dir", str(folder / "before"), *NET)
            self.assertEqual(again.returncode, 2, "results are not overwritten without --force")

            psi = run_cli("performance/psi_report.py", "--input", str(DATA / "psi-response.json"), "--out", str(folder / "psi.json"))
            self.assertEqual(psi.returncode, 0, psi.stderr)
            combined = run_cli("reporting/score_issues.py", "--findings", str(folder / "before" / "findings.json"), "--findings", str(folder / "psi.json"),
                               "--save", str(folder / "combined.json"), "--register", str(folder / "register.csv"))
            self.assertEqual(combined.returncode, 0, combined.stderr)
            data = json.loads((folder / "combined.json").read_text(encoding="utf-8"))
            self.assertIn("cwv_poor", {issue["code"] for issue in data["issues"]})
            self.assertIn({"name": "Field performance data", "status": "used"}, [{key: item[key] for key in ("name", "status")} for item in data["data_sources"]])

            # A release fixes one fault and introduces another.
            site.routes["/server-error"] = html(page("Works again"))
            site.routes["/about"] = html(page("About us", head='<meta name="robots" content="noindex">'))
            second = run_cli("run_audit.py", "--url", site.base, "--out-dir", str(folder / "after"), *NET)
            self.assertEqual(second.returncode, 0, second.stderr)
            changes = run_cli("reporting/compare_crawls.py", "--before", str(folder / "before"), "--after", str(folder / "after"), "--out", str(folder / "changes.csv"), "--fail-on", "medium")
            self.assertEqual(changes.returncode, 1, changes.stdout + changes.stderr)
            self.assertIn("/about", (folder / "changes.csv").read_text(encoding="utf-8"))

            findings, previous = str(folder / "after" / "findings.json"), str(folder / "before" / "findings.json")
            reports = in_parallel({
                "executive": ("reporting/generate_report.py", ["--type", "executive", "--findings", findings]), "detailed": ("reporting/generate_report.py", ["--type", "detailed", "--findings", findings]),
                "developer": ("reporting/generate_report.py", ["--type", "developer", "--findings", findings, "--min-priority", "high"]),
                "validation": ("reporting/generate_report.py", ["--type", "validation", "--findings", findings, "--previous", previous, "--changes", str(folder / "changes.csv")]),
                "monthly": ("reporting/generate_report.py", ["--type", "monthly", "--findings", findings, "--previous", previous]),
                "without previous": ("reporting/generate_report.py", ["--type", "monthly", "--findings", findings])})
            self.assertEqual({key: item.returncode for key, item in reports.items()}, {"executive": 0, "detailed": 0, "developer": 0, "validation": 0, "monthly": 0, "without previous": 2})
            self.assertIn("### URLs return server errors (5xx): Passed", reports["validation"].stdout)
            self.assertIn("## Resolved issues", reports["monthly"].stdout)

    def test_key_pages_can_guard_a_release(self):
        with FixtureSite({"/": html(page("Home")), "/shop": html(page("Shop"))}) as site:
            urls = ["--url", site.url("/"), "--url", site.url("/shop"), *NET, "--expect-indexable"]
            self.assertEqual(run_cli("indexability/classify_indexability.py", *urls).returncode, 0)
            site.routes["/shop"] = html(page("Shop"), X_Robots_Tag="noindex")
            done = run_cli("indexability/classify_indexability.py", *urls)
        self.assertEqual(done.returncode, 1)
        self.assertIn("1 of 2 URL(s) are not indexable", done.stderr)

    def test_robots_check_can_guard_a_release(self):
        with FixtureSite({"/": html(page("Home")), "/robots.txt": (200, {"Content-Type": "text/plain"}, b"User-agent: *\nDisallow: /cart")}) as site, tempfile.TemporaryDirectory() as name:
            proposed = Path(name) / "robots.txt"
            proposed.write_text("User-agent: *\nDisallow: /shop", encoding="utf-8")
            check = ["--site", site.base, "--test", site.url("/shop"), *NET, "--expect-allowed"]
            done = in_parallel({"now": ("robots/parse_robots.py", check), "planned": ("robots/parse_robots.py", [*check, "--proposed", str(proposed)]),
                                "blocked": ("robots/parse_robots.py", ["--test", site.url("/cart"), *check]), "nothing to test": ("robots/parse_robots.py", ["--site", site.base, *NET, "--expect-allowed"])})
        self.assertEqual({key: item.returncode for key, item in done.items()}, {"now": 0, "planned": 1, "blocked": 1, "nothing to test": 2})
        self.assertIn("1 of 2 test(s) are blocked", done["blocked"].stderr)

    def test_live_and_staging_crawls_can_be_compared(self):
        pages = {"/": html(page("Home", body='<a href="/shop">Shop</a>')), "/shop": html(page("Shop"))}
        with FixtureSite(dict(pages)) as live, FixtureSite({**pages, "/shop": html(page(None))}) as staging, tempfile.TemporaryDirectory() as name:
            crawls = in_parallel({key: ("crawler/crawl_site.py", ["--url", site.base, "--out-dir", str(Path(name) / key), *NET]) for key, site in (("live", live), ("staging", staging))})
            self.assertEqual([item.returncode for item in crawls.values()], [0, 0])
            done = run_cli("reporting/compare_crawls.py", "--before", str(Path(name) / "live"), "--after", str(Path(name) / "staging"), "--format", "json")
            data = json.loads(done.stdout)
            settings = json.loads((Path(name) / "live" / "crawl.json").read_text(encoding="utf-8"))["config"]
        self.assertEqual((data["summary"]["pairs_compared"], data["summary"]["regressions"]), (2, 1))
        self.assertEqual((data["rows"][0]["field"], data["rows"][0]["change"]), ("title", "regression"))
        self.assertTrue(any("paired by path" in note for note in data["limitations"]), data["limitations"])
        self.assertEqual((settings["max_per_pattern"], settings["include"], settings["exclude"]), (50, [], []))

    def test_hreflang_can_be_checked_from_the_sitemap_alone(self):
        with FixtureSite({"/en/": html(page("English")), "/de/": html(page("Deutsch"), 404)}) as site:
            pair = "".join(f'<xhtml:link rel="alternate" hreflang="{lang}" href="{site.url(path)}"/>' for lang, path in (("en", "/en/"), ("de", "/de/"), ("x-default", "/en/")))
            site.routes["/sitemap.xml"] = (200, {"Content-Type": "application/xml"}, (
                '<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">'
                + "".join(f"<url><loc>{site.url(path)}</loc>{pair}</url>" for path in ("/en/", "/de/")) + "</urlset>").encode())
            check = ["--sitemap", site.url("/sitemap.xml"), *NET, "--format", "json"]
            done = in_parallel({"annotations": ("hreflang/check_hreflang.py", check), "pages": ("hreflang/check_hreflang.py", [*check, "--fetch-targets", "10"])})
        annotations, pages = (json.loads(done[key].stdout) for key in ("annotations", "pages"))
        self.assertEqual((annotations["summary"]["annotations"], annotations["issues"]), (6, []))
        self.assertTrue(any("2 annotated page(s) are unknown" in note for note in annotations["limitations"]), annotations["limitations"])
        self.assertIn("hreflang_bad_target", {issue["code"] for issue in pages["issues"]})

    def test_important_pages_are_looked_up_in_the_logs(self):
        with tempfile.TemporaryDirectory() as name:
            pages = Path(name) / "key.csv"
            pages.write_text(f"url,importance\n{SHOP}/never-crawled/,5\n", encoding="utf-8")
            done = run_cli("logs/analyze_logs.py", str(DATA / "access.log"), "--site", SHOP, "--important", str(pages), "--ranges", f"google={DATA / 'googlebot-ranges.json'}", "--format", "json")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual([row["url"] for row in json.loads(done.stdout)["rows"]], [f"{SHOP}/never-crawled/"])

    def test_no_changes_still_give_a_readable_file(self):
        with FixtureSite({"/": html(page("Home"))}) as site, tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            self.assertEqual(run_cli("run_audit.py", "--url", site.base, "--out-dir", str(folder / "audit"), *NET).returncode, 0)
            same = ["--before", str(folder / "audit"), "--after", str(folder / "audit"), "--out", str(folder / "changes.csv")]
            self.assertEqual(run_cli("reporting/compare_crawls.py", *same).returncode, 0)
            findings = str(folder / "audit" / "findings.json")
            report = run_cli("reporting/generate_report.py", "--type", "validation", "--findings", findings, "--previous", findings, "--changes", str(folder / "changes.csv"))
            self.assertEqual((folder / "changes.csv").read_text(encoding="utf-8"), "url,field,before,after,change\n")
        self.assertEqual(report.returncode, 0, report.stderr)

    def test_crawler_export_can_replace_the_crawl(self):
        with tempfile.TemporaryDirectory() as name:
            export = Path(name) / "internal_all.csv"
            export.write_text("Address,Content Type,Status Code,Title 1,Meta Description 1,H1-1,Canonical Link Element 1,Meta Robots 1,Inlinks,Crawl Depth\n"
                              f"{SHOP}/,text/html; charset=UTF-8,200,Shop,About the shop,Shop,{SHOP}/,,12,0\n{SHOP}/a,text/html,200,Shop,,Shop,{SHOP}/a,noindex,3,1\n{SHOP}/b,text/html,404,,,,,,2,2\n", encoding="utf-8")
            done = run_cli("indexability/classify_indexability.py", "--crawl", str(export), "--format", "json")
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertEqual({row["url"].replace(SHOP, ""): row["state"] for row in json.loads(done.stdout)["rows"]}, {"/": "indexable", "/a": "noindex", "/b": "client_error"})


if __name__ == "__main__":
    unittest.main()
