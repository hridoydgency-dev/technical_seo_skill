"""Issue catalog, evidence classes, scoring, and the shared input and output helpers."""
import io
import json
import re
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path

from support import SCRIPTS
from tseo import common
from tseo.common import InputError, Report, csv_safe, md_table, read_csv_rows, read_text_file, read_url_list, threshold_reached
from tseo.compare import CODES
from tseo.issues import (DEFAULT_WEIGHTS, EVIDENCE_CLASSES, LEVELS, PREREQUISITES, SITE_BLOCKERS, catalog, describe_scope, load_importance, load_weights,
                         make_issue, rank, rank_for, reach_level, score_issue)

SITE = "https://example.com"


def urls(count, path="/page-"):
    return [f"{SITE}{path}{number}" for number in range(count)]


def issue(code="server_error", count=10, total=100, **options):
    return make_issue(code, urls(count), total=total, evidence=[{"url": urls(1)[0], "observed": "x"}], **options)


class CatalogTests(unittest.TestCase):
    def test_every_entry_is_complete(self):
        for code, entry in catalog().items():
            with self.subTest(code=code):
                self.assertTrue(all(entry.get(name) for name in ("title", "category", "fix", "validate", "why", "causes")))
                self.assertTrue(len(entry["impact"]) == 3 and all(1 <= value <= 5 for value in entry["impact"]))
                self.assertIn(entry["effort"], LEVELS)
                self.assertIn(entry["risk"], LEVELS)
                self.assertIn(entry["evidence_class"], EVIDENCE_CLASSES)
                self.assertRegex(entry["reference"], r"^references/[a-z0-9-]+\.md$")
                self.assertRegex(entry.get("playbook") or "references/troubleshooting/none.md", r"^references/troubleshooting/[a-z0-9-]+\.md$")

    def test_code_and_catalog_agree(self):
        """Every code the scripts use is described, and nothing in the catalog is unused."""
        source = "\n".join(path.read_text(encoding="utf-8") for path in SCRIPTS.rglob("*.py"))
        used = set(re.findall(r"[\"']([a-z][a-z0-9_]+)[\"']", source))
        self.assertEqual(sorted(set(catalog()) - used), [])
        named = set(re.findall(r"make_issue\(\s*\"([a-z0-9_]+)\"", source)) | set(CODES.values()) | set(PREREQUISITES) | set(SITE_BLOCKERS)
        named |= {code for needed in PREREQUISITES.values() for code in needed}
        self.assertEqual(sorted(named - set(catalog())), [])

    def test_unknown_names_are_refused(self):
        with self.assertRaises(ValueError):
            make_issue("no_such_code", [])
        with self.assertRaises(ValueError):
            make_issue("server_error", [], evidence_class="certain")

    def test_no_catalog_text_promises_results(self):
        promise = re.compile(r"\b(guarantees?|will rank|will improve rankings?|boosts? rankings?)\b", re.I)
        self.assertEqual([code for code, entry in catalog().items() if promise.search(json.dumps(entry))], [])


class ScopeTests(unittest.TestCase):
    def test_patterns(self):
        self.assertEqual(describe_scope([])["kind"], "none")
        self.assertEqual(describe_scope(urls(1))["kind"], "single")
        self.assertEqual(describe_scope(urls(9), urls(10))["kind"], "sitewide")
        directory = describe_scope(urls(6, "/blog/post-"), urls(6, "/blog/post-") + urls(94))
        self.assertIn(directory["kind"], ("template", "directory"))
        self.assertIn("/blog/", directory["pattern"])
        mixed = [f"{SITE}/{name}" for name in ("a/1", "b/two", "c", "d/e/f", "g.html", "h/")]
        self.assertEqual(describe_scope(mixed, mixed + urls(94))["kind"], "scattered")

    def test_few_urls_are_never_called_sitewide(self):
        self.assertEqual(describe_scope(urls(3), urls(3))["kind"], "scattered")


class ScoreTests(unittest.TestCase):
    def test_reach(self):
        self.assertEqual([reach_level(*pair) for pair in ((0, 100), (1, 1000), (1, 100), (5, 100), (20, 100), (50, 100), (1, 1), (2, 6))], [1, 1, 2, 3, 4, 5, 5, 3])

    def test_confidence_lowers_the_score(self):
        scores = [score_issue(issue(evidence_class=kind))["score"] for kind in ("verified", "strongly_supported", "potential")]
        self.assertEqual(scores, sorted(scores, reverse=True))
        self.assertEqual(len(set(scores)), 3)

    def test_missing_data_is_not_ranked(self):
        scored = score_issue(issue(evidence_class="unknown"))
        self.assertEqual((scored["score"], scored["priority"]), (None, "needs_data"))

    def test_caps(self):
        everything = {"count": 100, "total": 100}
        self.assertEqual(score_issue(issue("robots_blocks_site"))["priority"], "critical")
        loose = {**DEFAULT_WEIGHTS, "critical": 30, "high": 20}
        self.assertEqual(score_issue(issue("robots_blocks_site", evidence_class="potential"), loose)["priority"], "high", "never critical without proof")
        self.assertIn(score_issue(issue("title_missing", evidence_class="recommendation", **everything))["priority"], ("medium", "low"))
        self.assertEqual(score_issue(issue("description_missing", **everything), importance={urls(1)[0]: 5})["priority"], "low")

    def test_important_page_outranks_wide_but_minor_reach(self):
        minor = issue("server_error", 1, 1000)
        self.assertGreater(score_issue(minor, importance={urls(1)[0]: 5})["score"], score_issue(minor)["score"])
        self.assertFalse(score_issue(minor)["importance_known"])

    def test_hand_picked_pages_do_not_look_widespread(self):
        args = Namespace(url=[urls(1)[0]], weights=None, important=None)
        sampled = rank_for(args, [issue("server_error", 1, 1)])[0]
        self.assertEqual(sampled["reach"], 3)
        self.assertIn("only selected pages", sampled["priority_reason"])
        self.assertEqual(rank_for(Namespace(crawl="x", weights=None, important=None), [issue("server_error", 1, 1)])[0]["reach"], 5)

    def test_reach_basis_replaces_the_share_of_urls(self):
        rare = issue("log_server_errors", 1, 2, reach_basis=(1, 5000))
        self.assertEqual(score_issue(rare)["reach"], 1)

    def test_site_level_findings(self):
        single = make_issue("hsts_missing", [SITE + "/"], total=500, evidence=[])
        self.assertEqual((single["scope"]["kind"], score_issue(single)["reach"]), ("site", 5))

    def test_order_and_dependencies(self):
        ranked = rank([issue("link_to_redirect"), issue("redirect_chain"), issue("robots_blocks_site")])
        self.assertEqual(ranked[0]["code"], "robots_blocks_site")
        needed = {item["code"]: item["dependencies"] for item in ranked}
        self.assertEqual(needed["robots_blocks_site"], [])
        self.assertEqual(needed["link_to_redirect"], ["robots_blocks_site", "redirect_chain"])

    def test_invalid_factors_are_named(self):
        with self.assertRaisesRegex(InputError, "factor"):
            score_issue({**issue(), "factors": {"severity": "huge"}})
        with self.assertRaisesRegex(InputError, "evidence class"):
            score_issue({"title": "Mine", "evidence_class": "sure"})


class PriorityFileTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)

    def write(self, name, content):
        path = Path(self.folder.name) / name
        path.write_bytes(content if isinstance(content, bytes) else content.encode("utf-8"))
        return str(path)

    def test_weights(self):
        self.assertEqual(load_weights(None), DEFAULT_WEIGHTS)
        self.assertEqual(load_weights(self.write("w.json", '{"critical": 80}'))["critical"], 80)
        for text in ('{"severty": 1}', '{"critical": "high"}', "[1]", "{", '{"critical": true}'):
            with self.subTest(text=text), self.assertRaises(InputError):
                load_weights(self.write("bad.json", text))

    def test_importance(self):
        self.assertEqual(load_importance(self.write("a.csv", f"url;importance\n{SITE}/a;4\n")), {SITE + "/a": 4})
        self.assertEqual(load_importance(self.write("b.txt", f"{SITE}/a\n{SITE}/b\n")), {SITE + "/a": 5, SITE + "/b": 5})
        for text in (f"url,importance\n{SITE}/a,9\n", "page,rank\nx,1\n", "url,importance\n/relative,3\n"):
            with self.subTest(text=text), self.assertRaises(InputError):
                load_importance(self.write("bad.csv", text))

    def test_encodings_and_delimiters(self):
        self.assertEqual(read_text_file(self.write("u16.txt", "caf\u00e9".encode("utf-16"))), "caf\u00e9")
        self.assertEqual(read_text_file(self.write("bom.txt", b"\xef\xbb\xbfhi")), "hi")
        with self.assertLogs("tseo", "WARNING"):
            self.assertEqual(read_text_file(self.write("ansi.txt", b"caf\xe9")), "caf\u00e9")
        for delimiter in (",", ";", "\t"):
            rows = read_csv_rows(self.write("d.csv", f"URL{delimiter} Clicks \n{SITE}/{delimiter}12\n"))
            self.assertEqual(rows, [{"URL": SITE + "/", "Clicks": "12"}])

    def test_url_lists(self):
        self.assertEqual(read_url_list(self.write("a.txt", f"# note\n{SITE}/a,b  # keep the comma\n\n{SITE}/c\n")), [SITE + "/a,b", SITE + "/c"])
        self.assertEqual(read_url_list(self.write("a.csv", f"Name,Address\nx,{SITE}/a\n")), [SITE + "/a"])
        for text in ("", "Name,City\nx,y\n", "# only a comment\n"):
            with self.subTest(text=text), self.assertRaises(InputError):
                read_url_list(self.write("bad.txt", text))
        with self.assertRaises(InputError):
            read_url_list(str(Path(self.folder.name) / "missing.txt"))


class OutputTests(unittest.TestCase):
    def test_spreadsheet_formulas_are_neutralised(self):
        self.assertEqual(csv_safe('=HYPERLINK("http://x")'), "'=HYPERLINK(\"http://x\")")
        self.assertEqual([csv_safe(value) for value in ("-5", "+3.5%", "@me", None, ["a", "b"], 7)], ["-5", "+3.5%", "'@me", "", "a | b", 7])

    def test_markdown_cells_cannot_break_the_table(self):
        table = md_table([{"a": "x | y\n<script>"}], ["a"])
        self.assertEqual(table.splitlines()[-1], "| x \\| y &lt;script&gt; |")

    def test_every_format(self):
        report = Report("demo", summary={"pages": 2}, rows=[{"url": SITE, "n": number} for number in range(3)], issues=rank([issue()]), limitations=["Only a test."])
        report.errors.append({"subject": SITE + "/x", "message": "timeout"})
        text = report.render("text", 1)
        for part in ("== demo ==", "pages: 2", "[", "... 2 more row(s)", "Errors (1):", "Only a test."):
            self.assertIn(part, text)
        self.assertEqual(json.loads(report.render("json"))["rows"][2]["n"], 2)
        self.assertEqual(len(report.render("csv").splitlines()), 4)
        self.assertIn("### Issues", report.render("md"))

    def test_threshold(self):
        ranked = [{"priority": "medium"}, {"priority": "critical", "status": "accepted"}]
        self.assertTrue(threshold_reached(ranked, "medium"))
        self.assertFalse(threshold_reached(ranked, "high"))
        self.assertFalse(threshold_reached(ranked, None))

    def test_csv_columns_follow_first_appearance(self):
        buffer = io.StringIO()
        common.write_csv([{"b": 1}, {"a": 2, "b": 3}], buffer)
        self.assertEqual(buffer.getvalue(), "b,a\n1,\n3,2\n")

    def test_unwritable_path_is_an_input_error(self):
        with tempfile.TemporaryDirectory() as folder, self.assertRaises(InputError):
            common.write_text(Path(folder), "x")


if __name__ == "__main__":
    unittest.main()
