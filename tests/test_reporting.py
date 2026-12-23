"""Findings files, the five reports, and the audit pipeline on the fixture site."""
import copy
import json
import tempfile
import unittest
from pathlib import Path

from support import FixtureSite, audit_site, codes, html, page
from tseo import reporting
from tseo.audit import importance_from_clicks, merge_issues, run_audit
from tseo.common import InputError
from tseo.crawler import CrawlConfig
from tseo.issues import make_issue, rank
from tseo.net import HttpClient

SITE = "https://example.com"


def issue(code, count=3, **options):
    urls = [f"{SITE}/{code}-{number}" for number in range(count)]
    return make_issue(code, urls, total=100, evidence=[{"url": url, "observed": "seen", "expected": "wanted"} for url in urls], **options)


def findings(*issues, **extra):
    return reporting.build_findings(SITE + "/", "full", rank(issues), **extra)


class ValidationTests(unittest.TestCase):
    def problems(self, **changes):
        data = findings(issue("server_error"))
        data["issues"][0].update(changes)
        return reporting.validate_findings(data)

    def test_claims_need_evidence(self):
        self.assertEqual(self.problems(), [])
        self.assertIn("verified needs at least one evidence entry", self.problems(evidence=[])[0])
        self.assertIn("'observed'", self.problems(evidence=[{"url": SITE}])[0])
        self.assertEqual(self.problems(evidence=[], evidence_class="potential"), [])
        self.assertIn("unknown evidence_class", self.problems(evidence_class="certain")[0])

    def test_confirmed_causes_say_how(self):
        self.assertIn("confirmed_by", self.problems(root_cause={"status": "confirmed", "text": "PHP workers exhausted"})[0])
        self.assertEqual(self.problems(root_cause={"status": "confirmed", "text": "PHP workers exhausted", "confirmed_by": "error log at 10:02"}), [])
        self.assertIn("hypothesis or confirmed", self.problems(root_cause={"status": "sure"})[0])

    def test_structure(self):
        self.assertEqual(reporting.validate_findings([]), ["the file must be a JSON object with an 'issues' list"])
        doubled = findings(issue("server_error"), issue("soft_404"))
        doubled["issues"][1]["id"] = doubled["issues"][0]["id"]
        self.assertIn("duplicate issue id", reporting.validate_findings(doubled)[0])


class FileTests(unittest.TestCase):
    def load(self, data):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "findings.json"
            path.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")
            return reporting.load_findings(str(path))

    def test_hand_written_findings_are_scored(self):
        data = self.load({"site": SITE, "generated_at": "2026-12-01", "issues": [
            {"title": "Checkout pages are indexable", "evidence_class": "verified", "recommendation": "Add noindex.", "evidence": [{"url": SITE, "observed": "no robots meta"}],
             "factors": {"search_impact": 2, "crawl_index": 2, "severity": 2}, "affected_urls": [SITE]}]})
        self.assertIn(data["issues"][0]["priority"], ("low", "medium"))
        self.assertEqual((data["issues"][0]["id"], data["issues"][0]["code"]), ("TSA-001", "checkout_pages_are_indexable"))

    def test_script_output_becomes_a_findings_file(self):
        data = self.load({"tool": "psi_report", "generated_at": "2026-12-01", "inputs": {}, "issues": rank([issue("cwv_poor")]), "rows": []})
        self.assertEqual((data["site"], data["data_sources"][0]["name"]), (SITE + "/", "Field performance data"))

    def test_bad_files(self):
        for data in ("{", {"site": SITE, "generated_at": "x", "issues": [{"title": "No evidence", "evidence_class": "verified", "recommendation": "y"}]}, {"issues": []}):
            with self.subTest(data=data), self.assertRaises(InputError):
                self.load(data)

    def test_combining_keeps_ids_and_marks_supplied_sources(self):
        first = findings(issue("server_error"), data_sources=[{"name": "Search Console", "status": "not supplied", "detail": "needed"}])
        second = findings(issue("server_error"), issue("gsc_eligible_not_indexed"), data_sources=[{"name": "Search Console", "status": "used", "detail": "export"}])
        joined = reporting.combine_findings([first, second], rank(merge_issues(first["issues"] + second["issues"])))
        self.assertEqual({item["code"]: item["id"] for item in joined["issues"]}, {"server_error": "TSA-001", "gsc_eligible_not_indexed": "TSA-002"})
        self.assertEqual(joined["data_sources"], [{"name": "Search Console", "status": "used", "detail": "export"}])


class UpdateTests(unittest.TestCase):
    """What an investigation found is written back into the issues."""

    def setUp(self):
        self.issues = rank([
            make_issue("canonical_many_to_one", ["https://e.test/a"], evidence=[{"url": "https://e.test/a", "observed": "/", "expected": "/a"}]),
            make_issue("content_thin", ["https://e.test/b"], evidence_class="potential", evidence=[{"url": "https://e.test/b", "observed": "20 words"}])])
        self.ids = {"TSA-001": "canonical_many_to_one", "TSA-002": "content_thin"}

    def apply(self, updates):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "causes.json"
            path.write_text(json.dumps(updates), encoding="utf-8")
            return {issue["code"]: issue for issue in reporting.apply_updates(self.issues, str(path), self.ids)}

    def test_confirmed_cause_reaches_the_reports(self):
        cause = {"status": "confirmed", "text": "header.php prints home_url().", "confirmed_by": "Correct output on staging after the change."}
        issues = self.apply({"TSA-001": {"root_cause": cause, "component": "header.php", "owner": "Web team"}})
        self.assertIn("candidates", issues["canonical_many_to_one"]["root_cause"])
        findings = reporting.build_findings("https://e.test/", "full", rank(issues.values()))
        self.assertIn("**Root cause (confirmed).** header.php prints home_url(). Confirmed by: Correct output", reporting.detailed(findings))
        self.assertIn("- **Component:** header.php", reporting.developer(findings))
        self.assertEqual(reporting.register_rows(findings["issues"])[0]["owner"], "Web team")

    def test_class_evidence_importance_and_status_can_change(self):
        issue = self.apply({"content_thin": {"evidence_class": "verified", "evidence": [{"url": "https://e.test/b", "observed": "same text as /c"}],
                                             "business_importance": 5, "status": "accepted"}})["content_thin"]
        self.assertEqual(issue["evidence"][0]["observed"], "same text as /c")
        self.assertEqual(rank([issue])[0]["business_importance"], 5)
        self.assertEqual(self.issues[1]["evidence_class"], "potential", "the input must not change")

    def test_wrong_updates_are_refused(self):
        for updates, message in (
                ({"TSA-009": {"status": "open"}}, "no issue 'TSA-009'"), ({"TSA-001": {"affected_count": 3}}, "cannot change affected_count"),
                ({"TSA-001": {"status": "done"}}, "status must be one of"), ({"TSA-001": {"business_importance": 9}}, "must be one of 1"),
                ({"TSA-001": {"root_cause": "the theme"}}, "must be an object"), ({"TSA-001": {"root_cause": {"status": "confirmed", "text": "x"}}}, "confirmed_by"),
                ({"TSA-001": {"evidence_class": "certain"}}, "unknown evidence_class"), (["TSA-001"], "must map")):
            with self.assertRaisesRegex(InputError, message):
                self.apply(updates)


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.data = findings(issue("server_error", 60), issue("description_missing"), issue("cwv_no_field_data", evidence_class="unknown"),
                             issue("noindex_present"), summary={"urls_crawled": 100, "html_pages": 80, "indexable_pages": 60, "states": {"indexable": 60, "noindex": 20}},
                             data_sources=[{"name": "Search Console", "status": "not supplied", "detail": "needed for indexing status"}], limitations=["The crawl reads raw HTML."],
                             errors=[{"subject": SITE + "/x", "message": "timeout"}])

    def assertHas(self, text, *parts):
        for part in parts:
            self.assertIn(part, text)

    def test_executive(self):
        text = reporting.executive(self.data)
        self.assertHas(text, "## Overall findings", "60 of 80 pages", "## Top problems", "## What this means for the business", "## Critical recommendations", "## Implementation roadmap",
                       "## Questions this data cannot answer", "does not forecast traffic or rankings", "Not supplied: Search Console")

    def test_detailed_separates_facts_from_hypotheses(self):
        text = reporting.detailed(self.data)
        self.assertHas(text, "Verified issue", "Possible root causes (hypotheses to test)", "assumed, because no importance was supplied for them", "Could not be checked", "**Validation.**", "Needs data")
        confirmed = copy.deepcopy(self.data)
        confirmed["issues"][0]["root_cause"] = {"status": "confirmed", "text": "A plugin crashes.", "confirmed_by": "error log"}
        self.assertHas(reporting.detailed(confirmed), "**Root cause (confirmed).** A plugin crashes. Confirmed by: error log")

    def test_developer(self):
        text = reporting.developer(self.data, "high")
        self.assertHas(text, "**Requirement.**", "**Component:** Application or web server", "Current behaviour (observed):** seen", "Expected behaviour:** wanted", "**Acceptance criteria.**",
                       "**Test procedure.**", "**Rollback.**", "deploy only after approval")
        self.assertNotIn("descriptions", text.split("## TSA", 1)[1])

    def test_validation(self):
        after = findings(issue("server_error", 5), issue("soft_404"), summary={"urls_crawled": 40})
        text = reporting.validation(self.data, after, [{"url": SITE, "field": "title", "before": "a", "after": None, "change": "regression"}])
        self.assertHas(text, "Partly resolved", "Passed", "New issue", "Compare with care", "## Changed fields", "does not mean Google has processed the change")

    def test_an_issue_nobody_looked_for_again_has_not_passed(self):
        before = findings(issue("title_missing", 2), issue("server_error", 2), issue("soft_404", 2), issue("cwv_poor"), issue("host_not_consolidated", 1))
        after = findings()
        text = reporting.validation(before, after, visited={f"{SITE}/title_missing-0", f"{SITE}/title_missing-1", f"{SITE}/server_error-0"})
        titles = {item["code"]: item["title"] for item in before["issues"]}
        for code, result in (("title_missing", "Passed"), ("server_error", "Passed where checked"), ("soft_404", "Not seen again"), ("cwv_poor", "Not checked again"), ("host_not_consolidated", "Passed")):
            self.assertIn(f"### {titles[code]}: {result}\n", text)
        self.assertHas(text, f"1 of 2 URL(s) were not visited this time, for example {SITE}/server_error-1", "no data from this source: Field performance data")
        self.assertIn("unknown whether the formerly affected URLs were visited", reporting.validation(before, after))
        monthly = reporting.monthly(before, after)
        self.assertHas(monthly, "## Not checked again", titles["cwv_poor"])
        self.assertNotIn(titles["cwv_poor"], monthly.split("## Resolved issues")[1].split("##")[0])

    def test_monthly(self):
        after = findings(issue("server_error", 70), issue("regression_schema"), summary={"urls_crawled": 101, "indexable_pages": 58, "states": {"indexable": 58}})
        text = reporting.monthly(self.data, after, [{"page": "/", "LCP": "2.1 s"}])
        self.assertHas(text, "## New issues", "## Resolved issues", "## Issues that grew", "## Regressions", "## Crawl and indexability trend", "| Indexable pages | 60 | 58 |", "2.1 s", "## Next actions")
        self.assertHas(reporting.monthly(self.data, after), "No performance data was supplied", "1. Find out for each regression", ", new or grown): ")
        self.assertIn("Not checked: this needs a crawl comparison", reporting.monthly(self.data, findings()))
        lost = [{"url": f"{SITE}/{number}", "field": "state", "before": "indexable", "after": "noindex", "change": "regression"} for number in range(21)]
        self.assertHas(reporting.monthly(self.data, findings(), changes=lost), f"| {SITE}/0 | state | indexable | noindex |", "_20 of 21.")
        self.assertIn("## Regressions\n\nNone found.", reporting.monthly(self.data, findings(), changes=[]))

    def test_fixed_urls_and_newly_affected_urls_are_told_apart(self):
        before = findings(issue("title_missing", 2), issue("description_missing", 2, evidence_class="recommendation"))
        before["issues"][1]["status"] = "accepted"
        after = copy.deepcopy(before)
        after["issues"][0].update(affected_urls=[SITE + "/other"], affected_count=1)
        text = reporting.validation(before, after, visited={f"{SITE}/title_missing-0", SITE + "/other"})
        self.assertHas(text, "Original URLs fixed, others affected", f"**Newly affected:** {SITE}/other", "Of the URLs no longer listed: 1 of 2 URL(s) were not visited", "Accepted earlier")
        self.assertHas(reporting.monthly(before, after), "## Issues that grew or reached other pages", "| 2 | 1 | 1 |")

    def test_taking_a_page_out_of_the_index_is_no_repair(self):
        before = findings(issue("orphan_candidate", 1), issue("title_missing", 2), issue("server_error", 1))
        hidden = make_issue("noindex_present", [f"{SITE}/{name}-0" for name in ("orphan_candidate", "title_missing", "server_error")], evidence=[{"url": SITE, "observed": "noindex"}])
        after = findings(hidden)
        titles = {item["code"]: item["title"] for item in before["issues"]}
        text = reporting.validation(before, after)
        for code, result in (("orphan_candidate", "Pages now excluded from search"), ("title_missing", "Passed where checked"), ("server_error", "Passed")):
            self.assertIn(f"### {titles[code]}: {result}\n", text)
        self.assertIn("it is hidden, not fixed", text)
        monthly = reporting.monthly(before, after)
        self.assertIn(titles["orphan_candidate"], monthly.split("## Not checked again")[1])
        self.assertNotIn(titles["orphan_candidate"], monthly.split("## Resolved issues")[1].split("##")[0])

    def test_two_hosts_are_compared_by_path(self):
        before = findings(issue("title_missing", 2))
        after = json.loads(json.dumps(before).replace(SITE, "https://www.new.example"))
        self.assertHas(reporting.validation(before, after), "Not resolved", "**Remaining:** https://www.new.example/title_missing-0")
        after["issues"] = []
        self.assertIn(": Passed\n", reporting.validation(before, after, visited={"https://www.new.example/title_missing-0", "https://www.new.example/title_missing-1"}))

    def test_resolved_and_accepted_issues_are_left_out(self):
        for item in self.data["issues"]:
            item["status"] = "accepted"
        self.assertHas(reporting.executive(self.data), "0 open issue types", "No open issues in the checked area.")
        self.assertIn("No open issues at this priority level.", reporting.developer(self.data))

    def test_register(self):
        rows = reporting.register_rows(self.data["issues"])
        self.assertEqual((len(rows), rows[0]["id"], rows[0]["status"], rows[0]["evidence_class"]), (4, "TSA-001", "open", "Verified issue"))

    def test_page_content_cannot_inject_markup(self):
        data = findings(make_issue("server_error", [SITE], evidence=[{"url": SITE, "observed": "<img src=x onerror=alert(1)> | cell"}]))
        self.assertNotIn("<img", reporting.detailed(data))


class PipelineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with FixtureSite() as site:
            site.routes.update(audit_site(site.base))
            cls.base = site.base
            cls.result = run_audit(HttpClient(delay=0, retries=0, allow_private=True), site.base, CrawlConfig(), importance={site.url("/products/"): 5})

    def test_every_planted_fault_is_found(self):
        found = codes(self.result.findings["issues"])
        planted = {
            "server_error", "broken_internal_link", "redirect_loop", "redirect_chain", "redirect_to_error", "link_to_redirect", "noindex_present", "soft_404", "content_requires_js",
            "robots_blocked_linked", "canonical_multiple", "canonical_chain", "canonical_loop", "canonical_to_error", "canonical_to_redirect", "canonical_to_noindex", "canonical_outside_head",
            "title_missing", "title_duplicate", "title_multiple", "description_missing", "description_duplicate", "h1_missing", "content_duplicate", "image_alt_missing", "schema_invalid_json",
            "hreflang_no_return", "hreflang_invalid_code", "sitemap_non_200", "sitemap_not_indexable", "sitemap_missing_pages", "orphan_candidate", "internal_tracking_links"}
        self.assertEqual(sorted(planted - found), [])

    def test_the_file_is_valid_and_says_what_is_missing(self):
        data = self.result.findings
        self.assertEqual(reporting.validate_findings(json.loads(json.dumps(data, default=str))), [])
        self.assertEqual([item["name"] for item in data["data_sources"] if item["status"] == "not supplied"], ["Search Console", "Field performance data", "Access logs"])
        self.assertEqual((data["summary"]["urls_crawled"], data["summary"]["html_pages"], data["summary"]["indexable_pages"]), (50, 37, 26))

    def test_order_follows_priority(self):
        priorities = [("critical", "high", "medium", "low", "needs_data").index(item["priority"]) for item in self.result.findings["issues"]]
        self.assertEqual(priorities, sorted(priorities))

    def test_inventory(self):
        rows = {row["url"].replace(self.base, ""): row for row in self.result.inventory}
        self.assertEqual((rows["/products/"]["importance"], rows["/"]["importance"], rows["/about"]["importance"]), (5, 5, 2))
        self.assertEqual((rows["/orphan-page"]["in_sitemap"], rows["/deep/3"]["depth"]), (True, 3))

    def test_a_clean_site_stays_clean(self):
        with FixtureSite() as site:
            for path, title in (("/", "Home"), ("/about", "About")):
                text = " ".join(f"{title} sentence {number} says something of its own." for number in range(20))
                site.routes[path] = html(page(title, canonical=site.url(path), text=text, body='<a href="/">Home page</a> <a href="/about">About page</a>'))
            site.routes["/robots.txt"] = (200, {"Content-Type": "text/plain"}, f"User-agent: *\nDisallow:\n\nSitemap: {site.base}/sitemap.xml\n".encode())
            entries = "".join(f"<url><loc>{site.url(path)}</loc></url>" for path in ("/", "/about"))
            site.routes["/sitemap.xml"] = (200, {"Content-Type": "application/xml"}, f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{entries}</urlset>'.encode())
            result = run_audit(HttpClient(delay=0, retries=0, allow_private=True), site.base, CrawlConfig())
        self.assertEqual(codes(result.findings["issues"]), set())

    def test_broken_robots_txt_comes_first(self):
        with FixtureSite({"/": html(page("Home", description=None)), "/robots.txt": html("", 503)}) as site:
            result = run_audit(HttpClient(delay=0, retries=0, allow_private=True), site.base, CrawlConfig())
        first = result.findings["issues"][0]
        self.assertEqual((first["code"], first["priority"]), ("robots_unreachable", "critical"))


class HelperTests(unittest.TestCase):
    def test_importance_from_clicks(self):
        clicks = {"a": 50, "b": 30, "c": 15, "d": 5, "e": 0}
        self.assertEqual(importance_from_clicks({url: {"clicks": count} for url, count in clicks.items()}), {"a": 5, "b": 4, "c": 3, "d": 3, "e": 2})
        self.assertEqual(importance_from_clicks({"a": {"clicks": 0}}), {})

    def test_a_short_hand_written_issue_can_be_merged(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "manual.json"
            path.write_text(json.dumps({"site": "https://e.test/", "generated_at": "2026-12-01", "issues": [
                {"code": "content_thin", "title": "Thin pages", "evidence_class": "potential", "recommendation": "Merge them."}]}), encoding="utf-8")
            manual = reporting.load_findings(str(path))["issues"]
        merged = merge_issues([*manual, make_issue("content_thin", ["https://e.test/b"], total=4), *manual])
        self.assertEqual((len(merged), merged[0]["affected_count"]), (1, 1))

    def test_merging_counts_each_url_once(self):
        first, second = issue("server_error", 3), issue("server_error", 5)
        merged = merge_issues([first, second])
        self.assertEqual((len(merged), merged[0]["affected_count"], len(merged[0]["evidence"])), (1, 5, 5))


if __name__ == "__main__":
    unittest.main()
