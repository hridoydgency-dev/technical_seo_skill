"""The worked example is real tool output, and the scripts accept the CSV and JSON templates."""
import contextlib
import csv
import io
import json
import tempfile
import unittest
from pathlib import Path

import make_samples
from support import ROOT
from test_package import load_script
from tseo import reporting
from tseo.issues import load_importance, make_issue, rank

TEMPLATES = ROOT / "templates"


def read(path):
    return path.read_text(encoding="utf-8")


class SampleAuditTests(unittest.TestCase):
    """Fails when code changes the output. After a wanted change: python tests/make_samples.py"""

    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.fresh = Path(cls.folder.name)
        make_samples.build(cls.fresh)

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def test_files_match_the_current_code(self):
        def files(folder):
            return sorted(path.relative_to(folder).as_posix() for path in folder.rglob("*") if path.is_file())
        self.assertEqual(files(make_samples.TARGET), files(self.fresh))
        for name in files(self.fresh):
            with self.subTest(file=name):
                self.assertEqual(read(make_samples.TARGET / name), read(self.fresh / name))

    def test_the_audit_finds_the_planted_faults_and_nothing_serious_beyond(self):
        before = {issue["code"]: issue for issue in json.loads(read(self.fresh / "final.json"))["issues"]}
        self.assertEqual(before["canonical_many_to_one"]["affected_count"], 6)
        self.assertEqual({code for code, issue in before.items() if issue["priority"] in ("critical", "high")}, {"canonical_many_to_one", "canonical_different_content", "content_duplicate"})
        for code in ("sitemap_non_200", "broken_internal_link", "redirect_chain", "schema_invalid_value", "title_duplicate", "orphan_candidate", "url_parameters_indexable"):
            self.assertIn(code, before)

    def test_the_second_report_shows_the_repair_and_the_new_fault(self):
        self.assertIn("TSA-002 | TSA-011", read(self.fresh / "issue-register.csv"), "dependencies are named by ID")
        text = read(self.fresh / "validation.md")
        for line in ("| Many different pages share one canonical | 6 | 0 | Passed |", "| Pages carry noindex | 0 | 3 | New issue |", "| Pages without an internal link | 1 | 0 | Pages now excluded from search |"):
            self.assertIn(line, text)


class TemplateTests(unittest.TestCase):
    def test_redirect_map(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = load_script("redirects/validate_redirect_map.py").main(["--map", str(TEMPLATES / "redirect-mapping.csv"), "--offline", "--format", "json"])
        data = json.loads(output.getvalue())
        self.assertEqual((code, data["issues"], data["errors"]), (0, [], []))
        self.assertGreaterEqual(len(data["rows"]), 3)

    def test_key_pages(self):
        importance = load_importance(str(TEMPLATES / "key-pages.csv"))
        self.assertEqual(set(importance.values()), {5, 4, 3, 2, 1})

    def test_register_has_the_columns_of_the_scripts(self):
        with (TEMPLATES / "issue-register.csv").open(encoding="utf-8", newline="") as file:
            header, *rows = csv.reader(file)
        issue = make_issue("canonical_missing", ["https://www.example.com/"], evidence=[{"url": "https://www.example.com/", "observed": "none"}])
        self.assertEqual(header, list(reporting.register_rows(reporting.build_findings("-", "-", rank([issue]))["issues"])[0]))
        self.assertTrue(rows and all(len(row) == len(header) for row in rows))

    def test_causes(self):
        path = TEMPLATES / "causes.json"
        names = list(json.loads(read(path)))
        issues = rank([make_issue(code, ["https://www.example.com/a"], evidence=[{"url": "https://www.example.com/a", "observed": "x"}]) for code in names])
        self.assertEqual(len(reporting.apply_updates(issues, str(path), {})), len(names))
        used = {field for fields in json.loads(read(path)).values() for field in fields}
        self.assertEqual(used, set(reporting.UPDATABLE), "the template shows every field")


if __name__ == "__main__":
    unittest.main()
