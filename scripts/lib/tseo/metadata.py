"""Titles, descriptions, headings, image alternative text and duplicate content."""
from __future__ import annotations

from collections import defaultdict
from typing import Any, Dict, Iterable, List, Sequence, Tuple

from .issues import make_issue
from .records import NEAR_DUPLICATE_BITS, hamming, html_pages, indexable_pages
from .urls import url_signature

Rows = List[Dict[str, Any]]

# Google publishes no limit and truncates to fit the device. This flags text that is likely to be cut.
LONG_TITLE = 70
# Below this a page may still be complete (a contact page, a tool), so it is only a prompt to look.
THIN_WORDS = 100


def metadata_rows(records: Sequence[Dict[str, Any]]) -> Rows:
    """Title, description and H1 for every HTML page with status 200."""
    return [{
        "url": record["url"], "state": record["indexability"]["state"], "title": record.get("title"),
        "title_length": len(record.get("title") or ""), "description": record.get("description"),
        "description_length": len(record.get("description") or ""), "h1": record.get("h1") or [],
        "h1_count": len(record.get("h1") or []), "lang": record.get("lang"), "words": record.get("word_count"),
    } for record in html_pages(records)]


def _key(text: str) -> str:
    return " ".join(text.split()).casefold()


def duplicate_groups(records: Iterable[Dict[str, Any]], field: str) -> List[Tuple[str, List[str]]]:
    """Group URLs that share a title, description or H1. Largest group first."""
    groups: Dict[str, List[str]] = defaultdict(list)
    text_for: Dict[str, str] = {}
    for record in records:
        value = record.get(field)
        value = value[0] if isinstance(value, list) and value else value
        if isinstance(value, str) and value.strip():
            groups[_key(value)].append(record["url"])
            text_for.setdefault(_key(value), value)
    found = [(text_for[key], urls) for key, urls in groups.items() if len(urls) > 1]
    return sorted(found, key=lambda item: (-len(item[1]), item[0]))


def analyze_metadata(records: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Check metadata on indexable pages. Pages that cannot be indexed are left out on purpose."""
    pages = indexable_pages(records)
    urls = [record["url"] for record in pages]
    found: Dict[str, Rows] = defaultdict(list)

    def note(code: str, record: Dict[str, Any], observed: str, expected: str) -> None:
        found[code].append({"url": record["url"], "observed": observed, "expected": expected})

    for record in pages:
        titles = [item["text"] for item in record.get("titles") or []]
        if not any(titles):
            note("title_missing", record, "no title element" if not titles else "empty title", "a unique, descriptive title")
        elif len(titles) > 1:
            note("title_multiple", record, " | ".join(titles)[:200], "one title element")
        elif len(titles[0]) > LONG_TITLE:
            note("title_long", record, f"{len(titles[0])} characters: {titles[0][:90]}...", "the distinguishing words first")
        if not record.get("description"):
            note("description_missing", record, "no meta description", "a page-specific summary on pages that earn clicks")
        if not record.get("h1") and not record.get("imported"):
            note("h1_missing", record, "no H1", "a visible main heading")
        if "lang" in record and not record["lang"]:
            note("lang_missing", record, "no lang attribute on <html>", 'for example <html lang="en">')
        if "viewport" in record and not record["viewport"]:
            note("viewport_missing", record, "no viewport meta tag", "width=device-width, initial-scale=1")
        words = record.get("main_word_count")
        if words is not None and words < THIN_WORDS and not record.get("app_roots"):
            note("content_thin", record, f"{words} words of main content in the raw HTML", "enough content to serve the visit")
    issues = [make_issue(code, [item["url"] for item in items], population=urls, evidence=items) for code, items in found.items()]
    for field, code in (("title", "title_duplicate"), ("description", "description_duplicate")):
        groups = duplicate_groups(pages, field)
        if groups:
            issues.append(make_issue(
                code, [url for _, group in groups for url in group], population=urls,
                detail=f"{len(groups)} text(s) shared by several indexable pages.",
                evidence=[{"url": group[0], "observed": f"{text[:120]!r} on {len(group)} pages, for example {group[1]}",
                           "expected": f"a distinct {field} per page"} for text, group in groups]))
    return issues


# --------------------------------------------------------------------------- images

def image_rows(records: Sequence[Dict[str, Any]]) -> Rows:
    """Images whose alternative text needs attention. An empty alt on a decorative image is correct."""
    rows = []
    for record in html_pages(records):
        for image in record.get("images") or []:
            if image["noscript"] or image["decorative"]:
                continue
            if image["alt"] is None:
                problem = "missing alt attribute"
            elif not image["alt"].strip() and image["in_link"]:
                problem = "empty alt on an image inside a link (check that the link has other text)"
            else:
                continue
            rows.append({"page": record["url"], "image": image["src"] or image["lazy_src"] or "(no src)", "problem": problem,
                         "in_link": image["in_link"], "region": image["region"]})
    return rows


def analyze_images(records: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Report pages with images lacking alt text or explicit dimensions."""
    pages = indexable_pages(records)
    urls, issues = [record["url"] for record in pages], []
    missing: Dict[str, List[str]] = defaultdict(list)
    for row in image_rows(pages):
        if row["problem"].startswith("missing"):
            missing[row["page"]].append(row["image"])
    if missing:
        issues.append(make_issue("image_alt_missing", list(missing), population=urls,
                                 detail=f"{sum(map(len, missing.values()))} image(s) have no alt attribute.",
                                 evidence=[{"url": url, "observed": f"{len(images)} image(s), for example {images[0]}",
                                            "expected": 'a description, or alt="" when decorative'} for url, images in missing.items()]))
    unsized = {record["url"]: [image for image in record.get("images") or [] if not image["noscript"] and image["src"]
                               and not (image["width"] and image["height"])] for record in pages}
    unsized = {url: images for url, images in unsized.items() if images}
    if unsized:
        issues.append(make_issue("image_dimensions_missing", list(unsized), population=urls,
                                 evidence=[{"url": url, "observed": f"{len(images)} image(s) without width and height, for example {images[0]['src']}",
                                            "expected": "width and height attributes, or CSS aspect-ratio"} for url, images in unsized.items()]))
    return issues


# --------------------------------------------------------------------------- duplicate content

def near_duplicate_groups(records: Sequence[Dict[str, Any]]) -> List[List[str]]:
    """Group pages whose main text is nearly the same.

    Only pages that agree on at least one of eight 8-bit bands of the SimHash are compared,
    which keeps large crawls fast. A pair at the full distance of 10 bits is missed in about
    3% of cases, and groups are usually joined through another member.
    """
    hashed = [(record["url"], record["simhash"]) for record in records if record.get("simhash")]
    parent = {url: url for url, _ in hashed}

    def root(url: str) -> str:
        while parent[url] != url:
            parent[url] = parent[parent[url]]
            url = parent[url]
        return url

    bands: Dict[Tuple[int, str], List[Tuple[str, str]]] = defaultdict(list)
    for url, value in hashed:
        for band in range(8):
            bands[(band, value[band * 2:band * 2 + 2])].append((url, value))
    for members in bands.values():
        unique: Dict[str, str] = {}
        for url, value in members:
            # Identical hashes join at once, so a band full of copies is not compared pair by pair.
            if value in unique:
                parent[root(url)] = root(unique[value])
            else:
                unique[value] = url
        values = list(unique.items())
        for index, (value, url) in enumerate(values):
            for other_value, other in values[index + 1:]:
                if root(url) != root(other) and hamming(value, other_value) <= NEAR_DUPLICATE_BITS:
                    parent[root(other)] = root(url)
    groups: Dict[str, List[str]] = defaultdict(list)
    for url, _ in hashed:
        groups[root(url)].append(url)
    return sorted((group for group in groups.values() if len(group) > 1), key=len, reverse=True)


def duplicate_content(records: Sequence[Dict[str, Any]]) -> Tuple[Rows, List[Dict[str, Any]]]:
    """Find indexable pages whose main text is identical or nearly identical."""
    pages = [record for record in indexable_pages(records) if record.get("text_hash")]
    urls = [record["url"] for record in pages]
    exact: Dict[str, List[str]] = defaultdict(list)
    for record in pages:
        if record.get("main_word_count", 0) >= 20:
            exact[record["text_hash"]].append(record["url"])
    exact_groups = sorted((group for group in exact.values() if len(group) > 1), key=len, reverse=True)
    in_exact = {url: index for index, group in enumerate(exact_groups) for url in group}
    # A near-duplicate group that only repeats one exact group adds nothing.
    near_groups = [group for group in near_duplicate_groups(pages)
                   if len({in_exact.get(url, url) for url in group}) > 1]
    rows, issues = [], []
    for kind, code, groups in (("identical", "content_duplicate", exact_groups), ("near duplicate", "content_near_duplicate", near_groups)):
        for group in groups:
            rows.append({"kind": kind, "pages": len(group), "urls": group, "patterns": sorted({url_signature(url) for url in group})[:5]})
        if groups:
            issues.append(make_issue(code, [url for group in groups for url in group], population=urls,
                                     detail=f"{len(groups)} group(s) of {kind} pages.",
                                     evidence=[{"url": group[0], "observed": f"same main text as {', '.join(group[1:4])}",
                                                "expected": "one indexable URL per piece of content"} for group in groups]))
    return rows, issues
