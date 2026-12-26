"""The Schema.org vocabulary: types, properties, expected values and enumeration members.

The data comes from the official release named in ``data/schema_vocabulary.json`` and is rebuilt
with ``tests/make_vocabulary.py``. Schema.org is tolerant on purpose: a property on an unusual
type is not an error there. Names that do not exist at all, however, are ignored by everybody.
"""
from __future__ import annotations

import difflib
import json
import re
from functools import lru_cache
from typing import Any, Dict, FrozenSet, Iterable, List, Optional, Sequence, Tuple

from .issues import DATA

# Values that are written as text or numbers, not as objects.
PLAIN = {"Text", "URL", "CssSelectorType", "XPathType", "PronounceableText", "Number", "Integer", "Float", "Boolean", "Date", "DateTime", "Time"}
_ACTION_SUFFIX = re.compile(r"-(input|output)$")


@lru_cache(maxsize=1)
def vocabulary() -> Dict[str, Any]:
    """Load the data file."""
    return json.loads((DATA / "schema_vocabulary.json").read_text(encoding="utf-8"))


def release() -> str:
    return f"Schema.org {vocabulary()['version']} of {vocabulary()['released']}"


def is_type(name: str) -> bool:
    return name in vocabulary()["types"]


def is_property(name: str) -> bool:
    return name in vocabulary()["properties"]


@lru_cache(maxsize=None)
def lineage(name: str) -> Tuple[str, ...]:
    """The type and all its ancestors, nearest first."""
    found, queue = [], [name]
    while queue:
        current = queue.pop(0)
        if current not in found and is_type(current):
            found.append(current)
            queue.extend(vocabulary()["types"][current])
    return tuple(found)


def is_a(name: str, ancestor: str) -> bool:
    return ancestor in lineage(name)


@lru_cache(maxsize=None)
def properties_of(name: str) -> FrozenSet[str]:
    """Every property defined for a type, inherited ones included."""
    kinds = set(lineage(name))
    return frozenset(key for key, (domains, _) in vocabulary()["properties"].items() if kinds.intersection(domains))


def expected(name: str) -> List[str]:
    """Types a property takes as value."""
    return vocabulary()["properties"].get(name, [[], []])[1]


def used_on(name: str) -> List[str]:
    """Types that define a property."""
    return vocabulary()["properties"].get(name, [[], []])[0]


@lru_cache(maxsize=None)
def members(enumeration: str) -> Tuple[str, ...]:
    """Values of an enumeration such as ItemAvailability, those of its subtypes included."""
    return tuple(sorted({name for kind, names in vocabulary()["members"].items() if is_a(kind, enumeration) for name in names}))


def suggestion(name: str, options: Iterable[str]) -> Optional[str]:
    """The option that was probably meant: same letters in another case or style first, then similar spelling."""
    choices = list(options)
    plain = re.sub(r"[^a-z0-9]", "", name.lower())
    same = [option for option in choices if re.sub(r"[^a-z0-9]", "", option.lower()) == plain]
    close = same or difflib.get_close_matches(name, choices, 1, 0.8)
    return close[0] if close else None


def _hint(name: str, options: Iterable[str]) -> str:
    probable = suggestion(name, options)
    return f"; did you mean {probable}?" if probable else ""


def unknown_names(node: Dict[str, Any], kinds: Sequence[str]) -> List[str]:
    """Types and properties of one object that Schema.org does not define, or does not define for this type."""
    found = [f"type {kind} does not exist{_hint(kind, vocabulary()['types'])}" for kind in kinds if not is_type(kind)]
    known = [kind for kind in kinds if is_type(kind)]
    for key in node:
        name = _ACTION_SUFFIX.sub("", re.sub(r"^(https?://(www\.)?schema\.org/|schema:)", "", key))
        # Names with a colon belong to another vocabulary.
        if name.startswith("@") or ":" in name:
            continue
        if not is_property(name):
            found.append(f"property {name} does not exist{_hint(name, vocabulary()['properties'])}")
        elif known and len(known) == len(kinds) and not any(name in properties_of(kind) for kind in known):
            found.append(f"property {name} is not defined for {'/'.join(known)}, only for {', '.join(used_on(name)[:4])}")
    return found
