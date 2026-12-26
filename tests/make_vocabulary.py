#!/usr/bin/env python3
"""Rebuild scripts/lib/tseo/data/schema_vocabulary.json from the official Schema.org release.

    python tests/make_vocabulary.py

Needs internet access. Run it after a new release (https://schema.org/docs/releases.html), look at the
difference, then run the tests. Descriptions are left out, only names and relations are kept.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from support import LIB

from tseo.common import ToolError
from tseo.net import HttpClient

SOURCE = "https://schema.org/version/latest/schemaorg-current-https.jsonld"
VERSIONS = "https://raw.githubusercontent.com/schemaorg/schemaorg/main/versions.json"
TARGET = LIB / "tseo" / "data" / "schema_vocabulary.json"
LICENCE = "Names and relations from Schema.org, Creative Commons Attribution-ShareAlike 3.0, https://schema.org/docs/terms.html. This file is available under the same licence."


def short(value):
    """schema:Product -> Product. Other vocabularies are left out."""
    name = value.get("@id", "") if isinstance(value, dict) else ""
    return name[7:] if name.startswith("schema:") else None


def names(item, key):
    values = item.get(key) or []
    return sorted(filter(None, map(short, values if isinstance(values, list) else [values])))


def compact(graph):
    """Reduce the release to types with parents, properties with domains and ranges, members and replaced names."""
    types, properties, members, superseded = {}, {}, {}, {}
    for item in graph:
        name = short(item)
        kinds = item.get("@type")
        kinds = kinds if isinstance(kinds, list) else [kinds]
        if not name:
            continue
        if "rdfs:Class" in kinds:
            types[name] = names(item, "rdfs:subClassOf")
        elif "rdf:Property" in kinds:
            properties[name] = [names(item, "schema:domainIncludes"), names(item, "schema:rangeIncludes")]
        else:
            for kind in kinds:
                if kind and kind.startswith("schema:"):
                    members.setdefault(kind[7:], []).append(name)
        if names(item, "schema:supersededBy"):
            superseded[name] = names(item, "schema:supersededBy")[0]
    return {"types": types, "properties": properties, "members": {kind: sorted(found) for kind, found in members.items()}, "superseded": superseded}


def dump(data):
    """JSON with one name per line, so that a new release gives a readable difference."""
    parts = []
    for key, value in data.items():
        if isinstance(value, dict):
            lines = ",\n".join(f"    {json.dumps(name)}: {json.dumps(entry, separators=(',', ':'))}" for name, entry in sorted(value.items()))
            parts.append(f"  {json.dumps(key)}: {{\n{lines}\n  }}")
        else:
            parts.append(f"  {json.dumps(key)}: {json.dumps(value)}")
    return "{\n" + ",\n".join(parts) + "\n}\n"


def main() -> int:
    client = HttpClient(timeout=60)
    answers = []
    for address in (SOURCE, VERSIONS):
        result = client.fetch_follow(address)
        if result.status != 200:
            raise ToolError(f"{address}: {result.error or f'HTTP {result.status}'}")
        answers.append(json.loads(result.body.decode("utf-8")))
    release, log = answers
    version = log["schemaversion"]
    data = {"source": SOURCE, "version": version, "released": log["releaseLog"][version], "licence": LICENCE, **compact(release["@graph"])}
    with TARGET.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(dump(data))
    print(f"wrote version {version}: {len(data['types'])} types, {len(data['properties'])} properties, {TARGET.stat().st_size // 1024} KB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
