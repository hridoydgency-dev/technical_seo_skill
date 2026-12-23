"""Hreflang extraction and validation: codes, self references, return links and target indexability."""
from __future__ import annotations

import re
from collections import defaultdict
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from .issues import make_issue
from .records import effective_canonical, html_pages, index_by_url
from .sitemaps import SitemapEntry

Rows = List[Dict[str, Any]]

LANGUAGES = frozenset(
    "aa ab ae af ak am an ar as av ay az ba be bg bi bm bn bo br bs ca ce ch co cr cs cu cv cy da de dv dz ee el en eo es et eu fa ff fi "
    "fj fo fr fy ga gd gl gn gu gv ha he hi ho hr ht hu hy hz ia id ie ig ii ik io is it iu ja jv ka kg ki kj kk kl km kn ko kr ks ku kv kw "
    "ky la lb lg li ln lo lt lu lv mg mh mi mk ml mn mr ms mt my na nb nd ne ng nl nn no nr nv ny oc oj om or os pa pi pl ps pt qu rm rn ro "
    "ru rw sa sc sd se sg si sk sl sm sn so sq sr ss st su sv sw ta te tg th ti tk tl tn to tr ts tt tw ty ug uk ur uz ve vi vo wa wo xh yi "
    "yo za zh zu".split())
REGIONS = frozenset(
    "AD AE AF AG AI AL AM AO AQ AR AS AT AU AW AX AZ BA BB BD BE BF BG BH BI BJ BL BM BN BO BQ BR BS BT BV BW BY BZ CA CC CD CF CG CH CI CK "
    "CL CM CN CO CR CU CV CW CX CY CZ DE DJ DK DM DO DZ EC EE EG EH ER ES ET FI FJ FK FM FO FR GA GB GD GE GF GG GH GI GL GM GN GP GQ GR GS "
    "GT GU GW GY HK HM HN HR HT HU ID IE IL IM IN IO IQ IR IS IT JE JM JO JP KE KG KH KI KM KN KP KR KW KY KZ LA LB LC LI LK LR LS LT LU LV "
    "LY MA MC MD ME MF MG MH MK ML MM MN MO MP MQ MR MS MT MU MV MW MX MY MZ NA NC NE NF NG NI NL NO NP NR NU NZ OM PA PE PF PG PH PK PL PM "
    "PN PR PS PT PW PY QA RE RO RS RU RW SA SB SC SD SE SG SH SI SJ SK SL SM SN SO SR SS ST SV SX SY SZ TC TD TF TG TH TJ TK TL TM TN TO TR "
    "TT TV TW TZ UA UG UM US UY UZ VA VC VE VG VI VN VU WF WS YE YT ZA ZM ZW".split())
REGION_MISTAKES = {"UK": "GB", "EN": "GB or US", "EU": "none: the EU is not a country", "UN": "none", "LA": None}
LANGUAGE_MISTAKES = {"jp": "ja", "cn": "zh", "kr": "ko", "cz": "cs", "dk": "da", "gr": "el", "ua": "uk", "vn": "vi", "gb": "en-GB", "us": "en-US"}
# These are valid codes that people nearly always meant differently.
OFTEN_MISTAKEN = {"br": "br means Breton; use pt-BR for Brazil", "se": "se means Northern Sami; use sv for Swedish"}


def code_problem(value: str) -> Optional[str]:
    """Explain what is wrong with an hreflang value, or return None when it is valid."""
    text = value.strip()
    if text.lower() == "x-default":
        return None
    if not text:
        return "empty value"
    if "_" in text:
        return f"use a hyphen: {text.replace('_', '-')}"
    parts = text.split("-")
    language = parts[0].lower()
    if language not in LANGUAGES:
        if language.upper() in REGIONS and language not in LANGUAGE_MISTAKES and len(parts) == 1:
            return f"{text!r} is a country, not a language; a language code must come first"
        hint = LANGUAGE_MISTAKES.get(language)
        return f"{language!r} is not an ISO 639-1 language" + (f"; use {hint}" if hint else "")
    rest = parts[1:]
    if rest and re.fullmatch(r"[A-Za-z]{4}", rest[0]):
        rest = rest[1:]  # an ISO 15924 script such as zh-Hant
    if rest and re.fullmatch(r"[A-Za-z]{2}", rest[0]):
        region = rest.pop(0).upper()
        if region not in REGIONS:
            hint = REGION_MISTAKES.get(region)
            return f"{region!r} is not an ISO 3166-1 region" + (f"; use {hint}" if hint else "")
    if rest:
        return f"unexpected part {rest[0]!r}; use language, optional script, optional region"
    return None


def intent_notes(rows: Rows) -> List[str]:
    """Point out valid codes that probably were meant differently, such as br for Brazil."""
    return sorted({OFTEN_MISTAKEN[code] for code in (row["hreflang"].split("-")[0].lower() for row in rows) if code in OFTEN_MISTAKEN})


def hreflang_rows(records: Sequence[Dict[str, Any]], entries: Sequence[SitemapEntry] = ()) -> Rows:
    """One row per annotation from HTML, HTTP headers and sitemaps."""
    rows = [{"url": record["url"], "hreflang": item["lang"], "target": item["url"] or item["href"], "source": item["source"],
             "in_head": item["in_head"], "problem": code_problem(item["lang"]) or item["problem"]}
            for record in records for item in record.get("hreflang") or []]
    rows.extend({"url": entry.url, "hreflang": item["lang"], "target": item["url"] or item["href"], "source": "sitemap", "in_head": True,
                 "problem": code_problem(item["lang"]) or item["problem"]} for entry in entries for item in entry.hreflang)
    return rows


def analyze_hreflang(records: Sequence[Dict[str, Any]], entries: Sequence[SitemapEntry] = ()
                     ) -> Tuple[Rows, List[Dict[str, Any]], List[str]]:
    """Return (rows, issues, target URLs that were not in the crawl and could not be checked)."""
    by_url = index_by_url(records)
    annotations: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for record in html_pages(records):
        annotations[record["url"]].extend(record.get("hreflang") or [])
    for entry in entries:
        annotations[entry.url].extend(entry.hreflang)
    annotations = {url: items for url, items in annotations.items() if items}
    urls = list(annotations)
    found: Dict[str, Rows] = defaultdict(list)
    unchecked: Set[str] = set()
    # Tags outside the head are not read by Google, so they cannot provide a return link.
    usable = {url: [item for item in items if item["url"] and item["in_head"]] for url, items in annotations.items()}

    def note(code: str, url: str, observed: str, expected: str) -> None:
        found[code].append({"url": url, "observed": observed, "expected": expected})

    for url, items in annotations.items():
        problems = sorted({f"{item['lang']}: {problem}" for item in items for problem in [code_problem(item["lang"])] if problem})
        if problems:
            note("hreflang_invalid_code", url, "; ".join(problems), "language, or language-REGION, for example en-GB")
        broken = sorted({f"{item['lang']}: {item['href'] or '(empty)'}" for item in items if not item["url"]})
        if broken:
            note("hreflang_invalid_url", url, "; ".join(broken), "an absolute URL")
        if any(not item["in_head"] for item in items):
            closed_by = (by_url.get(url) or {}).get("head_closed_by") or "body content"
            note("hreflang_outside_head", url, f"annotations come after the head was closed by <{closed_by}>", "annotations inside a valid <head>")
        by_code: Dict[str, Set[str]] = defaultdict(set)
        for item in usable[url]:
            by_code[item["lang"].lower()].add(item["url"])
        clashes = [f"{code}: {', '.join(sorted(targets))}" for code, targets in by_code.items() if len(targets) > 1]
        if clashes:
            note("hreflang_conflict", url, "; ".join(clashes), "one URL per language or region code")
        targets = {item["url"] for item in usable[url]}
        if usable[url] and url not in targets:
            note("hreflang_no_self", url, "the page does not list itself", f"an entry for {url}")
        no_return = []
        for target in sorted(targets - {url}):
            if target not in by_url and target not in annotations:
                unchecked.add(target)
                continue
            if url not in {item["url"] for item in usable.get(target, [])}:
                no_return.append(target)
            other = by_url.get(target)
            if other and other["indexability"]["state"] not in ("indexable", "canonicalized", "not_fetched"):
                note("hreflang_bad_target", url, f"{target} is {other['indexability']['state'].replace('_', ' ')}", "targets that return 200 and are indexable")
        if no_return:
            note("hreflang_no_return", url, f"no link back from {', '.join(no_return[:3])}" + (f" and {len(no_return) - 3} more" if len(no_return) > 3 else ""),
                 "every version lists every other version")
        record = by_url.get(url)
        canonical = effective_canonical(record) if record else None
        if canonical and canonical != url:
            note("hreflang_canonical_conflict", url, f"canonical points to {canonical}", "a self-referencing canonical on each language version")
        if len(by_code) > 1 and "x-default" not in by_code:
            note("hreflang_no_x_default", url, "no x-default", "x-default for visitors matching no listed language")
    # Reach is measured against every checked page, not only against the few that use hreflang.
    total = len({record["url"] for record in html_pages(records)} | set(urls))
    issues = [make_issue(code, [item["url"] for item in items], total=total, population=urls, evidence=items) for code, items in found.items()]
    return hreflang_rows(records, entries), issues, sorted(unchecked)
