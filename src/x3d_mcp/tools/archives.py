"""Offline discovery of Web3D Example Archives metadata and source links."""

import asyncio
from collections import defaultdict
from functools import lru_cache
import gzip
import hashlib
import json
from pathlib import Path
from threading import Lock
from typing import Annotated
from urllib.parse import quote, unquote

from mcp.server.fastmcp import FastMCP
from pydantic import Field


DATA_DIR = Path(__file__).resolve().parents[1] / "data"
_Filter = Annotated[str, Field(max_length=128)]


class _Index:
    """Keep JSON lines and searchable terms, decoding only the requested records."""

    def __init__(self, data_dir: Path):
        summary = json.loads((data_dir / "archives.json").read_bytes())
        self.version = summary["version"]
        self.lines = {}
        self.text = {}
        self.facets = defaultdict(set)
        checksum = hashlib.sha256()
        with gzip.open(data_dir / "examples.jsonl.gz", "rb") as stream:
            for line in stream:
                checksum.update(line)
                record = json.loads(line)
                key = record["id"]
                self.facets["catalogued", record["catalogued"]].add(key)
                self.facets["has_license", bool(record["license"])].add(key)
                self.facets["schema", record["validation"]["schema"]].add(key)
                self.lines[key] = line
                self.text[key] = "\n".join((key, record["title"], record["description"])).casefold()
                for field in ("collection", "split", "components", "nodes", "encodings", "patterns"):
                    values = record[field]
                    for value in ([values] if isinstance(values, str) else values):
                        self.facets[field, value.casefold()].add(key)

        if (len(self.lines) != summary["record_count"] or
                checksum.hexdigest() != summary["jsonl_sha256"]):
            raise ValueError("The bundled archive index does not match its summary.")

        # Present named examples before auxiliary XML such as individual terrain tiles.
        catalogued = self.facets["catalogued", True]
        self.order = sorted(self.lines, key=lambda key: (key not in catalogued, key))

    def search(self, query, filters, limit, offset):
        needle = query.strip().casefold()
        matches = []
        for field, value in filters.items():
            if isinstance(value, str):
                value = value.strip().casefold()
            if value is not None and value != "":
                matches.append(self.facets.get((field, value), ()))
        results = []
        total = 0
        for key in self.order:
            if needle not in self.text[key] or any(key not in candidates for candidates in matches):
                continue
            if offset <= total < offset + limit:
                record = json.loads(self.lines[key])
                results.append({
                    "id": key,
                    "uri": "x3d://examples/" + quote(key, safe=""),
                    "title": record["title"][:240],
                    "collection": record["collection"],
                    "catalogued": record["catalogued"],
                    "has_license": bool(record["license"]),
                    "split": record["split"],
                    "encodings": sorted(record["encodings"]),
                    "schema": record["validation"]["schema"],
                })
            total += 1
        return {
            "version": self.version,
            "total": total,
            "offset": offset,
            "next_offset": offset + limit if total > offset + limit else None,
            "results": results,
        }


# Concurrent first requests should inflate the bundled snapshot only once.
_load_lock = Lock()
_cached_index = lru_cache(maxsize=1)(_Index)


def _index():
    with _load_lock:
        return _cached_index(DATA_DIR)


def register(mcp: FastMCP):
    @mcp.resource("x3d://examples/index", mime_type="application/json")
    def example_archives() -> str:
        """Read the archive version, source collections, scene counts and split sizes.

        Use search_examples for matching scenes and read the URI in each result.
        """
        return (DATA_DIR / "archives.json").read_text(encoding="utf-8")

    @mcp.resource("x3d://examples/{scene_id}", mime_type="application/json")
    async def example_scene(scene_id: str) -> str:
        """Read scene metadata, provenance, checks and encoding links by URL-encoded ID."""
        index = await asyncio.to_thread(_index)
        line = index.lines.get(unquote(scene_id))
        if line is None:
            raise ValueError("Unknown scene ID. Use a URI returned by search_examples.")
        return line.decode("utf-8").strip()

    @mcp.tool()
    async def search_examples(
        query: Annotated[str, Field(max_length=256)] = "",
        collection: _Filter = "",
        component: _Filter = "",
        node: _Filter = "",
        encoding: _Filter = "",
        split: _Filter = "",
        pattern: _Filter = "",
        catalogued: bool | None = None,
        schema: _Filter = "",
        has_license: bool | None = None,
        limit: Annotated[int, Field(ge=1, le=50)] = 10,
        offset: Annotated[int, Field(ge=0)] = 0,
    ) -> str:
        """Find Web3D examples offline and return a page of metadata resource URIs.

        query is a literal substring of the ID, title or description. All filters are
        case-insensitive and combined. Use exact collection, component, node, pattern,
        encoding (xml, classicvrml, json, python, java, turtle) or split (train,
        validation, test) names. Try node="Sphere" or query="HelloWorld".
        Set catalogued=true to require HTML documentation and another encoding.
        By default, catalogued examples precede other XML such as terrain tiles.
        schema selects pass, fail or not_run against the bundled X3D 4.1 XSD.
        has_license filters on a recorded declaration. Always review its terms.
        Pass next_offset as offset to continue. Read a result's uri for source links,
        license declarations and validation details. No model files are downloaded.
        """
        filters = {
            "collection": collection, "components": component, "nodes": node,
            "encodings": encoding, "split": split, "patterns": pattern,
            "catalogued": catalogued, "schema": schema, "has_license": has_license,
        }
        index = await asyncio.to_thread(_index)
        return json.dumps(index.search(query, filters, limit, offset), ensure_ascii=False)
