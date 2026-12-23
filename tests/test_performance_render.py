"""PageSpeed Insights and CrUX parsing, raw versus rendered HTML, and responses per user agent."""
import io
import json
import unittest
import urllib.error
from unittest import mock

from support import ROOT, FixtureSite, codes, html, html_record, page, plain_record
from tseo import performance
from tseo.common import InputError, ToolError
from tseo.gsc import ApiError
from tseo.performance import assess, parse_crux, parse_crux_history, parse_psi, performance_issues, rate, show
from tseo.render import compare_agents, compare_dom, find_browser, render

DATA = ROOT / "examples" / "data"
URL = "https://shop.example.com/boots/trail-boot"

try:
    BROWSER = find_browser()
except InputError:
    BROWSER = None


def sample(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


class ThresholdTests(unittest.TestCase):
    def test_boundaries(self):
        self.assertEqual([rate(value, 2500, 4000) for value in (2500, 2501, 4000, 4001, None)], ["good", "needs improvement", "needs improvement", "poor", None])

    def test_assessment_rule(self):
        good = {"LCP": "good", "INP": "good", "CLS": "good"}
        self.assertEqual(assess(good), "passed")
        self.assertEqual(assess({**good, "INP": None}), "passed", "INP may be missing")
        self.assertEqual(assess({**good, "CLS": None}), "cannot be assessed")
        self.assertEqual(assess({**good, "LCP": "needs improvement"}), "failed")
        self.assertEqual(assess({}), "cannot be assessed")

    def test_display(self):
        self.assertEqual([show("LCP", 2840), show("INP", 210), show("CLS", 0.123)], ["2.8 s", "210 ms", "0.12"])


class PageSpeedTests(unittest.TestCase):
    def test_sample(self):
        result = parse_psi(sample("psi-response.json"))
        self.assertEqual((result["field"]["assessment"], result["field"]["scope"], result["lab_score"], result["strategy"]), ("failed", "url", 52, "mobile"))
        self.assertEqual(result["field"]["metrics"]["CLS"]["p75"], 0.05, "the API reports CLS times 100")
        self.assertEqual(result["lcp_breakdown"]["Resource load delay"], 2150)
        self.assertEqual([item["audit"] for item in result["findings"]], ["render-blocking-insight", "unused-javascript"])
        self.assertEqual(codes(performance_issues([result])), {"cwv_poor"})

    def test_desktop_uses_its_own_lab_limits(self):
        data = {"lighthouseResult": {"configSettings": {"formFactor": "desktop"}, "audits": {"largest-contentful-paint": {"numericValue": 2000}}}}
        self.assertEqual(parse_psi(data)["lab"]["LCP"]["rating"], "needs improvement")

    def test_origin_data_is_labelled(self):
        data = sample("psi-response.json")
        data["loadingExperience"]["origin_fallback"] = True
        self.assertEqual(parse_psi(data)["field"]["scope"], "origin")

    def test_lab_data_alone_is_only_a_potential_issue(self):
        data = sample("psi-response.json")
        del data["loadingExperience"], data["originLoadingExperience"]
        issues = {issue["code"]: issue["evidence_class"] for issue in performance_issues([parse_psi(data)])}
        self.assertEqual(issues, {"cwv_no_field_data": "unknown", "lab_performance": "potential"})

    def test_failed_lighthouse_run(self):
        result = parse_psi({"lighthouseResult": {"runtimeError": {"code": "NO_FCP", "message": "The page did not paint any content."}, "audits": {}}})
        self.assertEqual((result["error"], result["lab_score"]), ("The page did not paint any content.", None))

    def test_other_json_is_refused(self):
        for parser in (parse_psi, parse_crux, parse_crux_history):
            for data in ({}, [], {"error": {"message": "x"}}):
                with self.subTest(parser=parser.__name__), self.assertRaises(InputError):
                    parser(data)

    def test_api_errors_keep_googles_message(self):
        body = json.dumps({"error": {"message": "Quota exceeded for quota metric 'Queries'."}}).encode()
        error = urllib.error.HTTPError("https://www.googleapis.com/", 429, "Too Many Requests", {}, io.BytesIO(body))
        with mock.patch("urllib.request.urlopen", side_effect=error), self.assertRaisesRegex(ApiError, "Quota exceeded.*PSI_API_KEY"):
            performance.fetch_psi("https://example.com/", "mobile", None)

    def test_key_is_sent_in_a_header(self):
        with mock.patch("urllib.request.urlopen", side_effect=OSError("offline")) as opened, self.assertRaises(ToolError):
            performance.fetch_psi("https://example.com/", "mobile", "secret-key")
        request = opened.call_args.args[0]
        self.assertNotIn("secret-key", request.full_url)
        self.assertEqual(request.get_header("X-goog-api-key"), "secret-key")


class CruxTests(unittest.TestCase):
    def test_sample(self):
        result = parse_crux(sample("crux-response.json"))
        self.assertEqual((result["assessment"], result["scope"], result["form_factor"], result["period"]), ("failed", "origin", "PHONE", ["2026-11-22", "2026-12-19"]))
        self.assertEqual((result["metrics"]["CLS"]["p75"], result["metrics"]["LCP"]["good_share"]), (0.08, 0.68))
        self.assertEqual(codes(performance_issues([result])), {"cwv_needs_improvement"})

    def test_history(self):
        rows = parse_crux_history(sample("crux-history-response.json"))
        self.assertEqual([(row["period_end"], row["LCP"], row["INP"], row["CLS"]) for row in rows], [("2026-11-07", 3300, None, 0.12), ("2026-11-14", 3100, 230, 0.09), ("2026-11-21", 2900, 210, 0.08)])

    def test_no_data_is_not_an_error(self):
        with mock.patch.object(performance, "post_json", side_effect=ApiError(404, "chrome ux report data not found")):
            self.assertIsNone(performance.fetch_crux("https://example.com", "origin", None, "key"))
        with mock.patch.object(performance, "post_json", side_effect=ApiError(403, "denied")), self.assertRaises(ApiError):
            performance.fetch_crux("https://example.com", "origin", None, "key")


class DomTests(unittest.TestCase):
    def compare(self, raw, rendered):
        return compare_dom(html_record(URL, raw), html_record(URL, rendered))

    def test_sample(self):
        rows, issues, details = self.compare((DATA / "app-raw.html").read_text(encoding="utf-8"), (DATA / "app-rendered.html").read_text(encoding="utf-8"))
        self.assertEqual(codes(issues), {"render_directive_changed", "render_content_dependent", "render_metadata_changed"})
        self.assertEqual({row["element"] for row in rows if not row["same"]}, {"title", "description", "canonical", "h1", "main content words", "internal links"})
        self.assertEqual(len(details["links_only_after_rendering"]), 3)

    def test_noindex_set_or_removed_by_scripts(self):
        clean, hidden = page("A"), page("A", head='<meta name="robots" content="noindex">')
        self.assertIn("adds noindex", self.compare(clean, hidden)[1][0]["evidence"][0]["observed"])
        self.assertIn("removes noindex", self.compare(hidden, clean)[1][0]["evidence"][0]["observed"])

    def test_identical_pages(self):
        self.assertEqual(self.compare(page("A"), page("A"))[1], [])

    def test_missing_browser_is_explained(self):
        with self.assertRaisesRegex(InputError, "browser not found"):
            find_browser("no-such-browser")

    @unittest.skipUnless(BROWSER, "no Chrome, Edge or Chromium installed")
    def test_real_browser_runs_scripts(self):
        sentence = "This sentence is written by a script after the page has loaded. " * 10
        script = (f"<script>setTimeout(function(){{document.title='Rendered title';document.getElementById('root').innerHTML="
                  f"'<h1>Rendered heading</h1><p>{sentence}</p><a href=\"/next\">Next</a>';}},200);</script>")
        with FixtureSite({"/": html(f'<!doctype html><html lang="en"><head><title>Shell</title></head><body><main id="root"></main>{script}</body></html>')}) as site:
            rendered = render(site.url("/"), BROWSER, budget_ms=3000)
            raw_record, rendered_record = html_record(site.url("/"), site.routes["/"][2].decode()), html_record(site.url("/"), rendered)
        self.assertEqual((rendered_record["title"], rendered_record["h1"]), ("Rendered title", ["Rendered heading"]))
        self.assertEqual(codes(compare_dom(raw_record, rendered_record)[1]), {"render_content_dependent", "render_metadata_changed"})


class AgentTests(unittest.TestCase):
    def test_differences(self):
        base = html_record(URL, page("Shop"))
        other = " ".join(f"casino{number} bonus{number}" for number in range(200))
        records = {"browser": base, "same": base, "blocked": plain_record(URL, 403), "cloaked": html_record(URL, page("Casino", text=other))}
        rows, issues = compare_agents(records, "browser")
        found = {row["user_agent"]: " ".join(row["differences"]) for row in rows}
        self.assertEqual((found["browser"], found["same"]), ("(baseline)", ""))
        self.assertIn("status 403 instead of 200", found["blocked"])
        self.assertIn("title: Casino instead of Shop", found["cloaked"])
        self.assertIn("main text differs", found["cloaked"])
        self.assertEqual(len(issues[0]["evidence"]), 2)

    def test_no_difference_no_issue(self):
        record = html_record(URL, page("Shop"))
        self.assertEqual(compare_agents({"browser": record, "googlebot": record}, "browser")[1], [])


if __name__ == "__main__":
    unittest.main()
