"""Findings files and the five report types.

Reports are generated from a findings file, never from memory, so every statement can be
traced to evidence. Observations, hypotheses and estimates carry different labels.
"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any, Callable, Collection, Dict, List, Optional, Sequence, Tuple
from urllib.parse import urlsplit

from .common import InputError, md_escape, md_table, read_text_file, trim_evidence, utc_now
from .compare import compare_findings
from .issues import EVIDENCE_CLASSES, LEVELS, PRIORITIES, rank

Rows = List[Dict[str, Any]]

SCHEMA = "tseo-findings/1"
LABELS = {"critical": "Critical", "high": "High", "medium": "Medium", "low": "Low", "needs_data": "Needs data"}
IMPLICATIONS = {
    "indexability": "Pages may be missing from search results.", "canonical": "Google may show a different page than intended, or merge pages that should stand alone.",
    "status": "Visitors and crawlers hit errors instead of pages.", "redirects": "Old addresses lose value or load slowly.",
    "robots": "Search engines may be shut out of content, or shown less than intended.", "links": "Important pages are harder to find for visitors and crawlers.",
    "sitemap": "Search engines get an unreliable list of the site's pages.", "content": "Pages compete with copies of themselves or give little reason to be indexed.",
    "structured-data": "Rich results may be missing.", "international": "Visitors may land on the wrong language or country version.",
    "performance": "Real visitors wait longer or see content jump.", "security": "Browsers may warn visitors, and trust suffers.",
    "metadata": "Results in search describe pages poorly.", "rendering": "Content may be indexed late or not at all.",
    "search-console": "Google's view of the site differs from what is intended.", "regression": "A recent change removed something that worked.",
    "migration": "Traffic from old addresses is at risk.", "logs": "Search engines meet problems while crawling.", "urls": "Duplicate addresses dilute signals and use up crawling.",
    "images": "Images are less accessible and harder to find.",
}
# Where the text of the category would mislead.
SPECIAL_IMPLICATIONS = {
    "host_not_consolidated": "Visitors and search engines meet the same site at several addresses, which splits its signals.",
    "redirect_https_to_http": "Visitors are sent from the secure site to an insecure address.",
}
COMPONENTS = {
    "status": "Application or web server", "redirects": "Web server, CDN or redirect plugin", "robots": "robots.txt", "indexability": "Template or SEO plugin",
    "canonical": "Template or SEO plugin", "metadata": "Template or CMS fields", "content": "Content and templates", "images": "Templates and media library",
    "structured-data": "Template, plugin or structured data generator", "international": "Template or multilingual plugin", "urls": "Router, server rules and templates",
    "links": "Navigation and templates", "security": "Web server or CDN", "sitemap": "Sitemap generator", "search-console": "Depends on the root cause",
    "regression": "The release that changed it", "logs": "Server, CDN or firewall", "performance": "Front end, server or CDN", "rendering": "Front-end framework", "migration": "Redirect rules",
}


# --------------------------------------------------------------------------- findings files

def build_findings(site: str, audit_type: str, issues: Sequence[Dict[str, Any]], **extra: Any) -> Dict[str, Any]:
    """Assemble a findings file. Issues get stable IDs in priority order."""
    numbered = [{"id": f"TSA-{number:03d}", **issue} for number, issue in enumerate(trim_evidence(issues), start=1)]
    return {"schema": SCHEMA, "site": site, "audit_type": audit_type, "generated_at": utc_now(), "summary": extra.pop("summary", {}), "issues": numbered,
            "data_sources": extra.pop("data_sources", []), "limitations": extra.pop("limitations", []), "errors": extra.pop("errors", []), **extra}


# The data source each script stands for, so combined findings say what was used.
TOOL_SOURCES = {
    "compare_crawl_gsc": "Search Console", "inspect_urls": "Search Console", "psi_report": "Field performance data", "crux_report": "Field performance data",
    "analyze_logs": "Access logs", "compare_rendered": "Rendered DOM", "compare_crawls": "Earlier crawl",
}


def from_script_output(data: Dict[str, Any]) -> Dict[str, Any]:
    """Turn the JSON output of another script into a findings file."""
    urls = [url for issue in data.get("issues") or [] for url in issue.get("affected_urls") or []]
    site = (data.get("inputs") or {}).get("site") or ("{0.scheme}://{0.netloc}/".format(urlsplit(urls[0])) if urls else "not stated")
    source = {"name": TOOL_SOURCES.get(data["tool"], data["tool"]), "status": "used", "detail": f"{data['tool']}, {data.get('generated_at')}"}
    return {**build_findings(site, data["tool"], data.get("issues") or [], data_sources=[source], limitations=data.get("limitations") or [], errors=data.get("errors") or []),
            "generated_at": data.get("generated_at")}


def combine_findings(files: Sequence[Dict[str, Any]], issues: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Join several findings files. Issues of the first file keep their IDs, so references to them stay valid."""
    main = files[0]
    own = {issue["code"]: issue["id"] for issue in main["issues"]}
    number = max([int(name[4:]) for name in own.values() if name.startswith("TSA-") and name[4:].isdigit()] or [0])
    numbered = []
    for issue in issues:
        if issue["code"] not in own:
            number += 1
        numbered.append({**issue, "id": own.get(issue["code"], f"TSA-{number:03d}")})
    sources: Dict[str, Dict[str, Any]] = {}
    for item in (item for data in files for item in data.get("data_sources") or []):
        if sources.get(item["name"], {}).get("status") != "used":
            sources[item["name"]] = item
    return build_findings(main["site"], main.get("audit_type") or "combined", numbered, summary=main.get("summary") or {}, data_sources=list(sources.values()),
                          limitations=list(dict.fromkeys(note for data in files for note in data.get("limitations") or [])),
                          errors=[error for data in files for error in data.get("errors") or []])


def missing_data(data: Dict[str, Any]) -> List[str]:
    """Say which sources nobody supplied, so silence is not mistaken for a clean result."""
    return [f"Not supplied: {item['name']} ({item.get('detail') or 'what it would show is unknown'})."
            for item in data.get("data_sources") or [] if item.get("status") == "not supplied"]


def validate_findings(data: Any) -> List[str]:
    """Return rule violations. A verified claim without evidence is one of them."""
    if not isinstance(data, dict) or not isinstance(data.get("issues"), list):
        return ["the file must be a JSON object with an 'issues' list"]
    problems = [f"missing field: {name}" for name in ("site", "generated_at") if not data.get(name)]
    seen: Counter = Counter()
    for number, issue in enumerate(data["issues"], start=1):
        label = f"issue {issue.get('id') or number}" if isinstance(issue, dict) else f"issue {number}"
        if not isinstance(issue, dict):
            problems.append(f"{label}: not an object")
            continue
        seen[issue.get("id")] += 1
        problems.extend(f"{label}: missing {name}" for name in ("title", "evidence_class", "recommendation") if not issue.get(name))
        kind = issue.get("evidence_class")
        if kind and kind not in EVIDENCE_CLASSES:
            problems.append(f"{label}: unknown evidence_class {kind!r}; use {', '.join(EVIDENCE_CLASSES)}")
        if kind in ("verified", "strongly_supported") and not issue.get("evidence"):
            problems.append(f"{label}: {kind} needs at least one evidence entry")
        for item in issue.get("evidence") or []:
            if not isinstance(item, dict) or not item.get("observed"):
                problems.append(f"{label}: every evidence entry needs an 'observed' value")
                break
        cause = issue.get("root_cause") or {}
        if not isinstance(cause, dict) or cause.get("status", "hypothesis") not in ("hypothesis", "confirmed"):
            problems.append(f"{label}: root_cause.status must be hypothesis or confirmed")
        elif cause.get("status") == "confirmed" and not (cause.get("text") and cause.get("confirmed_by")):
            problems.append(f"{label}: a confirmed root cause needs text and confirmed_by (how it was confirmed)")
    problems.extend(f"duplicate issue id: {name}" for name, count in seen.items() if name and count > 1)
    return problems


# What an investigation may write into an issue. Counts and URLs stay as they were measured.
UPDATABLE = ("root_cause", "evidence", "evidence_class", "detail", "component", "implementation", "recommendation", "validation",
             "effort", "risk", "status", "business_importance", "dependencies", "owner", "due")
ALLOWED_VALUES = {"status": ("open", "resolved", "accepted"), "effort": tuple(LEVELS), "risk": tuple(LEVELS), "business_importance": (1, 2, 3, 4, 5)}


def apply_updates(issues: Rows, path: str, ids: Dict[str, str]) -> Rows:
    """Write the results of an investigation into the issues.

    The file maps an issue code, or an ID listed in ``ids``, to the fields to change.
    """
    try:
        updates = json.loads(read_text_file(path))
    except json.JSONDecodeError as exc:
        raise InputError(f"cannot read updates from {path}: {exc}") from exc
    if not isinstance(updates, dict) or not all(isinstance(fields, dict) for fields in updates.values()):
        raise InputError(f"{path} must map an issue ID or code to the fields to change")
    changed = {issue["code"]: dict(issue) for issue in issues}
    for name, fields in updates.items():
        issue = changed.get(ids.get(name, name))
        if issue is None:
            raise InputError(f"{path}: there is no issue {name!r}. Known: {', '.join([*ids, *changed])}")
        unknown = sorted(set(fields) - set(UPDATABLE))
        if unknown:
            raise InputError(f"{path}, {name}: cannot change {', '.join(unknown)}. Allowed: {', '.join(UPDATABLE)}")
        for field, allowed in ALLOWED_VALUES.items():
            if field in fields and fields[field] not in allowed:
                raise InputError(f"{path}, {name}: {field} must be one of {', '.join(map(str, allowed))}")
        for field in ("root_cause", "evidence"):
            if field in fields and not isinstance(fields[field], dict if field == "root_cause" else list):
                raise InputError(f"{path}, {name}: {field} must be {'an object' if field == 'root_cause' else 'a list'}")
        issue.update({key: value for key, value in fields.items() if key not in ("root_cause", "evidence")})
        if "root_cause" in fields:
            issue["root_cause"] = {**(issue.get("root_cause") or {}), **fields["root_cause"]}
        if "evidence" in fields:
            issue["evidence"] = [*fields["evidence"], *(issue.get("evidence") or [])]
        if "business_importance" in fields:
            issue["importance_known"] = True
    problems = validate_findings({"site": "-", "generated_at": "-", "issues": [{**issue, "id": issue["code"]} for issue in changed.values()]})
    if problems:
        raise InputError(f"{path} leads to an invalid findings file:\n  " + "\n  ".join(problems[:20]))
    return list(changed.values())


def load_findings(path: str) -> Dict[str, Any]:
    """Read, validate and score a findings file."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as exc:
        raise InputError(f"cannot read findings from {path}: {exc}") from exc
    if isinstance(data, dict) and data.get("tool") and "site" not in data and isinstance(data.get("issues"), list):
        data = from_script_output(data)
    problems = validate_findings(data)
    if problems:
        raise InputError(f"{path} is not a valid findings file:\n  " + "\n  ".join(problems[:20]))
    for number, issue in enumerate(data["issues"], start=1):
        issue.setdefault("id", f"TSA-{number:03d}")
        issue.setdefault("affected_count", len(issue.get("affected_urls") or []))
        issue.setdefault("category", "other")
        issue.setdefault("code", issue["title"].lower().replace(" ", "_")[:60])
        for name, value in (("affected_urls", []), ("affected_total", None), ("evidence", []), ("scope", {}), ("source", "manual check"), ("detail", None)):
            issue.setdefault(name, value)
    if any("priority" not in issue for issue in data["issues"]):
        data["issues"] = rank(data["issues"])
    return data


def register_rows(issues: Sequence[Dict[str, Any]]) -> Rows:
    """Rows for the issue register (CSV)."""
    names = {issue.get("code"): issue.get("id") for issue in issues}
    return [{
        "id": issue.get("id"), "priority": LABELS[issue["priority"]], "severity": issue.get("severity"), "score": issue.get("score"), "title": issue["title"], "category": issue["category"],
        "evidence_class": EVIDENCE_CLASSES[issue["evidence_class"]]["label"], "affected_urls": issue["affected_count"], "checked_urls": issue.get("affected_total"),
        "pattern": (issue.get("scope") or {}).get("text"), "example_urls": (issue.get("affected_urls") or [])[:5], "observed": _first_evidence(issue),
        "root_cause_status": (issue.get("root_cause") or {}).get("status"), "root_cause": _cause_text(issue), "recommendation": issue["recommendation"],
        "effort": issue.get("effort"), "risk": issue.get("risk"), "dependencies": [names.get(code) or code for code in issue.get("dependencies") or []], "validation": issue.get("validation"), "source": issue.get("source"), "reference": issue.get("reference"),
        "owner": issue.get("owner", ""), "status": issue.get("status", "open"), "due": issue.get("due", ""),
    } for issue in issues]


# --------------------------------------------------------------------------- shared text

def _first_evidence(issue: Dict[str, Any]) -> Optional[str]:
    evidence = issue.get("evidence") or []
    return str(evidence[0].get("observed")) if evidence else None


def _cause_text(issue: Dict[str, Any]) -> str:
    cause = issue.get("root_cause") or {}
    return cause.get("text") or "; ".join(cause.get("candidates") or []) or "not yet investigated"


def _reach(issue: Dict[str, Any]) -> str:
    if (issue.get("scope") or {}).get("kind") == "site":
        return "whole site"
    count, total = issue["affected_count"], issue.get("affected_total")
    text = (f"{count} of {total} checked" if total and total >= count else f"{count}") + " URLs"
    return text + (", selected by hand" if issue.get("sample") else "")


def _header(title: str, data: Dict[str, Any]) -> List[str]:
    lines = [f"# {title}", "", f"**Site:** {data['site']}  ", f"**Data collected:** {data['generated_at']}  "]
    summary = data.get("summary") or {}
    if summary.get("urls_crawled"):
        lines.append(f"**URLs crawled:** {summary['urls_crawled']}" + ("" if summary.get("crawl_complete", True) else " (crawl incomplete)") + "  ")
    return lines + [""]


def _sources(data: Dict[str, Any]) -> List[str]:
    if not data.get("data_sources"):
        return []
    return ["## Data sources", "", md_table(data["data_sources"], ["name", "status", "detail"]), ""]


def _limits(data: Dict[str, Any], title: str = "## Limits of this analysis") -> List[str]:
    lines = [title, ""]
    lines += [f"- {item}" for item in [*(data.get("limitations") or []), *missing_data(data)]]
    lines += [f"- Could not be checked: {md_escape(item['subject'])} ({md_escape(item['message'])})" for item in (data.get("errors") or [])[:10]]
    lines.append("- Priorities are estimates from a documented scoring rule, not measurements of ranking effect.")
    return lines + [""]


def _split(issues: Sequence[Dict[str, Any]]) -> Dict[str, Rows]:
    groups: Dict[str, Rows] = {name: [] for name in PRIORITIES}
    for issue in issues:
        if issue.get("status") not in ("resolved", "accepted"):
            groups[issue["priority"]].append(issue)
    return groups


def _stage(issue: Dict[str, Any]) -> str:
    if issue["priority"] == "critical" or (issue["priority"] == "high" and issue.get("effort") != "high"):
        return "Now"
    if issue["priority"] == "high" or (issue["priority"] == "medium" and issue.get("effort") == "low"):
        return "Next"
    return "Later"


# --------------------------------------------------------------------------- report types

def executive(data: Dict[str, Any]) -> str:
    """Decision summary for people who will not read the full audit."""
    groups = _split(data["issues"])
    ranked = groups["critical"] + groups["high"] + groups["medium"] + groups["low"]
    counts = ", ".join(f"{len(groups[name])} {LABELS[name].lower()}" for name in ("critical", "high", "medium", "low"))
    summary = data.get("summary") or {}
    lines = _header("Technical SEO: executive summary", data) + ["## Overall findings", "", f"- {len(ranked)} open issue types: {counts}."]
    if summary.get("html_pages"):
        share = summary["indexable_pages"] / summary["html_pages"]
        lines.append(f"- {summary['indexable_pages']} of {summary['html_pages']} pages that load ({share:.0%}) can technically be indexed. Whether Google has indexed them is a separate question"
                     + (" that this data answers only in part." if any(item.get("name") == "Search Console" and item.get("status") == "used" for item in data.get("data_sources") or [])
                        else " that needs Search Console."))
    if not groups["critical"]:
        lines.append("- Nothing was found that blocks the whole site from search.")
    lines += ["", "## Top problems", ""]
    for number, issue in enumerate(ranked[:5], start=1):
        lines += [f"{number}. **{issue['title']}** ({LABELS[issue['priority']]}, {_reach(issue)}, {EVIDENCE_CLASSES[issue['evidence_class']]['label'].lower()})  ",
                  f"   {issue.get('why') or ''} {_scope_note(issue)}".rstrip()]
    if not ranked:
        lines.append("No open issues in the checked area.")
    implications = dict.fromkeys(_implication(issue) for issue in ranked if issue["priority"] in ("critical", "high", "medium"))
    lines += ["", "## What this means for the business", ""]
    lines += [f"- {text}" for text in implications if text] or ["- No significant technical risk was found in the checked area."]
    lines.append("- This analysis does not forecast traffic or rankings. Technical fixes remove obstacles; they do not guarantee indexing or positions.")
    urgent = groups["critical"] + groups["high"]
    lines += ["", "## Critical recommendations", ""]
    lines += [f"- **{issue['title']}:** {issue['recommendation']}" for issue in urgent[:7]] or ["- No urgent action is needed."]
    lines += ["", "## Implementation roadmap", "", "Order is an estimate based on priority, effort and risk.", ""]
    roadmap = [{"stage": _stage(issue), "issue": issue["title"], "priority": LABELS[issue["priority"]], "effort": issue.get("effort"), "risk": issue.get("risk")} for issue in ranked]
    roadmap.sort(key=lambda row: ("Now", "Next", "Later").index(row["stage"]))
    lines += [md_table(roadmap[:20], ["stage", "issue", "priority", "effort", "risk"]), ""]
    if groups["needs_data"]:
        lines += ["## Questions this data cannot answer", ""] + [f"- **{issue['title']}:** {issue['recommendation']}" for issue in groups["needs_data"]] + [""]
    return "\n".join(lines + _sources(data) + _limits(data))


def _implication(issue: Dict[str, Any]) -> Optional[str]:
    return SPECIAL_IMPLICATIONS.get(issue["code"]) or IMPLICATIONS.get(issue["category"])


def _scope_note(issue: Dict[str, Any]) -> str:
    scope = issue.get("scope") or {}
    if scope.get("kind") == "sitewide":
        return "It affects almost every checked page, which points to one shared cause."
    if scope.get("kind") in ("template", "directory"):
        return f"Most affected pages follow the pattern `{scope['pattern']}`, which points to one shared cause."
    return ""


def detailed(data: Dict[str, Any]) -> str:
    """Complete audit with evidence for every issue."""
    lines = _header("Technical SEO audit", data) + _sources(data)
    lines += ["## Issue overview", "", md_table([{"id": issue.get("id"), "priority": LABELS[issue["priority"]], "issue": issue["title"], "urls": _reach(issue),
                                                  "evidence": EVIDENCE_CLASSES[issue["evidence_class"]]["label"], "effort": issue.get("effort")} for issue in data["issues"]],
                                                ["id", "priority", "issue", "urls", "evidence", "effort"]), ""]
    states = (data.get("summary") or {}).get("states")
    if states:
        lines += ["## Indexability of crawled URLs", "", md_table([{"state": name.replace("_", " "), "urls": count} for name, count in states.items()], ["state", "urls"]), ""]
    lines += ["## Issues in detail", ""]
    names = _names(data["issues"])
    for issue in data["issues"]:
        lines += _issue_section(issue, names)
    return "\n".join(lines + _limits(data))


def _importance(issue: Dict[str, Any]) -> str:
    level = issue.get("business_importance")
    if not level:
        return "Importance of the affected pages: unknown."
    return f"Importance of the affected pages: {level}/5" + ("." if issue.get("importance_known") else " (assumed, because no importance was supplied for them).")


def _names(issues: Sequence[Dict[str, Any]]) -> Dict[str, str]:
    return {issue["code"]: f"{issue.get('id')} {issue['title']}" for issue in issues}


def _first(issue: Dict[str, Any], names: Dict[str, str]) -> List[str]:
    """Name the issues to fix before this one."""
    before = [names.get(code, code) for code in issue.get("dependencies") or []]
    return [f"- **Fix first:** {'; '.join(before)}"] if before else []


def _issue_section(issue: Dict[str, Any], names: Dict[str, str]) -> List[str]:
    cause = issue.get("root_cause") or {}
    status = cause.get("status", "hypothesis")
    lines = [f"### {issue.get('id') or ''} {issue['title']}".replace("  ", " "), "",
             f"- **Priority:** {LABELS[issue['priority']]}" + (f" (score {issue['score']}: {issue.get('priority_reason')})" if issue.get("score") is not None else f" ({issue.get('priority_reason')})"),
             f"- **Evidence:** {EVIDENCE_CLASSES[issue['evidence_class']]['label']}, source: {issue.get('source') or 'not stated'}",
             f"- **Affected:** {_reach(issue)}. {(issue.get('scope') or {}).get('text') or ''}".rstrip(),
             f"- **Severity:** {issue.get('severity') or 'not rated'}. **Effort:** {issue.get('effort') or 'not estimated'}. **Risk of the change:** {issue.get('risk') or 'not estimated'}.",
             f"- **Business impact (estimate):** {_implication(issue) or 'Depends on the affected pages.'} {_importance(issue)}",
             *_first(issue, names), f"- **Status:** {issue.get('status', 'open')}", ""]
    if issue.get("why"):
        lines += [f"**Why it matters.** {issue['why']}", ""]
    if issue.get("detail"):
        lines += [f"**Observed.** {issue['detail']}", ""]
    evidence = issue.get("evidence") or []
    if evidence:
        shown = evidence[:8]
        lines += [md_table(shown, ["url", "observed", "expected"]), ""]
        if issue["affected_count"] > len(shown):
            lines += [f"_{len(shown)} example{'s' if len(shown) > 1 else ''} for {issue['affected_count']} affected URLs. The findings file lists them._", ""]
    if status == "confirmed":
        lines += [f"**Root cause (confirmed).** {cause['text']} Confirmed by: {cause['confirmed_by']}", ""]
    elif cause.get("text"):
        lines += [f"**Root cause (hypothesis).** {cause['text']}", ""]
    elif cause.get("candidates"):
        lines += ["**Possible root causes (hypotheses to test).** " + "; ".join(cause["candidates"]) + ".", ""]
    lines += [f"**Recommendation.** {issue['recommendation']}", ""]
    if issue.get("validation"):
        lines += [f"**Validation.** {issue['validation']}", ""]
    return lines


def developer(data: Dict[str, Any], minimum: str = "low") -> str:
    """One ticket per issue, written for the person who implements it."""
    limit = PRIORITIES.index(minimum)
    chosen = [issue for issue in data["issues"] if PRIORITIES.index(issue["priority"]) <= limit and issue.get("status") not in ("resolved", "accepted")]
    lines = _header("Developer implementation report", data)
    lines += ["Review each ticket against the existing code before changing anything. Test on staging, keep a backup, and deploy only after approval.", ""]
    names = _names(data["issues"])
    for issue in chosen:
        evidence = (issue.get("evidence") or [{}])[0]
        status = (issue.get("root_cause") or {}).get("status", "hypothesis")
        lines += [f"## {issue.get('id') or ''} {issue['title']}".replace("  ", " "), "",
                  f"**Requirement.** {issue['recommendation']}", "", f"- **Priority:** {LABELS[issue['priority']]}. **Effort:** {issue.get('effort')}. **Risk:** {issue.get('risk')}.",
                  f"- **Component:** {issue.get('component') or COMPONENTS.get(issue['category'], 'to be identified')}",
                  f"- **Affected:** {_reach(issue)}. {(issue.get('scope') or {}).get('text') or ''}".rstrip(),
                  f"- **Current behaviour (observed):** {evidence.get('observed') or 'see the audit'}", f"- **Expected behaviour:** {evidence.get('expected') or 'see the requirement'}",
                  f"- **Example:** {evidence.get('url') or 'none recorded'}", f"- **Root cause ({status}):** {_cause_text(issue)}",
                  *_first(issue, names), ""]
        if issue.get("implementation"):
            lines += ["**Implementation guidance.**", "", str(issue["implementation"]), ""]
        elif issue.get("reference"):
            lines += [f"**Implementation guidance.** See `{issue['reference']}` in the skill. Choose the example that matches the stack in use.", ""]
        lines += ["**Acceptance criteria.**", "", f"- The example URL shows the expected behaviour: {evidence.get('expected') or 'see the requirement'}.",
                  "- URLs outside the affected group behave as before.", "- The change is recorded with date, author and reason.", "",
                  f"**Test procedure.** {issue.get('validation') or 'Repeat the check that found the issue.'}", "",
                  "**Rollback.** Restore the previous version of the changed file or setting, clear caches, and repeat the test procedure.", ""]
    if not chosen:
        lines.append("No open issues at this priority level.")
    return "\n".join(lines) + "\n"


RESULTS = {"resolved": "Passed", "reduced": "Partly resolved", "unchanged": "Not resolved", "grown": "Worse", "new": "New issue",
           "moved": "Original URLs fixed, others affected"}
# Issues that can only show up again when their data source is read again.
NEEDED_SOURCES = {"gsc_": "Search Console", "cwv_": "Field performance data", "lab_": "Field performance data", "log_": "Access logs",
                  "render_": "Rendered DOM", "regression_": "Earlier crawl"}
# These checks cover indexable pages only. A page that was taken out of the index stops being listed, although nobody repaired it.
INDEXABLE_ONLY = ("metadata", "content", "urls", "orphan_candidate", "deep_page", "canonical_missing", "page_nofollow", "soft_404", "sitemap_missing_pages")
EXCLUDED_BY = ("noindex_present", "robots_blocked_linked", "client_error", "server_error")
NOT_CHECKED, NOW_EXCLUDED = "Not checked again", "Pages now excluded from search"


def _url_key(before: Dict[str, Any], after: Dict[str, Any]) -> Callable[[str], str]:
    """Pair URLs by path when the files describe two hosts, as after a move or for live and staging."""
    first, second = (urlsplit(str(data["site"])) for data in (before, after))
    if (first.scheme, first.netloc) == (second.scheme, second.netloc):
        return str

    def key(url: str) -> str:
        parts = urlsplit(url)
        return f"{parts.path or '/'}?{parts.query}" if parts.netloc in (first.netloc, second.netloc) else url
    return key


def _outcome(row: Dict[str, Any], was: Optional[Dict[str, Any]], now: Optional[Dict[str, Any]], after: Dict[str, Any], visited: Optional[Collection[str]],
             key: Callable[[str], str] = str) -> Tuple[str, Optional[str]]:
    """Return (result, note) for one issue. An issue nobody looked for again has not passed."""
    change = row["change"]
    if was and was.get("status") == "accepted":
        return "Accepted earlier", None
    if not was or change in ("grown", "unchanged"):
        return RESULTS[change], None
    source = next((name for prefix, name in NEEDED_SOURCES.items() if row["code"].startswith(prefix)), None)
    if change == "resolved" and source and source not in {item["name"] for item in after.get("data_sources") or [] if item.get("status") == "used"}:
        return NOT_CHECKED, f"The later findings contain no data from this source: {source}."
    listed = {key(url) for url in (now or {}).get("affected_urls") or []}
    urls = [] if (was.get("scope") or {}).get("kind") == "site" else [url for url in was.get("affected_urls") or [] if key(url) not in listed]
    excluded = {key(url) for issue in after["issues"] if issue["code"] in EXCLUDED_BY for url in issue.get("affected_urls") or []}
    dropped = [url for url in urls if key(url) in excluded] if was.get("category") in INDEXABLE_ONLY or row["code"] in INDEXABLE_ONLY else []
    gone = [url for url in urls if key(url) not in visited] if visited is not None else []
    notes = ["Of the URLs no longer listed:"] if change != "resolved" else []
    if dropped:
        notes.append(f"{len(dropped)} of {len(urls)} URL(s) can no longer be indexed, for example {dropped[0]}, and this check covers indexable pages only. "
                     "If that was the plan, the issue is settled. If not, it is hidden, not fixed.")
    if gone:
        notes.append(f"{len(gone)} of {len(urls)} URL(s) were not visited this time, for example {gone[0]}. Either no link leads there any more, which can be the fix, "
                     "or the crawl did not reach them. Test them directly.")
    if not dropped and not gone:
        return RESULTS[change], None
    result = RESULTS[change] if change != "resolved" else NOW_EXCLUDED if len(dropped) == len(urls) else "Not seen again" if len(gone) == len(urls) else "Passed where checked"
    return result, " ".join(notes)


def validation(before: Dict[str, Any], after: Dict[str, Any], changes: Optional[Rows] = None, visited: Optional[Collection[str]] = None) -> str:
    """Before and after, per original issue. ``visited`` holds the URLs of the later crawl."""
    old = {issue["code"]: issue for issue in before["issues"]}
    new = {issue["code"]: issue for issue in after["issues"]}
    key = _url_key(before, after)
    seen = None if visited is None else {key(url) for url in visited}
    rows = compare_findings(before["issues"], after["issues"], key)
    results = {row["code"]: _outcome(row, old.get(row["code"]), new.get(row["code"]), after, seen, key) for row in rows}
    lines = _header("Post-implementation validation", after) + [f"Compared with data collected {before['generated_at']}.", "", "## Result", ""]
    lines += [md_table([{"issue": row["title"], "before": row["before"], "after": row["after"], "result": results[row["code"]][0]} for row in rows], ["issue", "before", "after", "result"]), ""]
    comparable = _comparable(before, after)
    lines += ([f"**Compare with care:** {comparable}", ""] if comparable else [])
    lines += ["## Details", ""]
    for row in rows:
        was, now = old.get(row["code"]), new.get(row["code"])
        result, note = results[row["code"]]
        known = {key(url) for url in (was or {}).get("affected_urls") or []}
        current = (now or {}).get("affected_urls") or []
        remaining, added = ([url for url in current if (key(url) in known) == wanted] for wanted in (True, False))
        lines += [f"### {row['title']}: {result}", "", f"- **Original issue:** {_first_evidence(was) if was else 'not present before'}",
                  f"- **Requested fix:** {(was or now)['recommendation']}", f"- **Before:** {row['before']} URL(s). **After:** {row['after']} URL(s).",
                  *([f"- **Remaining:** {', '.join(remaining[:5]) or 'none found'}"] if was else []), *([f"- **Newly affected:** {', '.join(added[:5])}"] if added else []),
                  *([f"- **Check:** {note}"] if note else []), ""]
    if changes:
        lines += ["## Changed fields", "", md_table(changes[:50], ["url", "field", "before", "after", "change"]), ""]
    lines += ["## Remaining concerns", "", "- A technical pass does not mean Google has processed the change. Check the affected reports in Search Console after recrawling."]
    lines += ([] if visited is not None else ["- The later crawl was not supplied, so it is unknown whether the formerly affected URLs were visited again."]) + [""]
    return "\n".join(lines + _limits(after))


def _comparable(before: Dict[str, Any], after: Dict[str, Any]) -> Optional[str]:
    """Warn when two crawls differ so much in size that counts cannot be compared directly."""
    first, second = (before.get("summary") or {}).get("urls_crawled"), (after.get("summary") or {}).get("urls_crawled")
    if first and second and abs(first - second) > 0.2 * max(first, second):
        return f"the first crawl covered {first} URLs and the second {second}, so part of the difference comes from crawl size."
    return None


def monthly(before: Dict[str, Any], after: Dict[str, Any], performance: Optional[Rows] = None, changes: Optional[Rows] = None) -> str:
    """Monitoring report: what is new, fixed or worse since the previous period. ``changes`` holds rows of compare_crawls.py."""
    rows = compare_findings(before["issues"], after["issues"], _url_key(before, after))
    old = {issue["code"]: issue for issue in before["issues"]}
    outcomes = {row["code"]: _outcome(row, old.get(row["code"]), None, after, None, _url_key(before, after)) for row in rows if row["change"] == "resolved"}
    unchecked = [row for row in rows if outcomes.get(row["code"], ("",))[0] in (NOT_CHECKED, NOW_EXCLUDED)]
    new = [row for row in rows if row["change"] == "new"]
    resolved = [row for row in rows if row["change"] == "resolved" and row not in unchecked]
    spread = [row for row in rows if row not in new and (row["change"] == "grown" or row["newly_affected"])]
    regressions = [issue for issue in after["issues"] if issue["category"] == "regression"]
    lines = _header("Monthly technical monitoring", after) + [f"Previous period: {before['generated_at']}.", ""]
    comparable = _comparable(before, after)
    lines += ([f"**Compare with care:** {comparable}", ""] if comparable else [])
    for title, chosen, more in (("New issues", new, []), ("Resolved issues", resolved, []), ("Issues that grew or reached other pages", spread, ["newly affected"])):
        shown = [{**row, "newly affected": "unknown" if row["newly_affected"] is None else row["newly_affected"], "priority": LABELS.get(row["priority"], "-")} for row in chosen]
        lines += [f"## {title}", "", md_table(shown, ["title", "before", "after", *more, "priority"]) if shown else "None.", ""]
    if unchecked:
        lines += ["## Not checked again", "", "These earlier issues are neither open nor solved.", "", *(f"- **{row['title']}:** {outcomes[row['code']][1]}" for row in unchecked), ""]
    lost = [row for row in changes or [] if row.get("change") == "regression"]
    compared = changes is not None or any(item.get("name") == "Earlier crawl" and item.get("status") == "used" for item in after.get("data_sources") or [])
    lines += ["## Regressions", "", *(f"- **{issue['title']}** ({issue['affected_count']} URLs): {_first_evidence(issue)}" for issue in regressions)]
    lines += [md_table(lost[:20], ["url", "field", "before", "after"]), *([f"_20 of {len(lost)}. The crawl comparison lists all._"] if len(lost) > 20 else [])] if lost else []
    lines += ([] if regressions or lost else ["None found." if compared else "Not checked: this needs a crawl comparison, added with --changes."]) + [""]
    first, second = before.get("summary") or {}, after.get("summary") or {}
    trend = [{"measure": label, "previous": first.get(key), "current": second.get(key)} for label, key in
             (("URLs crawled", "urls_crawled"), ("Pages that load", "html_pages"), ("Indexable pages", "indexable_pages"), ("Median response time (ms)", "median_response_ms"))
             if first.get(key) is not None or second.get(key) is not None]
    states = {**(first.get("states") or {}), **(second.get("states") or {})}
    trend += [{"measure": name.replace("_", " "), "previous": (first.get("states") or {}).get(name, 0), "current": (second.get("states") or {}).get(name, 0)} for name in states]
    lines += ["## Crawl and indexability trend", "", md_table(trend, ["measure", "previous", "current"]) if trend else "No crawl totals in these files.", ""]
    lines += ["## Performance", "", md_table(performance, list(performance[0])) if performance else "No performance data was supplied for this period.", ""]
    fresh = {row["code"] for row in [*new, *spread]}
    groups = _split(after["issues"])
    due = groups["critical"] + groups["high"] + [issue for issue in groups["medium"] if issue["code"] in fresh]
    actions = ["Find out for each regression above whether it was intended."] if lost or regressions else []
    actions += [f"{issue['title']} ({LABELS[issue['priority']]}{', new or grown' if issue['code'] in fresh else ''}): {issue['recommendation']}" for issue in due[:7]]
    lines += ["## Next actions", ""] + ([f"{number}. {text}" for number, text in enumerate(actions, start=1)] or ["No urgent action."]) + [""]
    return "\n".join(lines + _limits(after))
