"""Every command in the documentation, and every example in a script's help, really runs.

The web, the browser, DNS and the APIs are simulated. Files that a command names are created
from the example data. A command fails the test if the script rejects it or crashes.
"""
import contextlib
import gzip
import io
import json
import logging
import os
import re
import shlex
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from urllib.parse import urlsplit

from support import ALL_SCRIPTS, ROOT, html, links, page
from test_package import DOCS, documented_commands, load_script, name, parse_only, prose
from tseo import gsc, logs
from tseo.net import FetchResult, HttpClient, Throttle

DATA = ROOT / "examples" / "data"
URL_LIST = "https://example.com/\nhttps://example.com/shop/\nhttps://example.com/shop/boot/\n"
# What a file must contain, by the option that names it. Other files hold a list of URLs.
BY_OPTION = {
    "--performance": "gsc-performance-pages.csv", "--landing-pages": "ga4-landing-pages.csv", "--map": "redirect-map.csv",
    "--raw-file": "app-raw.html", "--rendered-file": "app-rendered.html", "--html": "product.html", "--ranges": "googlebot-ranges.json", "--important": "important-pages.csv",
}
WITH_LABEL = ("--not-indexed", "--known", "--ranges")
FILE_OPTIONS = (*BY_OPTION, *WITH_LABEL, "--url-file", "--file", "--test-file", "--urls", "--indexed", "--inspection", "--proposed", "--findings", "--previous", "--update", "--changes",
                "--performance-table", "--weights", "--csv", "--input", "--data")

SOURCES = {"--crawl", "--url", "--url-file", "--html", "--site", "--sitemap", "--file", "--input", "--origin", "--map", "--ip", "--csv", "--findings", "--before", "--rendered-file", "--data", "--fact-sheet"}


def respond(url, method):
    """A small shop on every host."""
    parts = urlsplit(url)
    base = f"{parts.scheme}://{parts.netloc}"
    canonical = f"{base}{parts.path}"
    routes = {
        "/": html(page("Home", canonical=canonical, body=links("/shop/", "/shop/?sort=price", "/old", "/missing"))), "/shop/": html(page("Shop", canonical=canonical, body=links("/shop/boot/", "/"))),
        "/shop/boot/": html(page("Boot", canonical=canonical, body=links("/shop/"))), "/old": (301, {"Location": "/shop/"}, b""), "/missing": html(page("Not found"), 404),
        "/robots.txt": (200, {"Content-Type": "text/plain"}, f"User-agent: *\nDisallow: /cart\n\nSitemap: {base}/sitemap.xml\n".encode()),
        "/sitemap.xml": (200, {"Content-Type": "application/xml"}, ('<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                                                                    f"<url><loc>{base}/</loc></url><url><loc>{base}/shop/</loc></url></urlset>").encode())}
    status, headers, body = routes.get(parts.path, html(page(parts.path, canonical=canonical)))
    return status, headers, b"" if method == "HEAD" else body


def simulated_request(_client, requested, url, method, _headers):
    status, headers, body = respond(url, method)
    return FetchResult(requested, url, status=status, headers=list(headers.items()), body=body, elapsed_ms=20)


def simulated_api(url, body, *_args, **_kwargs):
    if "searchAnalytics" in url:
        return {"rows": [{"keys": ["https://example.com/"] * len(body["dimensions"]), "clicks": 5, "impressions": 90, "ctr": 0.05, "position": 4.2}]}
    return json.loads((DATA / "url-inspection-response.json").read_text(encoding="utf-8"))


def example(file):
    return json.loads((DATA / file).read_text(encoding="utf-8"))


def help_examples():
    for script in ALL_SCRIPTS:
        for line in load_script(script).EXAMPLES.splitlines():
            words = shlex.split(line, comments=True)
            if words and words[0].endswith(".py"):
                yield f"help of {script}", script, words[1:]


def inline_commands(path):
    """Commands inside a sentence. Fragments that show an option but no input are left out."""
    by_name = {Path(script).name: script for script in ALL_SCRIPTS}
    for span in re.findall(r"`((?:scripts/)?[\w/-]+\.py --[^`\n]+)`", prose(path)):
        words = shlex.split(span)
        script = by_name.get(Path(words[0]).name)
        if script and SOURCES & set(words) and parse_only(script, words[1:]) is None:
            yield script, words[1:]


def every_command():
    seen = set()
    documented = [(name(path), script, arguments) for path in DOCS for script, arguments in [*documented_commands(path), *inline_commands(path)]]
    for place, script, arguments in [*documented, *help_examples()]:
        key = (script, *arguments)
        if key not in seen and not any("<" in value or "\u2026" in value for value in arguments):
            seen.add(key)
            yield place, script, arguments


class DocumentedCommandTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.home, cls.folder = os.getcwd(), tempfile.TemporaryDirectory()
        os.chdir(cls.folder.name)
        cls.patches = [
            mock.patch.object(HttpClient, "_request_once", simulated_request), mock.patch.object(HttpClient, "address_problem", return_value=None), mock.patch.object(Throttle, "wait"),
            mock.patch.object(gsc, "post_json", simulated_api), mock.patch.object(gsc.time, "sleep"), mock.patch.object(logs, "_download", return_value=example("googlebot-ranges.json")),
            mock.patch.object(logs, "verify_dns", return_value=("verified", "crawl-66-249-66-1.googlebot.com")),
            mock.patch.dict(os.environ, {name: "test:test" for name in ("GSC_ACCESS_TOKEN", "CRUX_API_KEY", "PSI_API_KEY", "STAGING_LOGIN")})]
        rendering, psi, crux = (load_script(f"{name}.py") for name in ("rendering/compare_rendered", "performance/psi_report", "performance/crux_report"))
        cls.patches += [mock.patch.object(rendering, "find_browser", return_value="browser"), mock.patch.object(rendering, "render", lambda url, *_, **__: respond(url, "GET")[2].decode()),
                        mock.patch.object(psi, "fetch_psi", return_value=example("psi-response.json")),
                        mock.patch.object(crux, "fetch_crux", lambda _target, _scope, _form, _key, history=False: example("crux-history-response.json" if history else "crux-response.json"))]
        for patch in cls.patches:
            patch.start()
        cls.run_script("run_audit.py", ["--url", "https://example.com", "--out-dir", "template"])

    @classmethod
    def tearDownClass(cls):
        for patch in cls.patches:
            patch.stop()
        # The log handler of the last script may hold a file open.
        for handler in list(logging.getLogger("tseo").handlers):
            handler.close()
            logging.getLogger("tseo").removeHandler(handler)
        os.chdir(cls.home)
        cls.folder.cleanup()

    @staticmethod
    def run_script(script, arguments):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            try:
                return load_script(script).main(arguments), output.getvalue()
            except SystemExit as stop:
                return stop.code, output.getvalue()

    def write_file(self, option, target, script):
        """Create a file a command reads, unless an earlier command left one there."""
        file = Path(target)
        if file.exists() or "*" in target:
            return
        file.parent.mkdir(parents=True, exist_ok=True)
        if option in ("--findings", "--previous"):
            shutil.copy("template/findings.json", file)
        elif option == "--inspection":
            self.run_script("gsc/inspect_urls.py", ["--site", "sc-domain:example.com", "--url", "https://example.com/", "--out", str(file)])
        elif option == "--update":
            file.write_text(json.dumps({"TSA-001": {"effort": "low"}}), encoding="utf-8")
        elif option == "--changes":
            file.write_text("url,field,before,after,change\nhttps://example.com/,title,a,,regression\n", encoding="utf-8")
        elif option == "--performance-table":
            file.write_text("page,LCP\n/,2.1 s\n", encoding="utf-8")
        elif option == "--weights":
            file.write_text(json.dumps({"search_impact": 0.6}), encoding="utf-8")
        elif option == "--proposed" or (option == "--file" and script.startswith("robots/")):
            file.write_text("User-agent: *\nDisallow: /cart\n", encoding="utf-8")
        elif option == "--file" and script.startswith("sitemap/"):
            file.write_bytes(respond("https://example.com/sitemap.xml", "GET")[2])
        elif option == "--csv":
            file.write_text("ip,user_agent\n66.249.66.1,Googlebot/2.1\n", encoding="utf-8")
        elif option == "--input":
            shutil.copy(DATA / ("psi-response.json" if "psi" in script else "crux-history-response.json" if "history" in target else "crux-response.json"), file)
        elif option == "--data":
            shutil.copy(DATA / ("schema-products.csv" if file.suffix == ".csv" else "schema-product.json"), file)
        elif option in BY_OPTION:
            shutil.copy(DATA / BY_OPTION[option], file)
        else:
            file.write_text(("url\n" if file.suffix == ".csv" else "") + URL_LIST, encoding="utf-8")

    def prepare(self, script, arguments):
        """Create the files and folders a command reads. Output folders become new ones."""
        prepared, option = [], ""
        for value in arguments:
            if value.startswith("--"):
                option, _, inline = value.partition("=")
                if inline and option in FILE_OPTIONS:
                    self.write_file(option, inline, script)
            elif option == "--out-dir":
                value = f"new/{len(list(Path('new').glob('*'))) if Path('new').is_dir() else 0}"
                Path(value).mkdir(parents=True)
            elif option in ("--crawl", "--before", "--after"):
                if value.endswith(".csv"):
                    Path(value).write_text("Address,Status Code,Title 1,Content Type\nhttps://example.com/,200,Home,text/html\n", encoding="utf-8")
                elif not (Path(value) / "crawl.json").exists():
                    shutil.copytree("template", value, dirs_exist_ok=True)
            elif option in FILE_OPTIONS:
                self.write_file(option, value.partition("=")[2] if option in WITH_LABEL else value, script)
            elif not option and script == "logs/analyze_logs.py":
                content = (DATA / "access.log").read_bytes()
                Path(value.replace("*", "1")).parent.mkdir(parents=True, exist_ok=True)
                Path(value.replace("*", "1")).write_bytes(gzip.compress(content) if value.endswith(".gz") else content)
            prepared.append(value)
        return prepared

    def test_every_command_runs(self):
        count, scripts = 0, set()
        for place, script, arguments in every_command():
            count += 1
            scripts.add(script)
            with self.subTest(f"{place}: {script} {' '.join(arguments)}"):
                code, output = self.run_script(script, self.prepare(script, arguments))
                self.assertIn(code, (0, 1), output[-800:])
                self.assertIsNone(re.search("Traceback", output))
        self.assertGreater(count, 180)
        self.assertEqual(sorted(set(ALL_SCRIPTS) - scripts), [])

    def test_one_file_per_rendered_page(self):
        code, output = self.run_script("rendering/compare_rendered.py", ["--url", "https://example.com/", "--url", "https://example.com/shop/boot/", "--save-dom", "saved"])
        self.assertEqual(code, 0, output)
        self.assertEqual(sorted(path.name for path in Path("saved").iterdir()), ["001-home.html", "002-shop-boot.html"])


if __name__ == "__main__":
    unittest.main()
