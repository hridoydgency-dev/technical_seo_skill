"""The skill as a package: structure, links, documented commands and examples in the documentation."""
import argparse
import ast
import contextlib
import html
import io
import json
import re
import shlex
import shutil
import subprocess
import tempfile
import tokenize
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest import mock

import make_docs
from support import ALL_SCRIPTS, ROOT, SCRIPTS, html_record, load_script, script_parser
from tseo import __version__ as VERSION
from tseo.issues import catalog
from tseo.reporting import validate_findings
from tseo.robots import RobotsFile
from tseo.structured_data import analyze_structured_data



def own_files(pattern):
    """Files of the skill, without hidden folders such as .git or .claude."""
    return sorted(path for path in ROOT.rglob(pattern) if not any(part.startswith(".") or part == "node_modules" for part in path.relative_to(ROOT).parts))


DOCS = own_files("*.md")
REFERENCES = ROOT / "references"
MODULES = [REFERENCES / f"{name}.md" for name in (
    "search-engine-fundamentals", "crawlability-indexability", "technical-crawling", "url-architecture", "http-status-redirects", "canonicalization",
    "javascript-seo", "core-web-vitals", "structured-data", "international-seo", "ecommerce-seo", "wordpress-seo", "log-file-analysis", "migrations",
    "security-seo", "mobile-seo", "accessibility-overlap", "ai-search-discoverability")]
MODULE_SECTIONS = ("Concept", "How it works", "SEO implications", "Common problems", "Diagnostic method", "Tools", "Implementation", "Validation",
                   "Troubleshooting", "Prevention")
PLAYBOOKS = [REFERENCES / "troubleshooting" / f"{name}.md" for name in (
    "crawled-not-indexed", "discovered-not-indexed", "duplicate-no-user-canonical", "google-chose-different-canonical", "soft-404", "blocked-by-robots",
    "excluded-by-noindex", "sitemap-urls-not-indexed", "important-urls-not-discovered", "redirect-loops", "unexpected-404s", "server-errors-5xx",
    "javascript-content-not-rendered", "incorrect-hreflang", "invalid-structured-data", "poor-core-web-vitals", "duplicate-titles", "duplicate-descriptions",
    "orphan-pages", "crawl-traps", "index-bloat", "organic-traffic-decline", "indexed-pages-decline", "migration-traffic-loss", "unexpected-googlebot-behavior")]
PLAYBOOK_FIELDS = ("Definition", "Common symptoms", "Potential root causes", "Data required", "Diagnostic steps", "Tools", "Evidence to collect",
                   "Confirming the root cause", "Recommended solution", "Developer implementation", "Validation procedure", "Potential risks",
                   "Rollback procedure", "Prevention strategy")
RECIPE_FIELDS = ("Problem", "Root cause", "Affected URLs", "Implementation", "CMS notes", "Expected result", "Test", "Rollback")
TOOL_FIELDS = ("Purpose", "Best for", "Key features", "Data", "Limits", "Access", "Workflow", "Export", "Automation")
TOOLS = {  # heading in the file, or None when the whole file is about one tool
    "google-search-console": [None], "bing-webmaster-tools": [None], "screaming-frog": [None], "sitebulb": [None],
    "markup-validators": ["Rich Results Test", "Schema Markup Validator"],
    "pagespeed-insights": ["PageSpeed Insights", "Lighthouse", "Chrome User Experience Report", "WebPageTest"],
    "browser-devtools": ["Chrome DevTools", "Rendering inspection", "DevTools Performance panel"],
    "cloud-crawlers": ["JetOctopus", "Oncrawl", "Lumar"],
    "seo-platforms": ["Ahrefs", "Semrush", "DataForSEO", "Google Trends", "Data Studio, formerly Looker Studio"],
    "command-line": ["curl", "wget", "HTTP header inspection", "DNS utilities", "Server access logs", "CDN dashboards"],
    "automation": ["Claude Code", "Python", "Custom Python crawlers", "MCP servers", "API data collection", "Automated audit pipelines"]}
SCHEMA_TYPES = ("Organization", "LocalBusiness", "WebSite", "WebPage", "BreadcrumbList", "Article", "BlogPosting", "Product", "Offer", "AggregateRating", "Review", "Service",
                "Event", "JobPosting", "Person", "VideoObject", "ImageObject", "Course", "Recipe", "ProfilePage", "SoftwareApplication")
FENCE = re.compile(r"^(?P<indent> *)```(?P<language>[\w-]*)\n(?P<body>.*?)^(?P=indent)```", re.S | re.M)


def name(path):
    return path.relative_to(ROOT).as_posix()


def text(path):
    return path.read_text(encoding="utf-8")


def blocks(path, *languages):
    """Fenced code blocks of one file as (language, code), without their indentation."""
    for match in FENCE.finditer(text(path)):
        if not languages or match["language"] in languages:
            yield match["language"], re.sub(f"^{match['indent']}", "", match["body"], flags=re.M)


def prose(path):
    return FENCE.sub("", text(path))


def anchors(path):
    """Heading anchors the way GitHub builds them."""
    found = set()
    for heading in re.findall(r"^#{1,6} (.+)$", prose(path), re.M):
        plain = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", heading).replace("`", "").lower()
        found.add(re.sub(r"[^\w\- ]", "", plain).strip().replace(" ", "-"))
    return found


def headings(path, level=2):
    return re.findall(rf"^{'#' * level} (.+)$", prose(path), re.M)


class _Parsed(Exception):
    """Raised instead of running a script once its arguments were accepted."""


def parse_only(script, arguments):
    """Return the argparse error for a command line, or None if the script accepts it."""
    original, errors = argparse.ArgumentParser.parse_args, io.StringIO()

    def stop(self, args=None, namespace=None):
        original(self, args, namespace)
        raise _Parsed

    with mock.patch.object(argparse.ArgumentParser, "parse_args", stop), contextlib.redirect_stderr(errors), contextlib.redirect_stdout(io.StringIO()):
        try:
            load_script(script).main(arguments)
        except _Parsed:
            return None
        except SystemExit:
            return errors.getvalue().strip().splitlines()[-1] if errors.getvalue().strip() else "stopped"
    return "the script did not parse its arguments"


def script_options(script):
    return {option for action in script_parser(script)._actions for option in action.option_strings}


def bracket_fault(code, language):
    """Describe the first bracket or quote without a partner, or return None. Not a parser: no regular expressions, no text with apostrophes."""
    pairs, opened, position = {")": "(", "]": "[", "}": "{"}, [], 0
    while position < len(code):
        char, rest = code[position], code[position:]
        if rest.startswith("/*"):
            position = code.find("*/", position) + 2
            continue
        if (language not in ("nginx",) and rest.startswith("//")) or (char == "#" and language in ("php", "nginx")):
            position = code.find("\n", position) if "\n" in rest else len(code)
            continue
        if char in "\"'" or (char == "`" and language not in ("php", "nginx")):
            end = position + 1
            while end < len(code) and code[end] != char:
                end += 2 if code[end] == "\\" else 1
            if end >= len(code) or (char != "`" and language != "php" and "\n" in code[position:end]):
                return f"quote without an end: {rest[:50]!r}"
            position = end + 1
            continue
        if char in pairs.values():
            opened.append((char, rest[:50]))
        elif char in pairs:
            if not opened or opened.pop()[0] != pairs[char]:
                return f"unexpected {char} before {rest[:50]!r}"
        position += 1
    return f"never closed: {opened[-1][1]!r}" if opened else None


def modern_fstrings(source):
    """Strings inside f-strings that only Python 3.12 or newer can read."""
    found, quotes = [], []
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        plain = token.string.lstrip("rRfFbBuU")
        if token.type in (tokenize.FSTRING_START, tokenize.STRING) and quotes and (plain[0] == quotes[-1][0] and len(quotes[-1]) == 1 or "\\" in token.string):
            found.append((token.start[0], token.string))
        if token.type == tokenize.FSTRING_START:
            quotes.append(plain)
        elif token.type == tokenize.FSTRING_END:
            quotes.pop()
    return found


def documented_commands(path):
    """Full command lines in code blocks that call a script of the skill."""
    for _, code in blocks(path):
        for line in re.sub(r"[\\`]\n\s*", " ", code).splitlines():
            match = re.match(r"""\s*(?:python3?\s+)?"?(?:\$\{CLAUDE_SKILL_DIR\}/|technical-seo-architect/)?scripts/([\w/-]+\.py)"?(.*)""", line)
            if match:
                yield match[1], shlex.split(match[2], comments=True)


class StructureTests(unittest.TestCase):
    def test_modules_have_every_section(self):
        for path in MODULES:
            with self.subTest(name(path)):
                self.assertTrue(path.exists(), "missing")
                self.assertEqual([title for title in MODULE_SECTIONS if title not in headings(path)], [])
                self.assertGreater(len(text(path).split()), 700, "too short to be useful")

    def test_playbooks_have_every_field(self):
        for path in PLAYBOOKS:
            with self.subTest(name(path)):
                self.assertTrue(path.exists(), "missing")
                self.assertEqual([title for title in PLAYBOOK_FIELDS if title not in headings(path)], [])
                for title, body in zip(headings(path), re.split(r"^## .+$", text(path), flags=re.M)[1:]):
                    self.assertGreater(len(body.split()), 7, f"section {title} is empty")

    def test_tools_have_every_field(self):
        for file, tools in TOOLS.items():
            content = text(ROOT / "tools" / f"{file}.md")
            for tool in tools:
                with self.subTest(tool or file):
                    part = content if tool is None else re.split(r"^## ", content.split(f"\n## {tool}\n", 1)[1], maxsplit=1, flags=re.M)[0]
                    self.assertEqual([field for field in TOOL_FIELDS if f"**{field}.**" not in part], [])

    def test_recipes_have_every_field(self):
        files = sorted((REFERENCES / "implementation").glob("*.md"))
        self.assertGreaterEqual(len(files), 6)
        for path in files:
            for part in re.split(r"^## (?=Recipe: )", text(path), flags=re.M)[1:]:
                with self.subTest(f"{name(path)}: {part.splitlines()[0]}"):
                    self.assertEqual([field for field in RECIPE_FIELDS if f"**{field}.**" not in part], [])

    def test_long_files_have_a_table_of_contents(self):
        for path in DOCS:
            # Reports in the example come from the generator. Their length depends on the site.
            if len(text(path).splitlines()) > 100 and path.name not in ("SKILL.md", "CHANGELOG.md") and path.parent.name != "sample-audit":
                with self.subTest(name(path)):
                    self.assertIn("Contents", headings(path))

    def test_no_file_is_a_stub(self):
        for path in DOCS:
            with self.subTest(name(path)):
                self.assertGreater(len(text(path).split()), 60)
                self.assertIsNone(re.search(r"\b(TODO|TBD|FIXME|lorem ipsum|coming soon)\b", text(path), re.I))

    def test_catalog_points_to_existing_files_that_explain_the_code(self):
        for code, entry in catalog().items():
            with self.subTest(code):
                files = [ROOT / entry[key] for key in ("reference", "playbook") if entry.get(key)]
                self.assertEqual([name(path) for path in files if not path.exists()], [])
                self.assertTrue(any(f"`{code}`" in text(path) for path in files), "the code is not mentioned in its reference or playbook")


class LinkTests(unittest.TestCase):
    def test_relative_links_and_anchors_resolve(self):
        for path in DOCS:
            for target in re.findall(r"\]\((?!https?:|mailto:)([^)\s]+)\)", prose(path)):
                with self.subTest(f"{name(path)} -> {target}"):
                    file, _, anchor = target.partition("#")
                    self.assertNotIn("\\", target)
                    linked = (path.parent / file).resolve() if file else path
                    self.assertTrue(linked.exists(), "target does not exist")
                    if anchor:
                        self.assertIn(anchor, anchors(linked))

    def test_every_reference_is_linked_from_skill_md(self):
        linked = {(ROOT / target.partition("#")[0]).resolve() for target in re.findall(r"\]\((?!https?:)([^)\s]+)\)", text(ROOT / "SKILL.md"))}
        expected = [path for folder in ("references", "workflows", "tools") for path in (ROOT / folder).rglob("*.md")]
        self.assertGreater(len(expected), 50)
        self.assertEqual([name(path) for path in expected if path.resolve() not in linked], [])


class CommandTests(unittest.TestCase):
    """Commands in the documentation are accepted by the scripts."""

    def test_full_commands(self):
        count = 0
        for path in DOCS:
            for script, arguments in documented_commands(path):
                count += 1
                with self.subTest(f"{name(path)}: {script} {' '.join(arguments)}"):
                    self.assertIn(script, ALL_SCRIPTS)
                    if not any("<" in value or "…" in value for value in arguments):
                        self.assertIsNone(parse_only(script, arguments))
        self.assertGreater(count, 60)

    def test_script_names_and_options_in_the_text(self):
        by_name = {Path(script).name: script for script in ALL_SCRIPTS}
        for path in DOCS:
            for span in re.findall(r"`([^`\n]+)`", prose(path)):
                match = re.match(r"(?:scripts/)?([\w/-]*?)([\w-]+\.py)\b(.*)", span)
                if not match or match[2] in ("run_tests.py",) or match[1].startswith("tests/") or "lib/" in match[1] or match[2].startswith(("test_", "support")):
                    continue
                with self.subTest(f"{name(path)}: {span}"):
                    self.assertIn(match[2], by_name)
                    unknown = set(re.findall(r"(?<!\S)--[a-z][\w-]*", match[3])) - script_options(by_name[match[2]])
                    self.assertEqual(unknown, set())

    def test_every_script_is_documented(self):
        overview, skill = text(ROOT / "docs" / "SCRIPTS.md"), text(ROOT / "SKILL.md")
        for script in ALL_SCRIPTS:
            with self.subTest(script):
                self.assertIn(f"`scripts/{script}`", overview)
                self.assertIn(f"`{script}`", skill)
                self.assertEqual([option for option in sorted(script_options(script)) if option.startswith("--") and not re.search(rf"`{option}[ `]", overview)], [])

    def test_script_reference_is_current(self):
        self.assertEqual(text(make_docs.TARGET), make_docs.build(), "run python tests/make_docs.py")


class ExampleTests(unittest.TestCase):
    """Code in the documentation is valid."""

    def test_json(self):
        for path in DOCS:
            for number, (_, code) in enumerate(blocks(path, "json"), start=1):
                with self.subTest(f"{name(path)} #{number}"):
                    data = json.loads(code)
                    if isinstance(data, dict) and data.get("issues"):
                        self.assertEqual(validate_findings(data), [])

    def test_python(self):
        for path in DOCS:
            for number, (_, code) in enumerate(blocks(path, "python"), start=1):
                with self.subTest(f"{name(path)} #{number}"):
                    compile(code, f"{path.name} #{number}", "exec")

    def test_json_ld_meets_the_documented_requirements(self):
        checked = 0
        for path in DOCS:
            codes = [code for _, code in blocks(path, "json") if '"@context"' in code]
            codes += [code for _, page in blocks(path, "html") for code in re.findall(r'<script type="application/ld\+json">(.*?)</script>', page, re.S)]
            for number, code in enumerate(codes, start=1):
                checked += 1
                with self.subTest(f"{name(path)} #{number}"):
                    # The body repeats the values, because markup may only describe what the page shows.
                    record = html_record("https://www.example.com/", f'<html lang="en"><head><title>x</title><script type="application/ld+json">{code}</script></head>'
                                         f"<body><h1>x</h1><p>{html.escape(code)}</p></body></html>")
                    _, issues = analyze_structured_data([record])
                    # Dates in the job example pass one day, which is not a fault of the example.
                    faults = [(issue["code"], issue["evidence"][0].get("observed")) for issue in issues if issue["code"] not in ("schema_missing_recommended", "schema_expired_job")]
                    self.assertEqual(faults, [])
        self.assertGreater(checked, 15)

    def test_every_schema_type_is_explained(self):
        guide = text(REFERENCES / "implementation" / "structured-data-examples.md")
        titles = " ".join(headings(REFERENCES / "implementation" / "structured-data-examples.md"))
        self.assertEqual([kind for kind in SCHEMA_TYPES if kind not in titles], [])
        for part in re.split(r"^## ", guide, flags=re.M)[1:]:
            if any(kind in part.splitlines()[0] for kind in SCHEMA_TYPES):
                with self.subTest(part.splitlines()[0]):
                    self.assertEqual([label for label in ("Use it for", "Google shows", "Required", "Common errors", "Troubleshooting") if f"**{label}.**" not in part], [])
                    self.assertIn("```json", part)

    def test_issue_codes_in_recipes_exist(self):
        for path in sorted((REFERENCES / "implementation").glob("*.md")):
            for line in re.findall(r"Issue codes?: (.+?)\.(?:\s|$)", text(path)):
                with self.subTest(f"{name(path)}: {line}"):
                    self.assertEqual([code for code in re.findall(r"`([a-z_]+)`", line) if code not in catalog()], [])

    def test_brackets_and_quotes_in_other_languages(self):
        """A light check for languages whose tools are not needed to use the skill."""
        count = 0
        for path in DOCS:
            for number, (language, code) in enumerate(blocks(path, "php", "ts", "tsx", "jsx", "vue", "nginx"), start=1):
                count += 1
                with self.subTest(f"{name(path)} {language} #{number}"):
                    self.assertIsNone(bracket_fault(code, language))
        self.assertGreater(count, 40)

    def test_nginx_directives_end_with_a_semicolon(self):
        for path in DOCS:
            for number, (_, code) in enumerate(blocks(path, "nginx"), start=1):
                with self.subTest(f"{name(path)} #{number}"):
                    plain = re.sub(r"""#.*|"[^"]*"|'[^']*'""", " x ", code)
                    self.assertEqual([part.strip() for part in re.findall(r"([^;{}]+)(?:\}|\Z)", plain) if part.replace("x", "").strip()], [])

    def test_apache_rules(self):
        for path in DOCS:
            for number, (_, code) in enumerate(blocks(path, "apache"), start=1):
                with self.subTest(f"{name(path)} #{number}"):
                    lines = [line.strip() for line in code.splitlines() if line.strip() and not line.strip().startswith("#")]
                    opened = []
                    for line in lines:
                        if section := re.match(r"<(/?)(\w+)", line):
                            if section[1]:
                                self.assertEqual(opened.pop() if opened else None, section[2])
                            else:
                                opened.append(section[2])
                        if line.startswith(("RewriteRule", "RewriteCond", "RedirectMatch")):
                            words = shlex.split(line.replace("\\", "\\\\"))
                            self.assertIn(len(words), (3, 4), line)
                            pattern = next(word for word in words[1:] if not word.isdigit()) if line.startswith("RedirectMatch") else words[2 if line.startswith("RewriteCond") else 1]
                            if not pattern.startswith(("-", "!-", "expr")):
                                re.compile(pattern.lstrip("!"))
                    self.assertEqual(opened, [])

    def test_liquid_blocks_are_closed(self):
        for path in DOCS:
            for number, (_, code) in enumerate(blocks(path, "liquid"), start=1):
                with self.subTest(f"{name(path)} #{number}"):
                    opened = []
                    for word in re.findall(r"\{%-?\s*(\w+)", code):
                        if word in ("if", "for", "unless", "case"):
                            opened.append(word)
                        elif word.startswith("end"):
                            self.assertEqual(opened.pop() if opened else None, word[3:])
                    self.assertEqual(opened, [])

    def test_xml(self):
        for path in DOCS:
            for number, (_, code) in enumerate(blocks(path, "xml"), start=1):
                with self.subTest(f"{name(path)} #{number}"):
                    ET.fromstring(code.strip().encode("utf-8"))

    def test_robots_txt(self):
        for path in DOCS:
            for number, (_, code) in enumerate(blocks(path, "robots"), start=1):
                with self.subTest(f"{name(path)} #{number}"):
                    self.assertEqual([finding for finding in RobotsFile(code).findings if finding["severity"] in ("high", "medium")], [])

    def test_javascript(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("Node.js is not installed")
        sources = [(f"{name(path)} #{number}", code) for path in DOCS for number, (_, code) in enumerate(blocks(path, "js", "javascript"), start=1)]
        with tempfile.TemporaryDirectory() as folder:
            files = []
            for number, (_, code) in enumerate(sources):
                file = Path(folder) / f"example{number}.mjs"
                file.write_text(code, encoding="utf-8")
                files.append(file)
            for (label, _), file in zip(sources, files):
                with self.subTest(label):
                    done = subprocess.run([node, "--check", str(file)], capture_output=True, text=True, encoding="utf-8", timeout=30)
                    self.assertEqual(done.returncode, 0, done.stderr[-600:])


class SkillFileTests(unittest.TestCase):
    """SKILL.md follows the documented limits of the format."""

    def setUp(self):
        self.text = text(ROOT / "SKILL.md")
        self.assertTrue(self.text.startswith("---\n"), "front matter must start on the first line")
        front, self.body = self.text[4:].split("\n---\n", 1)
        self.front = dict(re.findall(r"^([\w-]+):\s*(.*)$", front, re.M))

    def test_name(self):
        self.assertEqual(self.front["name"], ROOT.name)
        self.assertRegex(self.front["name"], r"^[a-z0-9]+(-[a-z0-9]+)*$")
        self.assertLessEqual(len(self.front["name"]), 64)
        self.assertNotRegex(self.front["name"], "claude|anthropic")

    def test_description(self):
        description = self.front["description"].strip("\"'")
        self.assertLessEqual(len(description), 1024)
        self.assertGreater(len(description), 200)
        self.assertNotRegex(description, r"[<>]")
        self.assertNotRegex(description, r"\b(I|you|your)\b")

    def test_only_portable_keys(self):
        self.assertLessEqual(set(self.front), {"name", "description", "license", "compatibility", "metadata", "allowed-tools", "version"})
        self.assertLessEqual(len(self.front.get("compatibility", "")), 500)

    def test_size(self):
        self.assertLess(len(self.text.splitlines()), 500)
        self.assertLess(len(self.body) / 4, 6000, "roughly 5,000 tokens survive a context summary")


class EvaluationTests(unittest.TestCase):
    """The requests for evaluating the skill name files and scripts that exist."""

    def test_evaluations(self):
        data = json.loads(text(ROOT / "evals" / "evals.json"))
        self.assertEqual(data["skill_name"], ROOT.name)
        self.assertGreaterEqual(len(data["evals"]), 10)
        skill = text(ROOT / "SKILL.md")
        for entry in data["evals"]:
            with self.subTest(entry["name"]):
                self.assertEqual([file for file in entry["files"] + entry["reads"] if not (ROOT / file).exists()], [])
                self.assertEqual([script for script in entry["runs"] if script not in ALL_SCRIPTS], [])
                self.assertEqual([file for file in entry["reads"] if Path(file).name not in skill], [], "SKILL.md does not lead to this file")
                self.assertGreaterEqual(len(entry["expectations"]), 3)
        self.assertEqual({entry["should_use_skill"] for entry in data["triggers"]}, {True, False})


class HygieneTests(unittest.TestCase):
    def test_one_version_everywhere(self):
        self.assertIn(f'  version: "{VERSION}"', text(ROOT / "SKILL.md"))
        self.assertEqual(re.search(r"^## (\S+)", text(ROOT / "CHANGELOG.md"), re.M)[1], VERSION)
        self.assertIn(f"Version {VERSION}", text(ROOT / "README.md"))

    def test_syntax_works_on_python_3_9(self):
        for path in own_files("*.py"):
            with self.subTest(name(path)):
                source = text(path)
                ast.parse(source, feature_version=(3, 9))
                self.assertNotRegex(source, r"\.write_text\([^\n]*newline=", "needs Python 3.10")
                if hasattr(tokenize, "FSTRING_START"):
                    self.assertEqual(modern_fstrings(source), [], "needs Python 3.12")

    def test_no_private_paths_or_addresses(self):
        for path in ROOT.rglob("*"):
            if path.is_file() and path.suffix in (".md", ".py", ".json", ".csv", ".txt", ".html", ".log") and "__pycache__" not in path.parts:
                with self.subTest(name(path)):
                    content = path.read_text(encoding="utf-8", errors="replace")
                    self.assertIsNone(re.search(r"[A-Z]:\\Users\\|/home/\w+/|/Users/\w+/", content))
                    self.assertEqual([address for address in re.findall(r"[\w.+-]+@[\w-]+\.[a-z]{2,}", content)
                                      if not re.search(r"@(?:[\w-]+\.)*(example|test|invalid)\b|@(context|type|id|graph)", address)], [])

    def test_sources_have_class_and_link(self):
        rows = [line for line in text(REFERENCES / "sources.md").splitlines() if re.match(r"\| [OVSJ] \|", line)]
        self.assertGreater(len(rows), 80)
        previous = ""
        for row in rows:
            with self.subTest(row[:70]):
                source = row.split(" | ")[2]
                self.assertTrue("https://" in source or source.strip().startswith("same") and previous, "no source")
                previous = source


if __name__ == "__main__":
    unittest.main()
