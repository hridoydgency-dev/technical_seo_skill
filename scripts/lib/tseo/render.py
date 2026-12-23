"""Raw HTML versus rendered DOM, and responses to different user agents.

Rendering uses an installed Chrome, Edge or Chromium in headless mode with a throwaway
profile. That approximates Google's renderer; only the URL Inspection tool shows what
Google itself rendered.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .common import InputError, ToolError
from .issues import make_issue
from .records import NEAR_DUPLICATE_BITS, effective_canonical, hamming, robots_directives
from .structured_data import parse_page

Rows = List[Dict[str, Any]]

BROWSER_VARIABLE = "TSEO_BROWSER"
# Simulated time for scripts, timers and requests. Slow applications may need more.
DEFAULT_BUDGET_MS = 10_000
# Phone width, and tall enough that content loading on visibility appears without scrolling.
WINDOW = "412,10000"
# Below this share of the rendered words in the raw HTML, the page depends on JavaScript.
DEPENDENT_SHARE = 0.5


def find_browser(explicit: Optional[str] = None) -> str:
    """Locate a Chromium-based browser: --browser, then TSEO_BROWSER, then the usual places."""
    chosen = explicit or os.environ.get(BROWSER_VARIABLE)
    if chosen:
        located = chosen if Path(chosen).is_file() else shutil.which(chosen)
        if not located:
            raise InputError(f"browser not found: {chosen}")
        return located
    for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "microsoft-edge", "chrome", "msedge"):
        located = shutil.which(name)
        if located:
            return located
    candidates: List[Path] = []
    if sys.platform == "win32":
        for variable in ("ProgramFiles", "ProgramFiles(x86)", "LocalAppData"):
            root = os.environ.get(variable)
            if root:
                candidates += [Path(root) / "Google/Chrome/Application/chrome.exe", Path(root) / "Microsoft/Edge/Application/msedge.exe"]
    elif sys.platform == "darwin":
        candidates = [Path("/Applications") / f"{name}.app/Contents/MacOS/{name}" for name in ("Google Chrome", "Microsoft Edge", "Chromium")]
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    raise InputError(f"no Chrome, Edge or Chromium found. Pass --browser PATH, set {BROWSER_VARIABLE}, or save the rendered HTML from "
                     "DevTools (Elements, copy outerHTML of <html>) and pass it with --rendered-file")


def render(url: str, browser: str, *, user_agent: Optional[str] = None, budget_ms: int = DEFAULT_BUDGET_MS, timeout: float = 90) -> str:
    """Return the serialized DOM after scripts ran."""
    with tempfile.TemporaryDirectory(prefix="tseo-browser-", ignore_cleanup_errors=True) if sys.version_info >= (3, 10) \
            else tempfile.TemporaryDirectory(prefix="tseo-browser-") as profile:
        command = [browser, "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check", "--disable-extensions", "--disable-sync",
                   "--disable-background-networking", "--mute-audio", f"--user-data-dir={profile}", f"--window-size={WINDOW}",
                   f"--virtual-time-budget={budget_ms}", "--dump-dom"]
        if user_agent:
            command.append(f"--user-agent={user_agent}")
        try:
            done = subprocess.run([*command, url], capture_output=True, timeout=timeout)
        except subprocess.TimeoutExpired as exc:
            raise ToolError(f"the browser did not finish within {timeout:g} seconds for {url}") from exc
        except OSError as exc:
            raise ToolError(f"could not start {browser}: {exc}") from exc
    html = done.stdout.decode("utf-8", "replace")
    if "<html" not in html.lower():
        detail = done.stderr.decode("utf-8", "replace").strip().splitlines()
        raise ToolError(f"the browser returned no document for {url} (exit code {done.returncode}; {detail[-1][:200] if detail else 'no message'})")
    return html


def _links(record: Dict[str, Any]) -> List[str]:
    return list(dict.fromkeys(link["url"] for link in record.get("links") or [] if link["url"] and link.get("internal") and not link["noscript"]))


def _schema_types(record: Dict[str, Any]) -> List[str]:
    return sorted({name for item in parse_page(record)["items"] for name in item["types"]})


def summarize(record: Dict[str, Any]) -> Dict[str, Any]:
    """Collect the elements that matter for indexing."""
    return {"title": record.get("title"), "description": record.get("description"), "canonical": effective_canonical(record),
            "robots": sorted(robots_directives(record)["directives"]), "h1": record.get("h1") or [], "lang": record.get("lang"),
            "hreflang": len(record.get("hreflang") or []), "structured data": _schema_types(record), "main content words": record.get("main_word_count") or 0,
            "internal links": len(_links(record)), "images": len(record.get("images") or [])}


def compare_dom(raw: Dict[str, Any], rendered: Dict[str, Any]) -> Tuple[Rows, List[Dict[str, Any]], Dict[str, Any]]:
    """Compare two records of one URL. Returns (rows, issues, details)."""
    url, before, after = raw["url"], summarize(raw), summarize(rendered)
    notes: Dict[str, str] = {}
    directive, content, metadata = [], [], []
    raw_noindex, late_noindex = robots_directives(raw)["noindex"], robots_directives(rendered)["noindex"]
    if raw_noindex and not late_noindex:
        notes["robots"] = "JavaScript removes noindex. Google may skip rendering when the HTML says noindex, so the removal may never be seen."
    elif late_noindex and not raw_noindex:
        notes["robots"] = "JavaScript adds noindex. The page can drop out of the index after rendering."
    if notes.get("robots"):
        directive.append({"url": url, "observed": notes["robots"], "expected": "the same robots directives before and after rendering"})
    if before["canonical"] != after["canonical"]:
        if before["canonical"] and after["canonical"]:
            notes["canonical"] = "JavaScript changes the canonical. Google asks for one value that does not change."
            directive.append({"url": url, "observed": f"canonical {before['canonical']} becomes {after['canonical']}", "expected": "one canonical in the HTML"})
        else:
            notes["canonical"] = "Set only after rendering. Prefer the HTML response." if after["canonical"] else "Removed or invalidated by JavaScript."
            metadata.append({"url": url, "observed": f"canonical: {before['canonical'] or 'none'} in HTML, {after['canonical'] or 'none'} after rendering", "expected": "the canonical in the HTML response"})
    for name in ("title", "description", "h1", "hreflang", "structured data"):
        if before[name] != after[name]:
            notes[name] = "Only present after rendering." if not before[name] else "Lost after rendering." if not after[name] else "Changed by JavaScript."
            metadata.append({"url": url, "observed": f"{name}: {str(before[name] or 'none')[:80]} in HTML, {str(after[name] or 'none')[:80]} after rendering", "expected": f"the final {name} in the HTML response"})
    words_before, words_after = before["main content words"], after["main content words"]
    if words_after >= 50 and words_before < DEPENDENT_SHARE * words_after:
        notes["main content words"] = "Most of the content depends on JavaScript."
        content.append({"url": url, "observed": f"{words_before} words in the HTML, {words_after} after rendering", "expected": "main content in the HTML response"})
    links_before, links_after = _links(raw), _links(rendered)
    only_rendered = [link for link in links_after if link not in set(links_before)]
    if only_rendered and len(only_rendered) >= 0.5 * len(links_after):
        notes["internal links"] = "Most internal links exist only after rendering."
        content.append({"url": url, "observed": f"{len(only_rendered)} of {len(links_after)} internal links only after rendering, for example {only_rendered[0]}", "expected": "navigation links in the HTML response"})
    rows = [{"element": name, "raw_html": before[name], "rendered_dom": after[name], "same": before[name] == after[name], "note": notes.get(name)} for name in before]
    issues = [make_issue(code, [url], total=1, evidence=found, source="raw HTML and rendered DOM") for code, found in
              (("render_directive_changed", directive), ("render_content_dependent", content), ("render_metadata_changed", metadata)) if found]
    return rows, issues, {"links_only_after_rendering": only_rendered, "links_removed_by_rendering": [link for link in links_before if link not in set(links_after)]}


def compare_agents(records: Dict[str, Dict[str, Any]], baseline: str) -> Tuple[Rows, List[Dict[str, Any]]]:
    """Compare one URL fetched with several user agents against the baseline browser."""
    base = records[baseline]
    rows, evidence = [], []
    for name, record in records.items():
        differences = []
        if record.get("status") != base.get("status"):
            differences.append(f"status {record.get('status') or (record.get('error') or {}).get('type')} instead of {base.get('status')}")
        for label, value, other in (("redirect", record.get("redirect_to"), base.get("redirect_to")), ("title", record.get("title"), base.get("title")),
                                    ("canonical", effective_canonical(record), effective_canonical(base)),
                                    ("noindex", robots_directives(record)["noindex"], robots_directives(base)["noindex"])):
            if value != other and record.get("status") == base.get("status"):
                differences.append(f"{label}: {str(value)[:80]} instead of {str(other)[:80]}")
        if record.get("simhash") and base.get("simhash"):
            distance = hamming(record["simhash"], base["simhash"])
            if distance > NEAR_DUPLICATE_BITS:
                differences.append(f"main text differs ({distance} of 64 hash bits)")
        rows.append({"user_agent": name, "status": record.get("status"), "redirect_to": record.get("redirect_to"), "title": record.get("title"),
                     "words": record.get("main_word_count"), "internal_links": len(_links(record)), "differences": differences if name != baseline else ["(baseline)"]})
        if differences and name != baseline:
            evidence.append({"url": base["url"], "observed": f"{name}: " + "; ".join(differences), "expected": f"the same response as {baseline}"})
    issues = [make_issue("user_agent_difference", [base["url"]], total=1, evidence=evidence, source="requests with different user agents")] if evidence else []
    return rows, issues

