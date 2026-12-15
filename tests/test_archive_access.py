"""Offline Example Archives MCP discovery, dataset splitting and export QA."""

import asyncio
from collections import Counter
import gzip
import hashlib
import json
from urllib.parse import quote

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from pydantic import AnyUrl
import pytest

from dataset.export_archives import export_archives
from x3d_mcp.tools import archives


def example(key, split, catalogued=True):
    url = f"https://www.web3d.org/x3d/content/examples/{quote(key)}"
    return {
        "id": key,
        "title": key.rsplit("/", 1)[-1],
        "description": "A lit scene" if catalogued else "",
        "catalogued": catalogued,
        "collection": key.split("/")[0],
        "source_path": key + ".x3d",
        "source_url": url + ".x3d",
        "sha256": hashlib.sha256(key.encode()).hexdigest(),
        "scene_sha256": hashlib.sha256(("scene" + key).encode()).hexdigest(),
        "archive_version": "snapshot-1",
        "license": "Sample license" if catalogued else None,
        "license_references": ["Sample license"] if catalogued else [],
        "creators": ["Archive contributor"],
        "encodings": ({"xml": url + ".x3d", "java": url + ".java"} if catalogued
                      else {"xml": url + ".x3d"}),
        "components": ["Geometry3D", "Shape"],
        "nodes": ["Shape", "Sphere"] if catalogued else ["Box", "Shape"],
        "patterns": ["def-use"] if catalogued else [],
        "metadata_gaps": [] if catalogued else ["description", "license"],
        "profile": "Interchange",
        "x3d_version": "4.0",
        "validation": {
            "xml": "parsed", "schema": "pass" if catalogued else "fail",
            "python_build": "not_run", "python_self_test": "not_run",
            "schema_codes": [] if catalogued else ["SCHEMAV_CVC_TYPE_3_1_2"],
            "semantic": "clean" if catalogued else "warning",
            "semantic_codes": [] if catalogued else ["url-local-file", "url-local-file"],
        },
        "split": split,
        "group_id": key,
    }


@pytest.fixture
def rows():
    return [
        example("Basic/0Tile", "train", False),
        example("Basic/Simple", "test"),
        example("Basic/Examples/Café + 1#red?%2F", "validation"),
    ]


def write_snapshot(path, rows, **overrides):
    counts = Counter(row["collection"] for row in rows)
    data = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows).encode()
    summary = {
        "version": "v1",
        "record_count": len(rows),
        "catalogued_count": sum(row["catalogued"] for row in rows),
        "jsonl_sha256": hashlib.sha256(data).hexdigest(),
        "schema_version": 1,
        "collections": [
            {"name": name, "archive_url": "https://www.web3d.org/examples.zip",
             "archive_version": "snapshot-1", "record_count": count}
            for name, count in counts.items()
        ],
        "splits": Counter(row["split"] for row in rows),
        **overrides,
    }
    (path / "archives.json").write_text(json.dumps(summary), encoding="utf-8")
    (path / "examples.jsonl.gz").write_bytes(gzip.compress(data))


def server():
    mcp = FastMCP("examples")
    archives.register(mcp)
    return mcp


@pytest.fixture
def mcp(tmp_path, rows, monkeypatch):
    write_snapshot(tmp_path, rows)
    monkeypatch.setattr(archives, "DATA_DIR", tmp_path)
    return server()


def read(mcp, uri):
    resource, = asyncio.run(mcp.read_resource(AnyUrl(uri)))
    assert resource.mime_type == "application/json"
    return json.loads(resource.content)


def search(mcp, **filters):
    result = asyncio.run(mcp.call_tool("search_examples", filters))
    content = result[0] if isinstance(result, tuple) else result
    return json.loads(content[0].text)


def test_resources_and_escaped_id_round_trip(mcp, rows):
    resource, = asyncio.run(mcp.list_resources())
    template, = asyncio.run(mcp.list_resource_templates())
    assert str(resource.uri) == "x3d://examples/index"
    assert template.uriTemplate == "x3d://examples/{scene_id}"
    assert read(mcp, resource.uri)["record_count"] == 3
    hit, = search(mcp, query="CAFÉ")["results"]
    assert hit["uri"] == "x3d://examples/Basic%2FExamples%2FCaf%C3%A9%20%2B%201%23red%3F%252F"
    assert read(mcp, hit["uri"]) == rows[2]


def test_index_only_reads_the_bundled_snapshot_once(mcp, monkeypatch):
    assert search(mcp)["total"] == 3

    def no_second_open(*args, **kwargs):
        pytest.fail("Repeatedly inflated the bundled snapshot")

    monkeypatch.setattr(gzip, "open", no_second_open)
    hit, = search(mcp, query="Basic/Simple")["results"]
    assert read(mcp, hit["uri"])["id"] == hit["id"]


def test_paginated_catalogue_first_then_auxiliary(mcp):
    first = search(mcp, limit=2)
    assert first["version"] == "v1" and first["total"] == 3
    assert first["offset"] == 0 and first["next_offset"] == 2
    assert [item["title"] for item in first["results"]] == ["Café + 1#red?%2F", "Simple"]
    last = search(mcp, limit=2, offset=first["next_offset"])
    assert last["next_offset"] is None
    assert last["results"] == search(mcp, catalogued=False)["results"]
    assert last["results"][0]["schema"] == "fail"
    assert search(mcp, offset=4)["results"] == []


def test_filters_match_a_single_scene(mcp):
    filters = dict(query="lit scene", collection=" basic ", node="sphere", component="geometry3d",
                   encoding="Java", split="test", pattern="DEF-USE", catalogued=True,
                   schema="Pass", has_license=True)
    hit, = search(mcp, **filters)["results"]
    assert hit["id"] == "Basic/Simple"
    assert hit["encodings"] == ["java", "xml"]
    for field in filters:
        missing = {field: False if isinstance(filters[field], bool) else "absent"}
        assert search(mcp, **(filters | missing))["total"] == 0
    assert search(mcp, query=".*")["total"] == 0
    assert search(mcp, has_license=False, schema="fail")["total"] == 1


@pytest.mark.parametrize("invalid", [
    {"limit": 0}, {"limit": 51}, {"offset": -1}, {"query": "q" * 257}, {"node": "n" * 129},
])
def test_search_limits(mcp, invalid):
    with pytest.raises(ToolError):
        search(mcp, **invalid)


def test_unrecognized_id_is_never_a_path(mcp):
    with pytest.raises(ValueError, match="Unknown scene ID"):
        read(mcp, "x3d://examples/..%2Farchives.json")


def test_exports_are_reproducible_and_preserve_provenance(tmp_path, rows):
    write_snapshot(tmp_path, rows)
    out = tmp_path / "export"
    manifest = export_archives(out, tmp_path)
    first = {p.name: p.read_bytes() for p in out.iterdir()}
    assert json.loads(first["manifest.json"]) == manifest
    assert manifest["version"] == "v1"
    assert manifest["collections"][0]["archive_version"] == "snapshot-1"
    for row in rows:
        data = first[row["split"] + ".jsonl"]
        assert json.loads(data) == row
    for name, item in manifest["export_files"].items():
        assert hashlib.sha256(first[name]).hexdigest() == item["sha256"]
        assert len(first[name]) == item["bytes"]
    qa = json.loads(first["qa.json"])
    assert qa["missing_license"] == 1
    assert qa["catalogued"]["record_count"] == 2
    assert qa["catalogued"]["splits"] == {"test": 1, "validation": 1}
    assert qa["uncatalogued"]["metadata_gaps"] == {"license": 1, "description": 1}
    assert qa["patterns"] == {"def-use": 2}
    assert qa["validation"]["python_self_test"] == {"not_run": 3}
    assert qa["validation"]["schema_codes"] == {"SCHEMAV_CVC_TYPE_3_1_2": 1}
    assert qa["validation"]["semantic"] == {"clean": 2, "warning": 1}
    assert qa["validation"]["semantic_codes"] == {"url-local-file": 1}
    export_archives(out, tmp_path)
    assert first == {p.name: p.read_bytes() for p in out.iterdir()}


@pytest.mark.parametrize("field", ["group_id", "sha256", "scene_sha256", "id"])
def test_leakage_or_duplicate_id_never_replaces_existing_files(tmp_path, rows, field):
    out = tmp_path / "export"
    out.mkdir()
    (out / "train.jsonl").write_text("previous")
    rows[1][field] = rows[0][field]
    write_snapshot(tmp_path, rows)
    with pytest.raises(ValueError, match="Cross-split|Duplicate ID"):
        export_archives(out, tmp_path)
    assert (out / "train.jsonl").read_text() == "previous"
    assert not (out / "manifest.json").exists()


@pytest.mark.parametrize("overrides", [
    {"record_count": 2}, {"splits": {"train": 3}}, {"schema_version": 999},
    {"catalogued_count": 0}, {"jsonl_sha256": "unknown"},
    {"encodings": {"xml": 2}}, {"schema_results": {"pass": 3}},
])
def test_export_rejects_inconsistent_snapshot(tmp_path, rows, overrides):
    write_snapshot(tmp_path, rows, **overrides)
    with pytest.raises(ValueError):
        export_archives(tmp_path / "export", tmp_path)


def test_export_rejects_missing_license_field_but_permits_null(tmp_path, rows):
    del rows[0]["license"]
    write_snapshot(tmp_path, rows)
    with pytest.raises(ValueError, match="license"):
        export_archives(tmp_path / "export", tmp_path)


def test_bundled_scene_and_export_share_a_snapshot(tmp_path):
    mcp = server()
    summary = read(mcp, "x3d://examples/index")
    assert search(mcp, catalogued=True)["total"] == summary["catalogued_count"]
    reply = search(mcp, query="HelloWorld", collection="X3dForWebAuthors", node="Sphere",
                   component="Geometry3D", catalogued=True, schema="pass",
                   has_license=True, encoding="turtle", limit=1)
    hit, = reply["results"]
    scene = read(mcp, hit["uri"])
    assert scene["id"] == "X3dForWebAuthors/Chapter01TechnicalOverview/HelloWorld"
    assert scene["encodings"]["xml"] == scene["source_url"]
    assert scene["encodings"]["turtle"].endswith("HelloWorld.ttl")
    assert scene["validation"]["python_self_test"] == "not_run"

    manifest = export_archives(tmp_path)
    assert manifest["version"] == summary["version"] == reply["version"]
    assert manifest["jsonl_sha256"] == summary["jsonl_sha256"]
    assert manifest["record_count"] == search(mcp)["total"]
    with (tmp_path / f"{scene['split']}.jsonl").open(encoding="utf-8") as stream:
        assert any(json.loads(line) == scene for line in stream)
