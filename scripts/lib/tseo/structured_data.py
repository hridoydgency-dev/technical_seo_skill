"""JSON-LD extraction and validation against Google's documented requirements.

"Valid" here means the markup parses and carries the properties Google documents for a
feature. It never means a rich result will appear. Names of types and properties are checked
against the Schema.org vocabulary in ``vocabulary.py``.
"""
from __future__ import annotations

import json
import re
from collections import defaultdict
from datetime import datetime, timezone
from functools import lru_cache
from typing import Any, Dict, Iterator, List, Optional, Sequence, Tuple

from .issues import DATA, make_issue
from .records import html_pages
from .sitemaps import parse_lastmod
from .vocabulary import is_a, unknown_names

Rows = List[Dict[str, Any]]
Node = Dict[str, Any]

DATE_FIELDS = {"datePublished", "dateModified", "dateCreated", "startDate", "endDate", "previousStartDate", "validThrough", "validFrom",
               "datePosted", "uploadDate", "priceValidUntil", "expires"}
DURATION_FIELDS = {"duration", "prepTime", "cookTime", "totalTime"}
PRICE_FIELDS = {"price", "lowPrice", "highPrice"}
URL_FIELDS = {"url", "image", "logo", "sameAs", "contentUrl", "embedUrl", "thumbnailUrl"}
GTIN_FIELDS = {"gtin", "gtin8", "gtin12", "gtin13", "gtin14"}
_ISO_DATE = re.compile(r"^\d{4}(-\d{2}(-\d{2}([T ]\d{2}:\d{2}(:\d{2}(\.\d+)?)?\s?(Z|[+-]\d{2}:?\d{2})?)?)?)?$")
_ISO_DURATION = re.compile(r"^P(?=.)(\d+Y)?(\d+M)?(\d+W)?(\d+D)?(T(?=.)(\d+H)?(\d+M)?(\d+(\.\d+)?S)?)?$")
MAX_DEPTH = 40


@lru_cache(maxsize=1)
def rules() -> Dict[str, Any]:
    """Load the rule file."""
    return json.loads((DATA / "schema_rules.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def _parents() -> Dict[str, str]:
    return {child: parent for parent, children in rules()["subtypes"].items() for child in children}


def rule_type(name: str) -> Optional[str]:
    """Map a type to the type whose rules apply, or None when Google documents none."""
    if name in rules()["types"] or name in _parents():
        return name if name in rules()["types"] else _parents()[name]
    # For these two Google asks for the most specific subtype, whichever it is.
    return next((kind for kind in ("LocalBusiness", "Organization") if is_a(name, kind)), None)


# --------------------------------------------------------------------------- parsing

def explain_json_error(raw: str, exc: json.JSONDecodeError) -> str:
    """Name the likely mistake behind a JSON syntax error."""
    around = raw[max(0, exc.pos - 30):exc.pos + 30].replace("\n", " ")
    before = raw[:exc.pos].rstrip()
    if before.endswith(",") and raw[exc.pos:].lstrip()[:1] in ("}", "]", ""):
        hint = "trailing comma"
    elif "control character" in exc.msg:
        hint = "raw line break or tab inside a string; escape it as \\n or \\t"
    elif re.search(r"[\u201c\u201d]", raw):
        hint = "curly quotes instead of straight quotes"
    elif "&quot;" in raw:
        hint = "HTML-escaped quotes (&quot;)"
    elif re.search(r"(^|\s)(//|/\*)", raw):
        hint = "comments are not allowed in JSON"
    elif re.search(r"[{,]\s*'", raw):
        hint = "single quotes instead of double quotes"
    else:
        hint = exc.msg
    return f"line {exc.lineno}, column {exc.colno}: {hint} near {around!r}"


def _clean(raw: str) -> str:
    text = raw.strip().lstrip("\ufeff")
    text = re.sub(r"^\s*(//)?\s*<!\[CDATA\[|(//)?\s*\]\]>\s*$", "", text)
    return re.sub(r"^\s*<!--|-->\s*$", "", text).strip().rstrip(";")


def types_of(node: Node) -> List[str]:
    """Return type names without the schema.org prefix."""
    value = node.get("@type")
    values = value if isinstance(value, list) else [value]
    return [re.sub(r"^(https?://(www\.)?schema\.org/|schema:)", "", item) for item in values if isinstance(item, str) and item]


def as_list(value: Any) -> List[Any]:
    return value if isinstance(value, list) else ([] if value is None else [value])


def walk(value: Any, path: str = "", depth: int = 0) -> Iterator[Tuple[Node, str]]:
    """Yield every object with a type, outermost first, together with its path."""
    if depth > MAX_DEPTH:
        return
    if isinstance(value, list):
        for index, item in enumerate(value):
            yield from walk(item, f"{path}[{index}]", depth + 1)
    elif isinstance(value, dict):
        if types_of(value):
            yield value, path
        for key, item in value.items():
            if isinstance(item, (dict, list)) and key != "@context":
                yield from walk(item, f"{path}.{key}" if path else key, depth + 1)


def parse_page(record: Dict[str, Any]) -> Dict[str, Any]:
    """Parse all JSON-LD on a page. Returns items, an @id index and syntax errors."""
    items: List[Dict[str, Any]] = []
    errors: List[str] = []
    ids: Dict[str, Node] = {}
    for number, block in enumerate(record.get("jsonld") or [], start=1):
        raw = _clean(block["raw"])
        label = f"block {number}"
        if not raw:
            errors.append(f"{label}: empty script")
            continue
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            errors.append(f"{label}: {explain_json_error(raw, exc)}")
            continue
        except RecursionError:
            errors.append(f"{label}: nested too deeply to parse")
            continue
        for root in as_list(data):
            if not isinstance(root, dict):
                errors.append(f"{label}: expected an object, found {type(root).__name__}")
                continue
            context = json.dumps(root.get("@context", ""))
            if "schema.org" not in context.lower():
                errors.append(f"{label}: @context is missing or does not reference schema.org")
            # With own definitions in the context, unknown names may have a meaning.
            only_schema = isinstance(root.get("@context"), str)
            if not types_of(root) and "@graph" not in root:
                errors.append(f"{label}: no @type")
            for node, path in walk(root):
                items.append({"block": number, "path": path, "node": node, "types": types_of(node), "only_schema": only_schema})
                identifier = node.get("@id")
                if isinstance(identifier, str):
                    # A full definition wins over a bare reference to the same @id.
                    if identifier not in ids or len(node) > len(ids[identifier]):
                        ids[identifier] = node
    return {"items": items, "errors": errors, "ids": ids}


def is_top_level(path: str) -> bool:
    """True for the block's root, members of @graph and array roots."""
    return not path or bool(re.fullmatch(r"(@graph)?(\[\d+\])?", path))


# --------------------------------------------------------------------------- validation

def _resolve(value: Any, ids: Dict[str, Node]) -> Any:
    if isinstance(value, dict) and set(value) == {"@id"}:
        return ids.get(value["@id"], value)
    return value


def _filled(value: Any) -> bool:
    if isinstance(value, str):
        return bool(value.strip())
    return value is not None and value != [] and value != {}


def has_path(node: Node, path: str, ids: Dict[str, Node]) -> bool:
    """Evaluate one property path. A nested property must exist on every value of its parent."""
    head, _, rest = path.partition(".")
    values = [_resolve(item, ids) for item in as_list(node.get(head))]
    if not any(_filled(item) for item in values):
        return False
    if not rest:
        return True
    # Text where an object is expected (author: "Jane") cannot carry nested properties.
    return all(isinstance(item, dict) and has_path(item, rest, ids) for item in values)


def missing_paths(node: Node, wanted: Sequence[str], ids: Dict[str, Node]) -> List[str]:
    return [rule for rule in wanted if not any(has_path(node, option, ids) for option in rule.split("|"))]


def _valid_gtin(text: str) -> bool:
    if not re.fullmatch(r"\d{8}|\d{12,14}", text):
        return False
    digits = [int(char) for char in reversed(text)]
    return (sum(digits[1::2]) * 3 + sum(digits[0::2])) % 10 == 0


def value_problems(node: Node) -> List[str]:
    """Check the format of values on one object (not its children)."""
    problems: List[str] = []
    enumerations = rules()["enumerations"]
    for key, raw_value in node.items():
        for value in as_list(raw_value):
            if isinstance(value, (dict, list)) or value is None:
                continue
            text = str(value).strip()
            if not text:
                problems.append(f"{key} is empty")
            elif key in DATE_FIELDS and not _ISO_DATE.match(text):
                problems.append(f"{key} is not an ISO 8601 date: {text[:40]!r}")
            elif key in DURATION_FIELDS and not _ISO_DURATION.match(text):
                problems.append(f"{key} is not an ISO 8601 duration such as PT30M: {text[:40]!r}")
            elif key in PRICE_FIELDS and not re.fullmatch(r"\d+(\.\d+)?", text):
                problems.append(f"{key} must be a plain number with a dot as decimal separator: {text[:40]!r}")
            elif key == "priceCurrency" and not re.fullmatch(r"[A-Z]{3}", text):
                problems.append(f"priceCurrency must be a three-letter ISO 4217 code: {text[:40]!r}")
            elif key in URL_FIELDS and not re.match(r"^(https?://|data:)", text, re.I):
                problems.append(f"{key} is not an absolute URL: {text[:80]!r}")
            elif key in GTIN_FIELDS and not _valid_gtin(text):
                problems.append(f"{key} is not a valid GTIN (length or check digit): {text[:40]!r}")
            elif key in enumerations and re.sub(r"^https?://(www\.)?schema\.org/", "", text) not in enumerations[key]:
                problems.append(f"{key} has an unknown value: {text[:60]!r}")
            elif key in ("ratingCount", "reviewCount") and not re.fullmatch(r"[1-9]\d*", text):
                problems.append(f"{key} must be a whole number above 0: {text[:40]!r}")
    problems.extend(_rating_problems(node))
    for key, limit in (("latitude", 90), ("longitude", 180)):
        if key in node:
            try:
                if abs(float(node[key])) > limit:
                    problems.append(f"{key} is out of range: {node[key]}")
            except (TypeError, ValueError):
                problems.append(f"{key} is not a number: {node[key]!r}")
    return problems


def _rating_problems(node: Node) -> List[str]:
    if "ratingValue" not in node:
        return []
    try:
        value = float(str(node["ratingValue"]).strip())
        best, worst = float(node.get("bestRating") or 5), float(node.get("worstRating") or 1)
    except (TypeError, ValueError):
        return [f"ratingValue, bestRating or worstRating is not a number: {node['ratingValue']!r}"]
    if not worst <= value <= best:
        return [f"ratingValue {value:g} is outside {worst:g} to {best:g}; set bestRating if another scale is used"]
    return []


def _breadcrumb_problems(node: Node, ids: Dict[str, Node]) -> List[str]:
    entries = [_resolve(item, ids) for item in as_list(node.get("itemListElement"))]
    entries = [item for item in entries if isinstance(item, dict)]
    problems = []
    if len(entries) < 2:
        problems.append(f"itemListElement has {len(entries)} usable entry; at least two are needed")
    positions = [str(item.get("position")) for item in entries]
    if entries and positions != [str(number) for number in range(1, len(entries) + 1)]:
        problems.append(f"position values should count 1, 2, 3: found {', '.join(positions)}")
    for index, entry in enumerate(entries):
        target = _resolve(entry.get("item"), ids)
        if not _filled(entry.get("name")) and not (isinstance(target, dict) and _filled(target.get("name"))):
            problems.append(f"entry {index + 1} has no name")
        if index < len(entries) - 1 and not _filled(target):
            problems.append(f"entry {index + 1} has no item URL")
    return problems


def _policy_risks(record: Dict[str, Any], node: Node, kind: str, top: bool) -> List[str]:
    risks = []
    rated = [key for key in ("aggregateRating", "review") if _filled(node.get(key))]
    if kind in ("LocalBusiness", "Organization") and rated:
        risks.append(f"{kind} with {rated[0]}: reviews a business publishes about itself are not eligible for stars")
    # Markup must describe visible content. Only the raw HTML is known here, hence "potential".
    visible = " ".join(re.findall(r"\w+", (record.get("visible_text") or "").lower()))
    label = node.get("headline") if kind == "Article" else node.get("name")
    if top and visible and isinstance(label, str) and kind in ("Product", "Article", "Event", "Recipe", "JobPosting"):
        words = " ".join(re.findall(r"\w+", label.lower()))
        if words and words not in visible:
            risks.append(f"the {kind} name {label[:80]!r} does not appear in the page's visible text")
    return risks


def validate_page(record: Dict[str, Any]) -> Dict[str, Any]:
    """Validate one page. Returns rows per item plus page-level findings."""
    page = parse_page(record)
    ids, rows, retired = page["ids"], [], []
    for item in page["items"]:
        node, names, top = item["node"], item["types"], is_top_level(item["path"])
        for name in names:
            if name in rules()["retired"]:
                retired.append(f"{name}: {rules()['retired'][name]}")
        kind = next((rule_type(name) for name in names if rule_type(name)), None)
        problems = value_problems(node)
        row = {"url": record["url"], "type": "/".join(names), "path": item["path"] or "(root)", "block": item["block"],
               "feature": None, "result": "no Google rich result documented" if not kind else None,
               "missing_required": [], "missing_recommended": [], "problems": problems,
               "unknown_terms": unknown_names(node, names) if item["only_schema"] else [], "policy_risks": []}
        if kind and set(node) - {"@type", "@context"} == {"@id"}:
            # A typed reference such as {"@type": "Organization", "@id": "#org"} is defined elsewhere.
            row["result"] = "reference" if len(ids.get(node["@id"], {})) > len(node) else "unresolved reference"
        elif kind:
            spec = rules()["types"][kind]
            if kind == "BreadcrumbList":
                problems.extend(_breadcrumb_problems(node, ids))
            row["policy_risks"] = _policy_risks(record, node, kind, top)
            main = spec["features"][0]
            required = list(main["required"])
            if kind in ("Review", "AggregateRating") and top:
                required.append("itemReviewed.name")
            missing = missing_paths(node, required, ids)
            row["feature"] = main["name"]
            if main.get("optional"):
                row["result"] = "ok"
            else:
                row["missing_required"] = missing
                row["result"] = "missing required" if missing else "requirements met"
            row["missing_recommended"] = missing_paths(node, main["recommended"], ids)
            for extra in spec["features"][1:]:
                gaps = missing_paths(node, extra["required"], ids)
                row[f"{extra['name'].lower().replace(' ', '_')}"] = "requirements met" if not gaps else "missing " + ", ".join(gaps)
        if row["result"] == "requirements met" and problems:
            row["result"] = "invalid values"
        rows.append(row)
    return {"rows": rows, "errors": page["errors"], "retired": sorted(set(retired)), "conflicts": _conflicts(page["items"], ids)}


def _conflicts(items: Sequence[Dict[str, Any]], ids: Dict[str, Node]) -> List[str]:
    """Find separate top-level descriptions of one entity that disagree, a typical theme-plus-plugin fault."""
    groups: Dict[Tuple[str, str], List[Node]] = defaultdict(list)
    for item in items:
        node = item["node"]
        kind = next((rule_type(name) for name in item["types"] if rule_type(name)), None)
        if kind in ("Product", "Article", "Organization", "LocalBusiness", "Event") and is_top_level(item["path"]) and len(node) > 3:
            groups[(kind, str(node.get("name") or node.get("headline") or "").strip().lower())].append(node)
    found = []
    for (kind, name), nodes in groups.items():
        if len(nodes) < 2 or not name:
            continue

        def facts(node: Node) -> Tuple[Any, ...]:
            offers = [_resolve(offer, ids) for offer in as_list(node.get("offers"))]
            offer = offers[0] if offers and isinstance(offers[0], dict) else {}
            rating = _resolve(node.get("aggregateRating"), ids)
            return (str(offer.get("price")), str(offer.get("availability")),
                    str(rating.get("ratingValue")) if isinstance(rating, dict) else None, str(node.get("datePublished")), str(node.get("telephone")))
        different = len({facts(node) for node in nodes}) > 1
        found.append(f"{len(nodes)} separate {kind} objects named {name[:60]!r}" + (" with different values" if different else ""))
    return found


def analyze_structured_data(records: Sequence[Dict[str, Any]]) -> Tuple[Rows, List[Dict[str, Any]]]:
    """Validate JSON-LD on all HTML pages and return rows and issues."""
    pages = html_pages(records)
    urls = [record["url"] for record in pages]
    rows: Rows = []
    found: Dict[str, Rows] = defaultdict(list)
    today = datetime.now(timezone.utc)
    for record in pages:
        result = validate_page(record)
        url = record["url"]
        rows.extend(result["rows"])

        def note(code: str, texts: Sequence[str], expected: str) -> None:
            if texts:
                unique = list(dict.fromkeys(texts))
                found[code].append({"url": url, "observed": "; ".join(unique[:5]) + (f"; {len(unique) - 5} more" if len(unique) > 5 else ""),
                                    "expected": expected})
        note("schema_invalid_json", result["errors"], "JSON-LD that parses and names schema.org as context")
        note("schema_missing_required", [f"{row['type']} ({row['feature']}): {', '.join(row['missing_required'])}" for row in result["rows"]
                                         if row["missing_required"]], "all properties Google requires for the feature")
        note("schema_invalid_value", [f"{row['type']}: {problem}" for row in result["rows"] for problem in row["problems"]],
             "values in the documented format")
        note("schema_unknown_term", [f"{row['type']}: {term}" for row in result["rows"] for term in row["unknown_terms"]],
             "names that Schema.org defines, on the type that has them")
        note("schema_missing_recommended", [f"{row['type']}: {', '.join(row['missing_recommended'])}" for row in result["rows"]
                                            if row["missing_recommended"] and row["result"] == "requirements met"
                                            and not rules()["types"][rule_type(row["type"].split("/")[0]) or "Offer"].get("nested")],
             "recommended properties where the information is true and visible")
        note("schema_retired_feature", result["retired"], "no expectation of a rich result from this markup")
        note("schema_conflict", result["conflicts"], "one description per entity")
        note("schema_policy_risk", [risk for row in result["rows"] for risk in row["policy_risks"]], "markup that matches visible, eligible content")
        for item in parse_page(record)["items"]:
            if "JobPosting" in item["types"]:
                until = parse_lastmod(str(item["node"].get("validThrough") or "")[:10])
                if until and until < today:
                    note("schema_expired_job", [f"validThrough {item['node']['validThrough']} has passed"],
                         "a live job, or no JobPosting markup")
    issues = [make_issue(code, [item["url"] for item in items], population=urls, evidence=items) for code, items in found.items()]
    return rows, issues
