"""Build JSON-LD from facts.

A fact sheet names a type and its facts. A key is a Schema.org property (``datePublished`` or
``date_published``), a path (``offers.price``) or a short name (``price``). The builder finds the
right place for each fact, brings values into the documented format and refuses what it cannot
read with certainty. It never fills a gap: missing facts are listed, so that a person supplies them.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone, tzinfo
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple
from urllib.parse import urljoin, urlsplit

from .common import InputError
from .structured_data import as_list, rule_type, rules, types_of, validate_page, walk
from .vocabulary import PLAIN, expected, is_a, is_property, is_type, lineage, members, properties_of, suggestion, used_on, vocabulary

Facts = Dict[str, Any]

# --------------------------------------------------------------------------- short names

_ADDRESS = {"street": "streetAddress", "postal_code": "postalCode", "city": "addressLocality", "region": "addressRegion", "country": "addressCountry"}
_OFFER = {"price": "price", "currency": "priceCurrency", "availability": "availability", "condition": "itemCondition", "price_valid_until": "priceValidUntil", "shipping": "shippingDetails", "returns": "hasMerchantReturnPolicy", "sales_start": "validFrom",
          "offer_url": "url"}
_SPAN = {"low_price": "lowPrice", "high_price": "highPrice", "offer_count": "offerCount"}  # several sellers of one product
_RATING = {"rating": "ratingValue", "rating_count": "ratingCount", "review_count": "reviewCount", "best_rating": "bestRating", "worst_rating": "worstRating"}


def _under(parent: str, names: Dict[str, str]) -> Dict[str, str]:
    return {short: f"{parent}.{path}" for short, path in names.items()}


# Type -> short name -> path. A type also has the short names of its ancestors.
SHORT: Dict[str, Dict[str, str]] = {
    "Thing": {"images": "image", "profiles": "sameAs"},
    "PostalAddress": _ADDRESS,
    "Place": {**_under("address", _ADDRESS), "phone": "telephone", "latitude": "geo.latitude", "longitude": "geo.longitude", "opening_hours": "openingHoursSpecification",
              "closed": "openingHoursSpecification"},
    "Organization": {**_under("address", _ADDRESS), **_under("aggregateRating", _RATING), "phone": "telephone"},
    "Person": {**_under("address", _ADDRESS), "phone": "telephone"},
    "Offer": _OFFER,
    "AggregateOffer": _SPAN,
    "Product": {**_under("offers", {**_OFFER, **_SPAN}), **_under("aggregateRating", _RATING), "reviews": "review"},
    "ProductGroup": {"variants": "hasVariant", "group_id": "productGroupID"},
    "Service": {**_under("offers", _OFFER), **_under("aggregateRating", _RATING), "area": "areaServed"},
    "CreativeWork": {**_under("aggregateRating", _RATING), "published": "datePublished", "modified": "dateModified", "authors": "author", "author_url": "author.url",
                     "language": "inLanguage", "reviews": "review"},
    "Article": {"title": "headline"},
    "SoftwareApplication": _under("offers", _OFFER),
    "Recipe": {"ingredients": "recipeIngredient", "steps": "recipeInstructions", "servings": "recipeYield", "cuisine": "recipeCuisine", "category": "recipeCategory",
               "calories": "nutrition.calories"},
    "VideoObject": {"thumbnail": "thumbnailUrl", "uploaded": "uploadDate", "file": "contentUrl", "player": "embedUrl", "clips": "hasPart"},
    "ImageObject": {"file": "contentUrl", "credit": "creditText", "copyright": "copyrightNotice", "license_page": "acquireLicensePage"},
    "Clip": {"start": "startOffset", "end": "endOffset"},
    "ProfilePage": {name: f"mainEntity.{path}" for name, path in {
        "name": "name", "alternate_name": "alternateName", "image": "image", "description": "description", "profiles": "sameAs", "job_title": "jobTitle",
        "works_for": "worksFor", "identifier": "identifier"}.items()},
    "FAQPage": {"faq": "mainEntity"},
    "BreadcrumbList": {"breadcrumbs": "itemListElement"},
    "ItemList": {"items": "itemListElement"},
    "Review": {"rating": "reviewRating.ratingValue", "best_rating": "reviewRating.bestRating", "worst_rating": "reviewRating.worstRating", "text": "reviewBody",
               "date": "datePublished", "item": "itemReviewed"},
    "AggregateRating": {**_RATING, "item": "itemReviewed"},
    "Event": {**_under("offers", _OFFER), **_under("location.address", _ADDRESS), "place": "location.name", "start": "startDate", "end": "endDate", "status": "eventStatus",
              "mode": "eventAttendanceMode", "previous_start": "previousStartDate", "ticket_url": "offers.url"},
    "JobPosting": {**_under("jobLocation.address", _ADDRESS), "posted": "datePosted", "valid_until": "validThrough", "company": "hiringOrganization.name",
                   "company_url": "hiringOrganization.sameAs", "company_logo": "hiringOrganization.logo", "salary": "baseSalary", "salary_min": "baseSalary.value.minValue",
                   "salary_max": "baseSalary.value.maxValue", "salary_currency": "baseSalary.currency", "salary_unit": "baseSalary.value.unitText", "remote": "jobLocationType",
                   "applicant_country": "applicantLocationRequirements", "job_id": "identifier"},
}

# Type of an object that is given without one. For ASSUMED a person has to confirm the choice.
DEFAULT_TYPE: Dict[str, str] = {
    "offers": "Offer", "aggregateRating": "AggregateRating", "review": "Review", "reviewRating": "Rating", "brand": "Brand", "author": "Person", "creator": "Person",
    "contributor": "Person", "performer": "Person", "publisher": "Organization", "provider": "Organization", "seller": "Organization", "organizer": "Organization",
    "hiringOrganization": "Organization", "manufacturer": "Organization", "worksFor": "Organization", "parentOrganization": "Organization", "location": "Place",
    "jobLocation": "Place", "address": "PostalAddress", "geo": "GeoCoordinates", "openingHoursSpecification": "OpeningHoursSpecification", "itemListElement": "ListItem",
    "hasVariant": "Product", "nutrition": "NutritionInformation", "recipeInstructions": "HowToStep", "baseSalary": "MonetaryAmount", "identifier": "PropertyValue",
    "shippingDetails": "OfferShippingDetails", "shippingRate": "MonetaryAmount", "shippingDestination": "DefinedRegion", "deliveryTime": "ShippingDeliveryTime",
    "handlingTime": "QuantitativeValue", "transitTime": "QuantitativeValue", "hasMerchantReturnPolicy": "MerchantReturnPolicy", "contactPoint": "ContactPoint",
    "hasPart": "Clip", "acceptedAnswer": "Answer", "applicantLocationRequirements": "Country", "value": "QuantitativeValue", "logo": "ImageObject", "image": "ImageObject",
    "thumbnail": "ImageObject", "video": "VideoObject", "priceSpecification": "UnitPriceSpecification"}
ASSUMED = ("author", "creator", "contributor", "performer")
# A plain text for these becomes an object with a name, although Schema.org also accepts text.
NAMED = ("location", "jobLocation", "hiringOrganization", "applicantLocationRequirements")
NUMERIC = {"price", "lowPrice", "highPrice", "ratingValue", "bestRating", "worstRating", "latitude", "longitude", "position", "minValue", "maxValue"}
# The page address is no fact about these objects.
WITHOUT_URL = ("BreadcrumbList", "ItemList", "ImageObject", "Review", "AggregateRating", "Offer")
# Cells of a table that may hold several values, separated by |.
LIST_FACTS = {"image", "images", "profiles", "sameAs", "opening_hours", "closed", "ingredients", "steps", "varies_by", "alternate_names", "thumbnail", "employment_type", "author", "authors"}
VARIANT_FEATURES = ("color", "size", "suggestedAge", "suggestedGender", "material", "pattern")
# Items for which Google documents stars (review snippet page).
RATED = ("Book", "Course", "CreativeWorkSeason", "CreativeWorkSeries", "Episode", "Event", "Game", "HowTo", "LocalBusiness", "MediaObject", "Movie", "MusicPlaylist",
         "MusicRecording", "Organization", "Product", "Recipe", "SoftwareApplication")
_PLACEHOLDER = re.compile(r"(?i)^(n/?a|none|null|tbd|todo|x{3,}|-+|\?+|\.{3}|lorem ipsum.*|\[[^\]]*\]|\{\{.*\}\}|<[^>]*>|(your|insert|enter) .{1,40})$")
_SYMBOLS = {"\u20ac": "EUR", "\u00a3": "GBP", "\u20b9": "INR", "\u20a9": "KRW", "\u20ba": "TRY", "\u20b4": "UAH", "\u20bd": "RUB", "\u09f3": "BDT", "z\u0142": "PLN", "us$": "USD",
            "chf": "CHF"}
_DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


@dataclass
class Draft:
    """One object built from facts, with everything a person has to know about it."""

    kind: str
    url: Optional[str]
    node: Dict[str, Any]
    problems: List[str] = field(default_factory=list)   # values that could not be used
    notes: List[str] = field(default_factory=list)      # assumptions and advice
    sources: Dict[str, str] = field(default_factory=dict)  # property -> where the fact came from


# --------------------------------------------------------------------------- reading values

def parse_number(text: Any) -> float:
    """Read 1299, 1299.00, 1,299.00 or 1.299,00. Raises ValueError for text and for ambiguous numbers."""
    if isinstance(text, bool):
        raise ValueError("is not a number")
    if isinstance(text, (int, float)):
        return float(text)
    compact = re.sub(r"[\s\u00a0\u202f']", "", str(text))
    if not re.fullmatch(r"-?[\d.,]*\d", compact):
        raise ValueError(f"{str(text)[:40]!r} is not a number")
    marks = [char for char in compact if char in ".,"]
    if not marks:
        return float(compact)
    if len(set(marks)) == 2:
        decimal = compact[max(compact.rfind("."), compact.rfind(","))]
        whole = compact.replace("," if decimal == "." else ".", "")
        if whole.count(decimal) > 1:
            raise ValueError(f"{str(text)[:40]!r} is not a number")
        return float(whole.replace(decimal, "."))
    mark, tail = marks[0], compact.rsplit(marks[0], 1)[1]
    if len(marks) > 1:
        return float(compact.replace(mark, ""))
    if len(tail) == 3 and compact.split(mark)[0].lstrip("-") not in ("", "0"):
        raise ValueError(f"{str(text)[:40]!r} can mean {compact.replace(mark, '')} or {compact.replace(mark, '.')}; write it without a thousands separator")
    return float(compact.replace(mark, "."))


def split_currency(text: str) -> Tuple[str, Optional[str]]:
    """'189,00 \u20ac' -> ('189,00', 'EUR'). A bare dollar sign stays, because several currencies use it."""
    rest = text.strip()
    code = re.search(r"\b([A-Z]{3})\b", rest)
    if code:
        return rest.replace(code[1], "").strip(), code[1]
    for symbol, name in _SYMBOLS.items():
        if symbol in rest.lower():
            return re.sub(re.escape(symbol), "", rest, flags=re.I).strip(), name
    return rest, None


def parse_duration(text: str) -> str:
    """'1 h 30 min' -> 'PT1H30M'. ISO values pass through."""
    value = text.strip()
    if re.fullmatch(r"P(?=.)(\d+[YMWD])*(T(?=.)(\d+H)?(\d+M)?(\d+(\.\d+)?S)?)?", value):
        return value
    total = {"d": 0, "h": 0, "m": 0, "s": 0}
    rest = value.lower()
    for number, unit in re.findall(r"(\d+)\s*(days?|d|hours?|hrs?|h|minutes?|mins?|m|seconds?|secs?|s)\b", rest):
        total[unit[0]] += int(number)
        rest = re.sub(rf"\b{number}\s*{unit}\b", "", rest, count=1)
    if not any(total.values()) or re.sub(r"[\s,]|and", "", rest):
        raise ValueError(f"{value[:40]!r} is not a duration; write for example 45 min, 1 h 30 min or PT45M")
    clock = "".join(f"{total[key]}{key.upper()}" for key in "hms" if total[key])
    return "P" + (f"{total['d']}D" if total["d"] else "") + (f"T{clock}" if clock else "")


def read_zone(text: str) -> tzinfo:
    """Read +01:00 or a name such as Europe/Berlin."""
    match = re.fullmatch(r"([+-])(\d{2}):?(\d{2})", text.strip())
    if match:
        offset = timedelta(hours=int(match[2]), minutes=int(match[3]))
        return timezone(-offset if match[1] == "-" else offset)
    if text.strip().upper() in ("Z", "UTC"):
        return timezone.utc
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo(text.strip())
    except Exception as exc:  # unknown name, or a system without time zone data
        raise InputError(f"--timezone: {text!r} is unknown here ({type(exc).__name__}). Give the offset that is valid on the date, such as +02:00, "
                         "or install the time zone data with 'pip install tzdata'") from exc


def parse_moment(text: str, zone: Optional[tzinfo]) -> str:
    """Return an ISO date or date with time and offset."""
    value = re.sub(r"\s+", " ", text.strip())
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        datetime.strptime(value, "%Y-%m-%d")
        return value
    match = re.fullmatch(r"(\d{4}-\d{2}-\d{2})[T ](\d{1,2}:\d{2})(:\d{2})?(?:\.\d+)?\s?(Z|[+-]\d{2}:?\d{2})?", value)
    if match:
        moment = datetime.strptime(f"{match[1]} {match[2]}{match[3] or ':00'}", "%Y-%m-%d %H:%M:%S")
        if match[4]:
            offset = "+00:00" if match[4] == "Z" else match[4] if ":" in match[4] else f"{match[4][:3]}:{match[4][3:]}"
            return moment.isoformat() + offset
        if zone is None:
            raise ValueError(f"{value!r} has no UTC offset; write for example {match[1]}T{match[2]}+01:00, or pass --timezone")
        return moment.replace(tzinfo=zone).isoformat()
    for pattern in ("%d.%m.%Y", "%d %B %Y", "%B %d, %Y", "%d %b %Y", "%b %d, %Y"):
        try:
            return datetime.strptime(value, pattern).date().isoformat()
        except ValueError:
            continue
    if re.fullmatch(r"\d{1,2}/\d{1,2}/\d{2,4}", value):
        raise ValueError(f"{value!r} can mean two different days; write it as 2026-12-31")
    raise ValueError(f"{value[:40]!r} is not a date; write 2026-12-31 or 2026-12-31T18:00+01:00")


def _clock(text: str) -> str:
    match = re.fullmatch(r"(\d{1,2})(?:[:.](\d{2}))?(?::\d{2})?\s*(am|pm)?", text.strip().lower())
    hour, minute = (int(match[1]), int(match[2] or 0)) if match else (99, 0)
    if match and match[3]:
        hour = hour % 12 + (12 if match[3] == "pm" else 0)
    if hour > 23 and (hour, minute) != (24, 0) or minute > 59:
        raise ValueError(f"{text.strip()[:20]!r} is not a time")
    return "23:59" if hour == 24 else f"{hour:02d}:{minute:02d}"


def _day_range(text: str) -> List[str]:
    found = []
    for part in re.split(r"[,&+/]|\band\b", text):
        names = [next((day for day in _DAYS if len(name.strip()) > 1 and day.lower().startswith(name.strip().lower())), None) for name in re.split(r"-|\u2013|\bto\b", part)]
        if None in names or not 1 <= len(names) <= 2:
            raise ValueError(f"{part.strip()[:30]!r} is not a day of the week")
        first, last = _DAYS.index(names[0]), _DAYS.index(names[-1])
        found += [_DAYS[(first + step) % 7] for step in range((last - first) % 7 + 1)]
    return list(dict.fromkeys(found))


def parse_hours(text: str) -> List[Facts]:
    """'Mon-Fri 10:00-19:00' or 'Sat 9-12, 14-18' -> opening hours. 'Sun closed' and '24/7' work as well."""
    value = text.strip()
    if value == "24/7":
        return [{"dayOfWeek": list(_DAYS), "opens": "00:00", "closes": "23:59"}]
    match = re.fullmatch(r"([A-Za-z][A-Za-z\s,&+/\u2013-]*?)[\s:]+(closed|\d.*)", value, re.I)
    if not match:
        raise ValueError(f"{value[:50]!r} are not opening hours; write for example Mon-Fri 10:00-19:00")
    days = _day_range(match[1])
    if match[2].lower() == "closed":
        return [{"dayOfWeek": days, "opens": "00:00", "closes": "00:00"}]
    hours = []
    for span in re.split(r"\s*(?:,|;|\band\b)\s*", match[2]):
        ends = re.split(r"\s*(?:-|\u2013|\bto\b)\s*", span)
        if len(ends) != 2:
            raise ValueError(f"{span[:30]!r} is not a time span such as 10:00-19:00")
        hours.append({"dayOfWeek": days, "opens": _clock(ends[0]), "closes": _clock(ends[1])})
    return hours


def match_member(text: str, enumeration: str) -> Optional[str]:
    """Find the enumeration value a person means: 'in stock' -> InStock, 'new' -> NewCondition."""
    plain = re.sub(r"[^a-z0-9]", "", re.sub(r"^https?://(www\.)?schema\.org/", "", text.strip()).lower())
    synonyms = {"available": "instock", "yes": "instock", "unavailable": "outofstock", "no": "outofstock"} if enumeration == "ItemAvailability" else {}
    plain = synonyms.get(plain, plain)
    names = {re.sub(r"[^a-z0-9]", "", name.lower()): name for name in members(enumeration)}
    if plain in names:
        return names[plain]
    # Words of the enumeration's own name may be left out: scheduled -> EventScheduled.
    words = [word.lower() for word in re.findall(r"[A-Z][a-z]+", enumeration)]
    for full, name in names.items():
        shorter = full
        for word in words:
            shorter = re.sub(f"^{word}|{word}$", "", shorter)
        if shorter and shorter == plain:
            return name
    close = [name for full, name in names.items() if len(plain) > 2 and plain in full]
    return close[0] if len(close) == 1 else None


# --------------------------------------------------------------------------- the builder

def _camel(key: str) -> str:
    return re.sub(r"_([a-z])", lambda match: match[1].upper(), key)


def find_path(kind: str, key: str) -> Optional[str]:
    """The property path that a key means for a type: price -> offers.price, date_published -> datePublished."""
    head, _, rest = key.partition(".")
    tail = f".{rest}" if rest else ""
    for ancestor in lineage(kind):
        if head in SHORT.get(ancestor, {}):
            return SHORT[ancestor][head] + tail
    # Actions describe their input with names such as startOffset-input.
    return next((name + tail for name in (head, _camel(head)) if re.sub(r"-(input|output)$", "", name) in properties_of(kind)), None)


class Builder:
    """Turns the facts of one object into a JSON-LD node. Problems and notes are collected, not raised."""

    def __init__(self, base: Optional[str] = None, zone: Optional[tzinfo] = None) -> None:
        self.base, self.zone = base, zone
        self.problems: List[str] = []
        self.notes: List[str] = []

    def problem(self, text: str) -> None:
        if text not in self.problems:
            self.problems.append(text)

    def note(self, text: str) -> None:
        if text not in self.notes:
            self.notes.append(text)

    # ------------------------------------------------------------------ names

    def locate(self, kind: str, key: str, where: str) -> Optional[str]:
        """Find the property path behind a key, or report why there is none."""
        found = find_path(kind, key)
        if found:
            return found
        camel = _camel(key.partition(".")[0])
        if is_property(camel):
            self.problem(f"{where}{key}: Schema.org does not define {camel} for {kind}, only for {', '.join(used_on(camel)[:4])}")
        else:
            options = set(properties_of(kind)) | {name for ancestor in lineage(kind) for name in SHORT.get(ancestor, {})}
            probable = suggestion(key, options)
            self.problem(f"{where}{key}: unknown fact for {kind}" + (f"; did you mean {probable}?" if probable else ""))
        return None

    def nested_type(self, parent: str, name: str, facts: Facts, where: str) -> Optional[str]:
        """Choose the type of a nested object: given, usual or the only possible one."""
        given = facts.get("type") or facts.get("@type")
        if isinstance(given, list):
            given = given[0]
        if given:
            if not is_type(given):
                probable = suggestion(str(given), vocabulary()["types"])
                self.problem(f"{where}: type {given} does not exist" + (f"; did you mean {probable}?" if probable else ""))
                return None
            if not any(is_a(given, option) for option in expected(name)) and not is_a(given, "Role"):
                self.problem(f"{where}: {given} does not fit; {name} takes {', '.join(expected(name)[:5])}")
            return given
        if name == "offers" and {"lowPrice", "low_price"} & set(facts):
            return "AggregateOffer"
        if name == "mainEntity":
            usual = {"ProfilePage": "Person", "FAQPage": "Question"}.get(parent)
        else:
            usual = DEFAULT_TYPE.get(name)
        things = [option for option in expected(name) if option not in PLAIN]
        usual = usual or (things[0] if len(things) == 1 else None)
        if usual is None:
            self.problem(f"{where}: add a type, one of {', '.join(things[:6])}")
        elif name in ASSUMED or (parent, name) == ("ProfilePage", "mainEntity"):
            self.note(f"{where} was taken as {usual}. If it is something else, give its type, for example {{\"type\": \"Organization\"}}")
        return usual

    # ------------------------------------------------------------------ facts -> tree of properties

    def unfold(self, kind: str, facts: Facts, where: str = "") -> Facts:
        """Replace short names by property names, on all levels. Values stay as they are."""
        tree: Facts = {"@type": kind}
        if facts.get("@id") or facts.get("id"):
            tree["@id"] = facts.get("@id") or facts["id"]
        for key, value in facts.items():
            if key.startswith("_") or key in ("type", "@type", "@context", "@id", "id") or value is None or value == "" or value == [] or value == {}:
                continue
            path = self.locate(kind, key, where)
            if path is None:
                continue
            try:
                value = self._prepare(kind, key, path.split(".")[-1], value, facts)
            except ValueError as exc:
                self.problem(f"{where}{key}: {exc}")
                continue
            if isinstance(value, str) and path.split(".")[-1] in ("price", "lowPrice", "highPrice"):
                value, currency = split_currency(value)
                if currency:
                    self._put(tree, [*path.split(".")[:-1], "priceCurrency"], currency, where)
            self._put(tree, path.split("."), value, where)
        return {name: value if name.startswith("@") else self._unfold_value(kind, name, value, f"{where}{name}") for name, value in tree.items()}

    def _unfold_value(self, kind: str, name: str, value: Any, where: str) -> Any:
        if isinstance(value, list):
            return [self._unfold_value(kind, name, item, f"{where}[{number}]") for number, item in enumerate(value)]
        if not isinstance(value, dict) or set(value) == {"@id"}:
            return value
        nested = self.nested_type(kind, name, value, where)
        return self.unfold(nested, value, f"{where}.") if nested else {}

    def _put(self, tree: Facts, path: Sequence[str], value: Any, where: str) -> None:
        """Store a value below a path. Several facts may meet in one object: author and author_url."""
        here = tree
        for name in path[:-1]:
            inner = here.get(name)
            if isinstance(inner, str):
                inner = {"name": inner}
            elif not isinstance(inner, dict):
                if inner:
                    self.problem(f"{where}{'.'.join(path)}: {name} is a list; write the value into its entries")
                    return
                inner = {}
            here[name] = inner
            here = inner
        last, present = path[-1], here.get(path[-1])
        if present is None:
            here[last] = value
        elif isinstance(present, dict) and isinstance(value, str):
            present.setdefault("name", value)
        elif isinstance(present, dict) and isinstance(value, dict):
            present.update(value)
        elif last == "openingHoursSpecification":
            here[last] = [*as_list(present), *as_list(value)]
        elif present != value:
            self.problem(f"{where}{'.'.join(path)}: given twice, as {str(present)[:40]!r} and {str(value)[:40]!r}")

    def _prepare(self, kind: str, key: str, name: str, value: Any, facts: Facts) -> Any:
        """Turn the compact notations for hours, breadcrumbs, shipping and others into objects."""
        items = as_list(value)
        if key == "closed":
            found = []
            for item in items:
                days = re.findall(r"\d{4}-\d{2}-\d{2}", str(item))
                if not 1 <= len(days) <= 2:
                    raise ValueError(f"{str(item)[:40]!r}: write a day or a span such as 2026-12-24/2026-12-26")
                found.append({"opens": "00:00", "closes": "00:00", "validFrom": days[0], "validThrough": days[-1]})
            return found
        if name == "openingHoursSpecification":
            hours = [entry for item in items for entry in ([item] if isinstance(item, dict) else parse_hours(str(item)))]
            for entry in hours:
                if str(entry.get("closes")) < str(entry.get("opens")):
                    self.note(f"{key}: {entry['opens']}-{entry['closes']} ends on the next day; write the time as 17:00 if the afternoon is meant")
            return hours
        if name == "itemListElement":
            return [self._list_item(kind, number, item) for number, item in enumerate(items, start=1)]
        if key == "faq":
            pairs = [(item.get("question"), item.get("answer")) if isinstance(item, dict) else tuple(item) if isinstance(item, (list, tuple)) else (item,) for item in items]
            if any(len(pair) != 2 or not all(pair) for pair in pairs):
                raise ValueError("write pairs of question and answer")
            return [{"name": question, "acceptedAnswer": {"text": answer}} for question, answer in pairs]
        if key == "steps":
            return [item if isinstance(item, dict) else {"text": item} for item in items]
        if key == "calories":
            return value if isinstance(value, str) and not value.strip().isdigit() else f"{value} calories"
        if name == "variesBy":
            names = [re.sub(r"^https?://schema\.org/", "", str(item)) for item in items]
            wrong = [item for item in names if item not in VARIANT_FEATURES]
            if wrong:
                raise ValueError(f"{', '.join(wrong)}: Google supports {', '.join(VARIANT_FEATURES)}")
            return [f"https://schema.org/{item}" for item in names]
        if key == "remote":
            wanted = str(value).strip().lower()
            return "TELECOMMUTE" if wanted in ("true", "yes", "1", "telecommute") else None
        if key == "applicant_country":
            return [{"name": item} if isinstance(item, str) else item for item in items]
        if key == "job_id":
            company = facts.get("company") or facts.get("hiringOrganization")
            return {"name": company.get("name") if isinstance(company, dict) else company, "value": str(value)}
        if key == "salary" and isinstance(value, dict) and not {"value", "@type"} & set(value):
            amount = {"minValue": value.get("min"), "maxValue": value.get("max"), "value": value.get("amount"), "unitText": value.get("unit")}
            return {"currency": value.get("currency"), "value": amount}
        if name == "shippingDetails":
            return [self._shipping(item) for item in items]
        if name == "hasMerchantReturnPolicy":
            return [self._returns(item) for item in items]
        return value

    @staticmethod
    def _list_item(kind: str, number: int, item: Any) -> Facts:
        """An entry of a breadcrumb trail or list: 'Name', ['Name', 'URL'], 'URL' or an object."""
        if isinstance(item, (list, tuple)):
            if len(item) not in (1, 2):
                raise ValueError(f"entry {number}: write a name, or a name and an address")
            return {"position": number, "name": item[0], **({"item": item[1]} if len(item) == 2 and item[1] else {})}
        if isinstance(item, dict):
            if kind == "BreadcrumbList" or item.get("@type") == "ListItem" or item.get("type") == "ListItem":
                target = item.get("item") or item.get("url")
                return {"position": item.get("position") or number, "name": item.get("name"), **({"item": target} if target else {})}
            return {"position": number, "item": item}
        if kind != "BreadcrumbList" and re.match(r"https?://|/", str(item)):
            return {"position": number, "url": item}
        return {"position": number, "name": item}

    @staticmethod
    def _shipping(item: Any) -> Facts:
        """{cost, currency, country, handling_days: [0, 1], transit_days: [1, 3]}"""
        if not isinstance(item, dict):
            raise ValueError("write an object with cost, currency, country, handling_days and transit_days")
        if not {"cost", "country", "handling_days", "transit_days"} & set(item):
            return item
        unknown = set(item) - {"cost", "currency", "country", "region", "handling_days", "transit_days"}
        if unknown:
            raise ValueError(f"unknown: {', '.join(sorted(unknown))}. Known: cost, currency, country, region, handling_days, transit_days")

        def days(key: str) -> Facts:
            span = item[key] if isinstance(item[key], list) else [item[key]] * 2
            return {"minValue": span[0], "maxValue": span[-1], "unitCode": "DAY"}
        times = {name: days(key) for name, key in (("handlingTime", "handling_days"), ("transitTime", "transit_days")) if item.get(key) is not None}
        place = {"addressCountry": item.get("country"), "addressRegion": item.get("region")}
        return {"shippingRate": {"value": item.get("cost"), "currency": item.get("currency")}, "shippingDestination": place, **({"deliveryTime": times} if times else {})}

    @staticmethod
    def _returns(item: Any) -> Facts:
        """{days: 30, country, method: by mail, fees: free}. days: 0 means that returns are not accepted."""
        if not isinstance(item, dict):
            raise ValueError("write an object with days, country, method and fees")
        if not {"days", "country", "method", "fees"} & set(item):
            return item
        unknown = set(item) - {"days", "country", "method", "fees"}
        if unknown:
            raise ValueError(f"unknown: {', '.join(sorted(unknown))}. Known: days, country, method, fees")
        days = item.get("days")
        if days is None:
            raise ValueError("days is missing: a number, 0 for no returns, or unlimited")
        if str(days).strip().lower() == "unlimited":
            window: Facts = {"returnPolicyCategory": "MerchantReturnUnlimitedWindow"}
        elif int(parse_number(days)) == 0:
            window = {"returnPolicyCategory": "MerchantReturnNotPermitted"}
        else:
            window = {"returnPolicyCategory": "MerchantReturnFiniteReturnWindow", "merchantReturnDays": days}
        return {"applicableCountry": item.get("country"), **window, "returnMethod": item.get("method"), "returnFees": item.get("fees")}

    # ------------------------------------------------------------------ tree -> node

    def node(self, tree: Facts, where: str = "") -> Dict[str, Any]:
        """Convert all values of an unfolded tree."""
        kind = tree["@type"]
        node: Dict[str, Any] = {"@type": kind}
        if tree.get("@id"):
            node["@id"] = self.address(str(tree["@id"]), f"{where}@id")
        for name, value in tree.items():
            if name.startswith("@"):
                continue
            if name in vocabulary()["superseded"]:
                self.note(f"{where}{name} is replaced by {vocabulary()['superseded'][name]} in Schema.org")
            values = [self.value(kind, name, item, f"{where}{name}") for item in as_list(value)]
            kept = [item for item in values if item not in (None, "", {}, [])]
            if kept:
                node[name] = kept if len(kept) > 1 or name in ("itemListElement", "hasVariant") else kept[0]
        return node if len(node) > 1 else {}

    def value(self, kind: str, name: str, value: Any, where: str) -> Any:
        """Convert one value into the form Schema.org and Google document for the property."""
        if isinstance(value, dict):
            return value if set(value) == {"@id"} else self.node(value, f"{where}.") if value.get("@type") else None
        if value is None or isinstance(value, str) and not value.strip():
            return None
        if isinstance(value, str) and _PLACEHOLDER.match(value.strip()):
            self.problem(f"{where}: {value.strip()[:40]!r} looks like a placeholder; give the real value or leave it out")
            return None
        try:
            return self._convert(kind, name, value, where)
        except ValueError as exc:
            self.problem(f"{where}: {exc}")
            return None

    def _convert(self, kind: str, name: str, value: Any, where: str) -> Any:
        takes = set(expected(name))
        text = re.sub(r"\s+", " ", str(value)).strip()
        if name.endswith(("-input", "-output")):
            return text
        if name == "employmentType":
            allowed = rules()["enumerations"]["employmentType"]
            wanted = re.sub(r"[\s-]+", "_", text.upper())
            if wanted not in allowed:
                raise ValueError(f"{text!r} is unknown; Google documents {', '.join(allowed)}")
            return wanted
        if name in ("priceCurrency", "currency"):
            if not re.fullmatch(r"[A-Za-z]{3}", text):
                raise ValueError(f"{text!r} is not a currency code; write three letters such as EUR")
            return text.upper()
        if name == "unitText" and kind == "QuantitativeValue":
            return text.upper()
        for enumeration in (option for option in takes if is_a(option, "Enumeration")):
            found = match_member(text, enumeration)
            if found:
                return found if enumeration == "DayOfWeek" else f"https://schema.org/{found}"
            if not takes & {"Text", "URL"} and len(takes) == 1:
                raise ValueError(f"{text!r} is unknown; use one of {', '.join(members(enumeration)[:14])}")
        if takes and takes <= {"Date", "DateTime"}:
            moment = parse_moment(text, self.zone)
            if isinstance(self.zone, timezone) and self.zone != timezone.utc and "T" in moment and not re.search(r"(Z|[+-]\d{2}:?\d{2})$", text[11:]):
                self.note(f"{where}: the offset {moment[-6:]} was added; check it for daylight saving time on this date")
            return moment
        if takes == {"Time"}:
            return _clock(text)
        if "Duration" in takes and "Text" not in takes:
            return parse_duration(text)
        if takes == {"Boolean"}:
            if text.lower() not in ("true", "false", "yes", "no"):
                raise ValueError(f"{text!r} is not yes or no")
            return text.lower() in ("true", "yes")
        if name in NUMERIC or takes & {"Number", "Integer"} and not takes & {"Text", "URL"} or name == "value" and kind in ("MonetaryAmount", "QuantitativeValue"):
            if name in ("price", "lowPrice", "highPrice") and "$" in text:
                raise ValueError(f"{text!r}: several currencies use this sign; write the number, and the code as currency")
            number = parse_number(value)
            return int(number) if number == int(number) else number
        if name in ("item", "url") or "URL" in takes and ("Text" not in takes or re.match(r"https?://", text, re.I)):
            return self.address(text, where)
        if any(is_a(option, "Quantity") for option in takes):
            return text  # amounts with a unit are written as text, such as 390 calories
        if name in NAMED or not takes & {"Text", "URL"}:
            return self._named(kind, name, text, where)
        if name == "address":
            raise ValueError("write street, postal_code, city and country as separate facts")
        if kind in ("JobPosting", "Answer") and name in ("description", "text"):
            return str(value).strip()  # these may contain HTML
        plain = re.sub(r"\s+", " ", re.sub(r"</?[a-zA-Z][^>]*>", " ", text)).strip()
        if plain != text:
            self.note(f"{where}: HTML tags were removed")
        return plain

    def _named(self, kind: str, name: str, text: str, where: str) -> Any:
        """Text for a property that takes objects: the name of the object, or a reference to it."""
        if re.match(r"https?://", text):
            if "#" in text:
                return {"@id": text}
            raise ValueError(f"{text[:60]!r} is only an address; give name and url")
        nested = self.nested_type(kind, name, {}, where)
        return {"@type": nested, "name": text} if nested else None

    def address(self, text: str, where: str) -> str:
        """Make an absolute http(s) address."""
        absolute = urljoin(self.base, text) if self.base and not re.match(r"[a-z][a-z0-9+.-]*:", text, re.I) else text
        parts = urlsplit(absolute)
        if parts.scheme.lower() not in ("http", "https") or not parts.netloc or re.search(r"\s", absolute):
            hint = "" if self.base or re.match(r"[a-z]+:", text, re.I) else "; relative addresses need --base-url or the url of the page"
            raise ValueError(f"{text[:80]!r} is not a complete web address{hint}")
        return absolute


def merge(base: Facts, extra: Facts) -> Facts:
    """Put one tree over another. Later facts win, objects of the same type are completed."""
    result = dict(base)
    for name, value in extra.items():
        present = result.get(name)
        same = isinstance(present, dict) and isinstance(value, dict) and present.get("@type") == value.get("@type")
        result[name] = merge(present, value) if same else value
    return result


# --------------------------------------------------------------------------- complete objects

def build(kind: str, layers: Sequence[Tuple[str, Facts]], url: Optional[str] = None, base: Optional[str] = None, zone: Optional[tzinfo] = None) -> Draft:
    """Build one object from several sources of facts, the weakest first.

    ``layers`` holds pairs of (name of the source, facts). Problems in facts that were read from
    a page are only noted, because nobody typed them.
    """
    if not is_type(kind):
        probable = suggestion(kind, vocabulary()["types"])
        raise InputError(f"Schema.org has no type {kind!r}" + (f"; did you mean {probable}?" if probable else ""))
    address = next((str(facts["url"]) for _, facts in reversed(layers) if facts.get("url")), None) or url
    builder = Builder(base or address, zone)
    tree: Facts = {"@type": kind}
    sources: Dict[str, str] = {}
    for source, facts in layers:
        reader = builder if source not in PAGE_SOURCES else Builder(base or address, zone)
        part = reader.unfold(kind, facts)
        if reader is not builder:
            for text in [*reader.problems, *facts.get("_left_out", [])]:
                builder.note(f"left out from the {source}: {text}")
        sources.update({name: source for name in part if not name.startswith("@")})
        tree = merge(tree, part)
    if kind in WITHOUT_URL:
        tree.pop("url", None)
    node = builder.node(tree) or {"@type": kind}
    draft = Draft(kind, builder.address(address, "url") if address else None, node, builder.problems, builder.notes, sources)
    _complete(draft)
    _advise(draft)
    return draft


PAGE_SOURCES = ("page", "existing markup")


def _complete(draft: Draft) -> None:
    """Add what follows from the address of the page. These are no new facts."""
    node, url = draft.node, draft.url
    if not url:
        return
    if "url" not in node and draft.kind not in WITHOUT_URL and "url" in properties_of(draft.kind):
        node["url"] = url
    if is_a(draft.kind, "Article"):
        node.setdefault("mainEntityOfPage", url)
    if is_a(draft.kind, "Product"):
        for offer in as_list(node.get("offers")):
            if isinstance(offer, dict) and offer.get("@type") == "Offer":
                offer.setdefault("url", url)


def _advise(draft: Draft) -> None:
    """Advice from Google's documentation that no format check can give."""
    node, kind = draft.node, draft.kind
    if node.get("aggregateRating") or node.get("review"):
        if not any(is_a(kind, item) for item in RATED):
            draft.notes.append(f"Google shows no stars for {kind}; supported are {', '.join(RATED[:3])}, Product, Recipe and others")
        if node.get("review"):
            draft.notes.append("mark up all reviews that the page shows, not a selection")
    for item, _ in walk(node):
        phone, country = item.get("telephone"), item.get("addressCountry")
        if isinstance(phone, str) and not phone.startswith("+"):
            draft.notes.append(f"telephone {phone!r} should start with the country code, for example +49")
        if isinstance(country, str) and not re.fullmatch(r"[A-Z]{2}", country):
            draft.notes.append(f"addressCountry {country!r}: Google recommends the two-letter code, for example DE")
        if "Person" in types_of(item) and isinstance(item.get("name"), str) and re.match(r"(?i)(by|von|von:|author:?)\s", item["name"]):
            draft.notes.append(f"author name {item['name']!r}: write only the name")
    if kind == "LocalBusiness":
        draft.notes.append("Google asks for the most specific type that is true, such as Dentist, Restaurant or ShoeStore")
    if kind == "ItemList":
        listed = [entry.get("item") for entry in as_list(node.get("itemListElement")) if isinstance(entry.get("item"), dict)]
        kinds = {name for item in listed for name in types_of(item)}
        if "Course" in kinds and len(listed) < 3:
            draft.problems.append(f"itemListElement: Google needs at least three courses, found {len(listed)}")
        if kinds and not all(any(is_a(name, option) for option in ("Course", "Movie", "Recipe", "Restaurant")) for name in kinds):
            draft.notes.append("Google shows lists only for courses, movies, recipes and restaurants")
    retired = rules()["retired"].get(kind)
    if retired:
        draft.notes.append(f"{retired} The markup is valid, but Google shows nothing for it")
    draft.notes[:] = list(dict.fromkeys(draft.notes))


ORDER = ("Organization", "LocalBusiness", "WebSite", "WebPage", "BreadcrumbList")


def assemble(drafts: Sequence[Draft]) -> Dict[str, Any]:
    """Combine the objects of one page. Several objects become a graph whose parts refer to each other."""
    if len(drafts) == 1:
        return {"@context": "https://schema.org", **drafts[0].node}
    by_kind: Dict[str, Dict[str, Any]] = {}
    nodes = []
    used: Dict[str, int] = {}
    for draft in sorted(drafts, key=lambda item: next((number for number, kind in enumerate(ORDER) if is_a(item.kind, kind)), len(ORDER))):
        node = dict(draft.node)
        if "@id" not in node and draft.url:
            parts = urlsplit(draft.url)
            site = f"{parts.scheme}://{parts.netloc}/"
            if is_a(draft.kind, "WebPage"):
                name = draft.url
            elif draft.kind == "WebSite" or is_a(draft.kind, "Organization") and not is_a(draft.kind, "LocalBusiness"):
                name = f"{site}#{'website' if draft.kind == 'WebSite' else 'organization'}"
            else:
                name = f"{draft.url.split('#')[0]}#{draft.kind.lower()}"
            used[name] = used.get(name, 0) + 1
            node = {"@type": node.pop("@type"), "@id": name if used[name] == 1 else f"{name}-{used[name]}", **node}
        nodes.append(node)
        for kind in ORDER:
            if is_a(draft.kind, kind):
                by_kind.setdefault(kind, node)

    def refer(owner: Optional[Dict[str, Any]], name: str, target: Optional[Dict[str, Any]]) -> None:
        if owner is None or target is None or owner is target or not target.get("@id"):
            return
        present = owner.get(name)
        # The same company, given once more by name only, becomes a reference as well.
        if present is None or isinstance(present, dict) and set(present) == {"@type", "name"} and present["name"] == target.get("name"):
            owner[name] = {"@id": target["@id"]}
    refer(by_kind.get("WebSite"), "publisher", by_kind.get("Organization"))
    refer(by_kind.get("WebPage"), "isPartOf", by_kind.get("WebSite"))
    refer(by_kind.get("WebPage"), "breadcrumb", by_kind.get("BreadcrumbList"))
    for node in nodes:
        if is_a(node["@type"], "Article"):
            refer(node, "publisher", by_kind.get("Organization"))
            refer(node, "isPartOf", by_kind.get("WebPage"))
    return {"@context": "https://schema.org", "@graph": nodes}


def script(markup: Dict[str, Any]) -> str:
    """The block for the HTML. '<' is escaped, so that no text can close the script element."""
    return '<script type="application/ld+json">\n' + json.dumps(markup, ensure_ascii=False, indent=2).replace("<", "\\u003c") + "\n</script>\n"


# --------------------------------------------------------------------------- checks of the finished markup

def check(markup: Dict[str, Any], url: Optional[str], text: str = "", reviews_of_others: bool = False) -> Dict[str, Any]:
    """Run the validator of this toolkit over the markup. Returns gaps, faults, refusals and Google's features."""
    record = {"url": url or "https://example.com/", "jsonld": [{"raw": json.dumps(markup, ensure_ascii=False)}], "visible_text": text}
    page = validate_page(record)
    main = {re.sub(r"\(root\)", "", row["path"]): row for row in page["rows"] if re.fullmatch(r"\(root\)|@graph\[\d+\]", row["path"])}

    def owner(row: Dict[str, Any]) -> Tuple[str, str]:
        """Type of the main object a row belongs to, and the path below it."""
        match = re.match(r"(@graph\[\d+\])?\.?(.*)", "" if row["path"] == "(root)" else row["path"])
        return main[match[1] or ""]["type"], match[2]
    refused = [] if reviews_of_others else [f"{risk}. Leave out ratings and reviews, then the rest can be generated"
                                            for row in page["rows"] for risk in row["policy_risks"] if "about itself" in risk]
    for node, _ in walk(markup):
        until = str(node.get("validThrough") or "")[:10]
        if "JobPosting" in types_of(node) and until and until < datetime.now(timezone.utc).date().isoformat():
            refused.append(f"the job expired on {until}; Google asks for the markup to be removed")
    features = {}
    for row in main.values():
        if row["feature"]:
            features[row["feature"]] = row["result"]
            features.update({"Merchant listing": row["merchant_listing"]} if "merchant_listing" in row else {})
    return {
        # Pairs of main type and gap, such as ("Product", "offers: price").
        "missing": [(owner(row)[0], f"{owner(row)[1]}: {name}" if owner(row)[1] else name) for row in page["rows"] for name in row["missing_required"]],
        "recommended": [(row["type"], name) for row in main.values() for name in row["missing_recommended"]],
        "faults": [*page["errors"], *(f"{row['type']}: {text}" for row in page["rows"] for text in [*row["problems"], *row["unknown_terms"]])],
        "refused": refused, "features": features}


# Values a visitor must be able to see. Addresses, dates and codes are left out, because pages show them in many forms.
VISIBLE = ("name", "headline", "title", "ratingValue", "reviewCount", "ratingCount", "price", "lowPrice", "highPrice", "telephone", "streetAddress", "postalCode", "addressLocality",
           "jobTitle", "recipeIngredient", "reviewBody")
WORD = re.compile(r"\w+")


def unseen(markup: Dict[str, Any], text: str) -> List[str]:
    """Values in the markup that the visible text of the page does not contain."""
    def flat(value: str) -> str:
        return f" {' '.join(re.findall(WORD, value.lower()))} "
    words, digits = flat(text), re.sub(r"\D", "", text)
    numbers = set()
    for token in re.findall(r"\d[\d.,\s\u00a0\u202f']*\d|\d", text):
        for reading in {token, *token.split()}:
            compact = re.sub(r"[\s\u00a0\u202f']", "", reading)
            for candidate in (compact.replace(",", ""), compact.replace(".", "").replace(",", ".")):
                try:
                    numbers.add(float(candidate))
                except ValueError:
                    continue
    missing = []
    for node, path in walk(markup):
        # Names of site, brand and publisher may stand in a logo.
        if {"Organization", "WebSite", "WebPage", "Brand", "Country"} & set(types_of(node)) and "postalCode" not in node:
            continue
        for name in VISIBLE:
            for value in as_list(node.get(name)):
                if isinstance(value, dict):
                    continue
                if isinstance(value, (int, float)):
                    found = float(value) in numbers
                elif name == "telephone":
                    found = re.sub(r"\D", "", value)[-7:] in digits
                else:
                    found = flat(value) in words
                if not found:
                    missing.append(f"{path + '.' if path else ''}{name} {str(value)[:50]!r}")
    return list(dict.fromkeys(missing))


# --------------------------------------------------------------------------- facts from a page

_SOCIAL = re.compile(r"^https?://([\w-]+\.)?(facebook|instagram|linkedin|youtube|x|twitter|tiktok|pinterest|xing|threads)\.(com|net)/(?!share|sharer|intent|home\?|pin/create|dialog)[^?]{2,}", re.I)


def page_facts(record: Dict[str, Any], kind: str) -> Facts:
    """Facts that a page states itself: headings, breadcrumbs, Open Graph and product metadata, contact links."""
    graph = record.get("open_graph") or {}
    heading = next(iter(record.get("h1") or []), None)
    links = record.get("links") or []
    parts = urlsplit(record["url"])
    home = f"{parts.scheme}://{parts.netloc}/"
    canonical = next((item["url"] for item in record.get("canonicals") or [] if item.get("url") and not item.get("problem")), None)
    image = graph.get("og:image") or next((item.get("src") or item.get("lazy_src") for item in record.get("images") or []
                                           if item.get("region") in ("main", "body") and not str(item.get("src")).startswith("data:")), None)
    if kind == "BreadcrumbList":
        trail = [[link["text"], link["url"]] for link in links if link.get("breadcrumb") and link.get("url") and link.get("text")]
        if trail and heading and trail[-1][1] != record["url"]:
            trail.append([heading, None])
        return {"breadcrumbs": trail} if trail else {}
    if kind in ("WebSite", "ItemList"):
        return {"name": graph.get("og:site_name"), "url": home} if kind == "WebSite" else {}
    if is_a(kind, "Organization"):
        def contact(scheme: str) -> Optional[str]:
            return next((re.sub(r"\?.*", "", link["raw"].split(":", 1)[1]).strip() for link in links if (link.get("raw") or "").lower().startswith(scheme + ":")), None)
        profiles = list(dict.fromkeys(link["url"] for link in links if link.get("url") and _SOCIAL.match(link["url"])))
        place = is_a(kind, "LocalBusiness")
        return {"name": (heading if place else None) or graph.get("og:site_name"), "url": (canonical or record["url"]) if place else home, "telephone": contact("tel"),
                "email": contact("mailto"), "sameAs": profiles[:10]}
    facts: Facts = {"url": canonical or record["url"], "image": image}
    if is_a(kind, "WebPage"):
        facts.update(name=record.get("title") or heading, inLanguage=record.get("lang"), image=None)
        if kind == "ProfilePage":
            facts.update(name=heading, image=image)
    elif is_a(kind, "Article"):
        facts.update(headline=heading, datePublished=graph.get("article:published_time"), dateModified=graph.get("article:modified_time"), inLanguage=record.get("lang"))
    elif kind == "JobPosting":
        facts.update(title=heading, image=None)
    else:
        facts["name"] = heading
    if is_a(kind, "VideoObject"):
        facts["image"] = None
    if is_a(kind, "Product"):
        facts.update(price=graph.get("product:price:amount") or graph.get("og:price:amount"), currency=graph.get("product:price:currency") or graph.get("og:price:currency"),
                     availability=graph.get("product:availability") or graph.get("og:availability"), condition=graph.get("product:condition"), brand=graph.get("product:brand"),
                     sku=graph.get("product:retailer_item_id"))
    summary = record.get("description")
    if summary and "description" in properties_of(kind) and not is_a(kind, "Article") and summary.lower() in (record.get("visible_text") or "").lower():
        facts["description"] = summary
    return {name: value for name, value in facts.items() if value}


def existing_facts(record: Dict[str, Any], kind: str) -> Facts:
    """Facts from JSON-LD that the page already has for this type, so that it can be repaired."""
    left_out: List[str] = []

    def plain(value: Any, top: bool = True) -> Any:
        if isinstance(value, list):
            return [plain(item, False) for item in value]
        if isinstance(value, dict):
            if set(value) == {"@id"}:
                return value
            names = types_of(value)
            retired = next((f"{name}, {rules()['retired'][name]}" for name in names if name in rules()["retired"]), None)
            if retired and not top:
                left_out.append(retired)
                return None
            return {**({"type": names[0]} if names else {}), **{name: plain(item, False) for name, item in value.items() if name not in ("@type", "@context")}}
        return value
    for block in record.get("jsonld") or []:
        try:
            data = json.loads(block["raw"])
        except ValueError:
            continue
        for node, path in walk(data):
            names = types_of(node)
            top = not path or path.startswith("@graph") and path.count(".") == 0 or re.fullmatch(r"\[\d+\]", path)
            if top and len(node) > 2 and any(name == kind or rule_type(name) and rule_type(name) == rule_type(kind) for name in names):
                return {**{name: value for name, value in plain(node).items() if name != "type"}, "_left_out": left_out}
    return {}


# --------------------------------------------------------------------------- fact sheets

SHEETS: Dict[str, Tuple[str, ...]] = {
    "Organization": ("name", "legal_name", "url", "logo", "description", "phone", "email", "street", "postal_code", "city", "region", "country", "profiles"),
    "LocalBusiness": ("name", "url", "image", "phone", "street", "postal_code", "city", "region", "country", "latitude", "longitude", "opening_hours", "closed", "price_range"),
    "WebSite": ("name", "alternate_name", "url"),
    "WebPage": ("name", "url", "description", "language"),
    "BreadcrumbList": ("breadcrumbs",),
    "Service": ("name", "service_type", "description", "url", "provider", "area"),
    "Article": ("headline", "url", "image", "published", "modified", "author", "author_url", "publisher"),
    "Person": ("name", "url", "image", "job_title", "works_for", "profiles"),
    "ProfilePage": ("name", "alternate_name", "url", "image", "description", "job_title", "profiles", "date_created", "date_modified"),
    "VideoObject": ("name", "description", "thumbnail", "uploaded", "duration", "file", "player", "clips", "expires"),
    "ImageObject": ("file", "creator", "credit", "copyright", "license", "license_page"),
    "Recipe": ("name", "url", "image", "description", "author", "published", "prep_time", "cook_time", "total_time", "servings", "calories", "category", "cuisine", "ingredients",
               "steps", "rating", "rating_count"),
    "Course": ("name", "description", "url", "provider"),
    "ItemList": ("items",),
    "Product": ("name", "url", "image", "description", "brand", "sku", "gtin", "price", "currency", "availability", "condition", "price_valid_until", "shipping", "returns",
                "rating", "review_count", "reviews"),
    "ProductGroup": ("name", "url", "description", "brand", "group_id", "varies_by", "variants"),
    "SoftwareApplication": ("name", "url", "operating_system", "application_category", "price", "currency", "rating", "rating_count"),
    "Event": ("name", "url", "description", "image", "start", "end", "place", "street", "postal_code", "city", "region", "country", "status", "mode", "price", "currency",
              "availability", "ticket_url", "sales_start", "organizer", "performer"),
    "JobPosting": ("title", "url", "description", "posted", "valid_until", "employment_type", "company", "company_url", "company_logo", "street", "postal_code", "city", "region",
                   "country", "remote", "applicant_country", "salary_min", "salary_max", "salary_currency", "salary_unit", "job_id", "direct_apply"),
    "Review": ("item", "rating", "author", "text", "date"),
    "AggregateRating": ("item", "rating", "rating_count", "review_count"),
    "FAQPage": ("faq",),
}
HINTS = {
    "name": "as the page shows it", "headline": "the headline visitors see", "title": "job title only, without place or salary", "url": "address of the page, needed for relative addresses",
    "image": "one or more addresses, relevant to this page", "logo": "at least 112 x 112 pixels", "price": "number, as shown to visitors", "currency": "three letters, such as EUR",
    "availability": "in stock, out of stock, pre-order, back order, ...", "condition": "new, used, refurbished or damaged", "gtin": "8, 12, 13 or 14 digits from the maker, never invented",
    "rating": "average of genuine ratings that the page shows", "rating_count": "number of ratings", "review_count": "number of written reviews",
    "reviews": "all reviews on the page: [{author, rating, date, text}]", "shipping": "{cost, currency, country, handling_days: [0, 1], transit_days: [1, 3]}",
    "returns": "{days: 30, country, method: by mail, fees: free}", "opening_hours": "[\"Mon-Fri 10:00-19:00\", \"Sat 10:00-16:00\"]", "closed": "[\"2026-12-25\", \"2026-12-31/2027-01-01\"]",
    "breadcrumbs": "[[\"Boots\", \"/boots/\"], [\"Trail Boot\"]], the last entry is this page", "published": "date and time with offset", "modified": "last real change of the content",
    "author": "only the name, or a list of [{name, url}]", "author_url": "page about the author", "country": "two letters, such as DE", "phone": "with country code",
    "start": "date and time with offset, such as 2027-05-08T10:00+02:00", "status": "scheduled, cancelled, postponed or rescheduled", "mode": "offline, online or mixed",
    "description": "text that the page contains", "valid_until": "last day to apply", "employment_type": "full time, part time, contractor, temporary, intern, ...",
    "salary_unit": "hour, day, week, month or year", "remote": "yes only for fully remote work", "applicant_country": "for remote work: where applicants may live",
    "job_id": "number of the job in your company", "direct_apply": "yes if visitors can apply on this page", "steps": "list of texts, or [{name, text, url}]",
    "ingredients": "one entry per ingredient", "prep_time": "such as 15 min", "cook_time": "such as 40 min", "total_time": "such as 55 min", "duration": "such as 4 min 12 s",
    "calories": "per serving", "clips": "[{name, start: 15, end: 80, url}], times in seconds", "thumbnail": "address of the preview picture", "uploaded": "date of first publication",
    "varies_by": "[\"color\", \"size\"]", "variants": "list of products with name, sku, color, size, price, availability", "group_id": "common article number of all variants",
    "profiles": "own profiles in social networks", "faq": "[[\"Question\", \"Answer\"]], text as on the page", "items": "list of addresses, or of objects with type, name and url",
    "item": "{type, name} of the rated thing", "price_range": "short, such as \u20ac\u20ac", "place": "name of the venue", "latitude": "at least five decimals", "longitude": "at least five decimals",
}


def _path(kind: str, key: str) -> str:
    """The property path behind a key of a fact sheet."""
    return find_path(kind, key) or key


def _sheet(kind: str) -> Tuple[str, ...]:
    return next((SHEETS[ancestor] for ancestor in lineage(kind) if ancestor in SHEETS), ())


# Facts that make up a property Google requires. The other facts below it are extra.
_POSTAL = ("street", "postal_code", "city", "country")
ESSENTIAL = {"offers": ("price", "currency"), "address": _POSTAL, "location.address": _POSTAL, "jobLocation": _POSTAL, "location": ("place",), "hiringOrganization": ("company",),
             "applicantLocationRequirements": ("applicant_country",), "aggregateRating": ("rating", "rating_count", "review_count"), "review": ("reviews",), "mainEntity": ("name",),
             "itemReviewed.name": ("item",)}


def _keys_for(kind: str, option: str) -> List[str]:
    """The facts of a sheet that supply one property path."""
    exact = [key for key in _sheet(kind) if _path(kind, key) == option]
    return exact or [key for key in ESSENTIAL.get(option, ()) if key in _sheet(kind)]


def ask_for(kind: str, missing: str) -> str:
    """Name the facts that would fill a gap reported by the validator, such as 'offers: price|priceSpecification'."""
    parent, _, wanted = missing.rpartition(": ")
    parent = parent.split("[")[0]
    groups = [", ".join(_keys_for(kind, f"{parent}.{option}" if parent else option)) for option in wanted.split("|")]
    found = sorted({group for group in groups if group}, key=lambda group: _sheet(kind).index(group.split(", ")[0]))
    if found:
        return " or ".join(f"({group})" if ", " in group and len(found) > 1 else group for group in found)
    # A gap inside a list, such as a review without an author.
    outer = _keys_for(kind, parent) if parent else []
    return f"{wanted.split('|')[0]} in {outer[0]}" if outer else missing


def _need(kind: str, key: str) -> str:
    """Say how much Google wants a fact: required, one of several, recommended or optional."""
    ruled = rule_type(kind)
    if not ruled:
        return "useful"
    if ruled in ("Review", "AggregateRating") and key == "item":
        return "required"
    features = rules()["types"][ruled]["features"]
    for feature in features:
        for wanted in feature["required"]:
            options = wanted.split("|")
            if any(key in _keys_for(kind, option) for option in options):
                others = sorted({found for option in options for found in _keys_for(kind, option)[:1] if key not in _keys_for(kind, option)}, key=_sheet(kind).index)
                label = "required" + (f", unless you give {' or '.join(others)}" if others else "")
                return label if feature is features[0] and not feature.get("optional") else f"{label} for {feature['name'].lower()}"
    path = _path(kind, key)
    wished = [option for feature in features for wanted in [*feature["required"], *feature["recommended"]] for option in wanted.split("|")]
    return "recommended" if any(option == path or option.startswith(path + ".") or path.startswith(option + ".") for option in wished) else "optional"


def fact_sheet(kind: str) -> Facts:
    """An empty sheet for a type. Every value is null, so that nothing invented can slip into the markup."""
    keys = _sheet(kind)
    if not keys:
        raise InputError(f"no fact sheet for {kind}. Sheets exist for {', '.join(sorted(SHEETS))} and their subtypes. Any Schema.org type can be built from a data file")
    texts = {key: _need(kind, key) + (f": {HINTS[key]}" if key in HINTS else "") for key in keys}
    return {"type": kind, "_help": texts, **{key: None for key in keys}}


def overview() -> List[Dict[str, Any]]:
    """One row per type with a fact sheet: what Google shows and what it needs."""
    rows = []
    for kind, keys in SHEETS.items():
        ruled = rule_type(kind)
        needs = {key: _need(kind, key) for key in keys}
        rows.append({"type": kind, "google_feature": ", ".join(feature["name"] for feature in rules()["types"][ruled]["features"]) if ruled else rules()["retired"].get(kind, "none"),
                     "required": [key + ("" if need == "required" else " (" + need.replace("required, ", "").replace("required ", "") + ")") for key, need in needs.items() if need.startswith("required")],
                     "recommended": [key for key, need in needs.items() if need in ("recommended", "useful")]})
    return rows


def read_cell(key: str, text: str) -> Any:
    """Value of a table cell or of --set: JSON, a list separated by | for facts that may have several values, or text."""
    value = text.strip()
    if value[:1] in "[{" and value[-1:] in "]}":
        try:
            return json.loads(value)
        except ValueError as exc:
            raise InputError(f"{key}: the value starts like JSON but cannot be read: {exc}") from exc
    if key in LIST_FACTS and "|" in value:
        return [part.strip() for part in value.split("|") if part.strip()]
    return value


def entities(facts: Iterable[Facts], default: Optional[str]) -> List[Tuple[str, Facts]]:
    """Pair each set of facts with its type."""
    pairs = []
    for number, entry in enumerate(facts, start=1):
        kind = entry.get("type") or entry.get("@type") or default
        if not kind:
            raise InputError(f"entry {number} has no type. Add \"type\" to the data, or pass --type")
        pairs.append((str(kind), entry))
    return pairs
