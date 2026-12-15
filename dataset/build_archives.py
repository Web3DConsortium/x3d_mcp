"""Build a versioned metadata snapshot from trusted local Web3D Example Archives.

See docs/archive-build.md. No archive member is extracted, rendered or executed.
"""

import argparse
from collections import Counter, defaultdict
from functools import lru_cache
import gzip
from hashlib import sha256
import json
from pathlib import Path, PurePosixPath
import re
from urllib.parse import quote, urljoin
from zipfile import ZipFile

from lxml import etree

from x3d_mcp.validation.semantic import semantic_diagnostics
from x3d_mcp.validation.validate import _get_schema, _strip_xsi
from x3d_mcp.x3d_utils.x3duom import get_x3duom

PREFIX = "www.web3d.org/x3d/content/examples/"
BASE = "https://" + PREFIX
ENCODINGS = {
    "xml": ".x3d", "classicvrml": ".x3dv", "json": ".json",
    "python": ".py", "java": ".java", "turtle": ".ttl",
}
COLLECTIONS = (
    "Basic", "ConformanceNist", "HumanoidAnimation", "Savage", "Vrml2Sourcebook",
    "X3dForAdvancedModeling", "X3dForWebAuthors",
)


def _json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


@lru_cache(maxsize=1)
def _components():
    return {tag: info["component"] for tag, info in get_x3duom().get_concrete_nodes().items()}


def _features(scene):
    """Structural search hints, without expanding prototypes or following URLs."""
    tags = set()
    sensors, interpolators, inputs, outputs = set(), set(), set(), set()
    defined, used, patterns = set(), set(), set()
    for el in scene.iter():
        if not isinstance(el.tag, str):
            continue
        tag = etree.QName(el).localname
        tags.add(tag)
        if el.get("DEF"):
            defined.add(el.get("DEF"))
            if tag == "TimeSensor":
                sensors.add(el.get("DEF"))
            if tag.endswith("Interpolator"):
                interpolators.add(el.get("DEF"))
        if el.get("USE"):
            used.add(el.get("USE"))
        if tag == "ROUTE":
            if el.get("fromField") == "fraction_changed":
                inputs.add((el.get("fromNode"), el.get("toNode")))
            if el.get("fromField") == "value_changed" and el.get("toNode"):
                outputs.add(el.get("fromNode"))
        if tag == "Transform" and any(a.tag == el.tag for a in el.iterancestors()):
            patterns.add("nested-transforms")
    if defined & used:
        patterns.add("def-use")
    if any(tag.endswith("Interpolator") for tag in tags):
        patterns.add("interpolator")
    if any(a in sensors and b in interpolators and b in outputs for a, b in inputs):
        patterns.add("animation-chain")
    for pattern, matches in (
        ("event-routing", {"ROUTE"}), ("prototype", {"ProtoDeclare"}),
        ("external-prototype", {"ExternProtoDeclare"}), ("level-of-detail", {"LOD", "GeoLOD"}),
        ("script", {"Script"}), ("humanoid", {"HAnimHumanoid"}),
        ("indexed-mesh", {"IndexedFaceSet", "IndexedTriangleSet", "IndexedTriangleFanSet",
                          "IndexedTriangleStripSet", "IndexedQuadSet"}),
        ("typed-metadata", {"MetadataSet", "MetadataDouble", "MetadataString", "MetadataFloat",
                            "MetadataBoolean", "MetadataInteger"}),
    ):
        if matches & tags:
            patterns.add(pattern)
    mapping = _components()
    nodes = tags.intersection(mapping)
    components = {mapping[node] for node in nodes if mapping[node]}
    if "Geospatial" in components:
        patterns.add("geospatial")
    if any(c.startswith("Texturing") for c in components):
        patterns.add("texturing")
    return sorted(nodes), sorted(components), sorted(patterns)


def _metadata(root, source):
    fields = defaultdict(list)
    for el in root.findall("{*}head/{*}meta"):
        value = " ".join(el.get("content", "").split())
        key = el.get("name", "").strip().lower()
        if key == "creator":
            # Keep attribution without duplicating contact addresses in the corpus.
            value = re.sub(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", "", value)
            value = " ".join(value.replace("<>", "").replace("()", "").split()).strip(" ,;")
        if value and value not in fields[key]:
            fields[key].append(value)
    licenses = [
        urljoin(source, v) if v.startswith(("../", "./")) or v in {"license.html", "readme.txt"}
        else v for v in fields["license"]
    ]
    return {
        "title": next(iter(fields["title"]), source.rsplit("/", 1)[-1]),
        "description": " ".join(fields["description"]),
        "creators": fields["creator"],
        "license": licenses[0] if licenses else None,
        "license_references": licenses,
        "metadata_gaps": [k for k in ("creator", "description", "identifier", "license", "title")
                          if not fields[k]],
    }


def _record(name, data, files, archive_version, parser):
    try:
        root = etree.fromstring(data, parser)
    except etree.XMLSyntaxError:
        return None, "xml_parse"
    scene = root.find("{*}Scene")
    if etree.QName(root).localname != "X3D" or scene is None:
        return None, "missing_scene"
    stem = name[:-4]
    key = stem.removeprefix(PREFIX)
    urls = {fmt: "https://" + quote(stem + suffix) for fmt, suffix in ENCODINGS.items()
            if stem + suffix in files}
    nodes, components, patterns = _features(scene)
    findings = semantic_diagnostics(scene)
    levels = {item.level for item in findings}
    semantic = next((level for level in ("error", "warning", "info") if level in levels), "clean")
    _strip_xsi(root)
    schema = _get_schema()
    try:
        status = "pass" if schema.validate(root) else "fail"
        codes = sorted({e.type_name for e in schema.error_log}) if status == "fail" else []
    except etree.XMLSchemaValidateError:
        # A processor error (for example, a preserved entity reference) is
        # inconclusive and must not be counted as a schema rejection.
        status, codes = "not_run", ["validator_error"]
    record = {
        "id": key, "collection": key.split("/", 1)[0],
        "archive_version": archive_version, "source_path": name, "source_url": urls["xml"],
        "sha256": sha256(data).hexdigest(), "encodings": urls,
        "catalogued": stem + ".html" in files and len(urls) > 1,
        "documentation_url": "https://" + quote(stem + ".html") if stem + ".html" in files else None,
        "nodes": nodes, "components": components, "patterns": patterns,
        "profile": root.get("profile"), "x3d_version": root.get("version"),
        "validation": {
            "xml": "parsed", "schema": status, "schema_codes": codes,
            "semantic": semantic, "semantic_codes": sorted({item.check for item in findings}),
            "python_build": "not_run", "python_self_test": "not_run",
        },
        **_metadata(root, urls["xml"]),
    }
    # Include a second fingerprint so variants with edits to head metadata stay together.
    record["scene_sha256"] = sha256(etree.tostring(scene, with_tail=False)).hexdigest()
    return record, None


def scan(collection, members, read):
    """Read a ZIP directory (name, CRC32, length) and its corresponding XML members."""
    if collection not in COLLECTIONS:
        raise ValueError(f"Unknown archive {collection!r}")
    members = sorted(members)
    version = "sha256:" + sha256(_json(members)).hexdigest()
    files = {name for name, _, size in members if size}
    xml = [name for name, _, _ in members if name.endswith(".x3d")]
    if not xml or len(set(xml)) != len(xml):
        raise ValueError(f"Missing or duplicate XML members in {collection}")
    records, excluded = [], []
    # Large coordinate arrays in the trusted archives exceed libxml's default
    # attribute limit. This setting is confined to the offline builder.
    parser = etree.XMLParser(no_network=True, load_dtd=False, resolve_entities=False,
                             huge_tree=True, remove_blank_text=True, remove_comments=True)
    for name in xml:
        if (not name.startswith(PREFIX + collection + "/") or "\\" in name
                or any(part in ("", ".", "..") for part in name.split("/"))):
            raise ValueError(f"Unexpected XML member {name!r}")
        record, reason = _record(name, read(name), files, version, parser)
        if record is None:
            excluded.append({"source_path": name, "reason": reason})
        else:
            records.append(record)
    return records, {
        "name": collection, "archive_url": f"{BASE}X3dExamples{collection}.zip",
        "archive_version": version, "xml_members": len(xml), "record_count": len(records),
        "catalogued_count": sum(r["catalogued"] for r in records), "excluded": excluded,
    }


def assign_splits(records):
    """Union overlapping duplicate groups before hashing to avoid split leakage."""
    parent = {}

    def find(item):
        while parent[item] != item:
            parent[item] = parent[parent[item]]
            item = parent[item]
        return item

    seen = {}
    for row in records:
        key = row["id"]
        if key in parent:
            raise ValueError(f"Duplicate scene ID {key}")
        parent[key] = key
        features = [("xml", row["sha256"]), ("scene", row["scene_sha256"]),
                    ("name", PurePosixPath(key).name.casefold())]
        if "/tiles/" in key:
            features.append(("tiles", key.partition("/tiles/")[0]))
        for feature in features:
            a, b = find(key), find(seen.setdefault(feature, key))
            parent[max(a, b)] = min(a, b)

    for row in records:
        group = sha256(find(row["id"]).encode()).hexdigest()
        row["group_id"] = group
        bucket = int(group[:8], 16) % 10
        row["split"] = "test" if bucket == 0 else "validation" if bucket == 1 else "train"


def write_snapshot(scans, output_dir, version):
    records, collections = [], []
    for rows, source in scans:
        if any(c["name"] == source["name"] for c in collections):
            raise ValueError(f"Duplicate archive {source['name']}")
        records.extend(rows)
        collections.append(source)
    if not records or not version.strip():
        raise ValueError("A non-empty version and at least one scene are required")
    records.sort(key=lambda r: (not r["catalogued"], r["id"]))
    assign_splits(records)
    output_dir.mkdir(parents=True, exist_ok=True)
    digest = sha256()
    with (output_dir / "examples.jsonl.gz").open("wb") as out:
        with gzip.GzipFile(filename="", fileobj=out, mode="wb", mtime=0, compresslevel=6) as stream:
            for record in records:
                line = _json(record) + b"\n"
                stream.write(line)
                digest.update(line)
    summary = {
        "version": version, "schema_version": 1, "record_count": len(records),
        "catalogued_count": sum(r["catalogued"] for r in records),
        "collections": sorted(collections, key=lambda c: c["name"]),
        "splits": dict(Counter(r["split"] for r in records)),
        "encodings": dict(Counter(fmt for r in records for fmt in r["encodings"])),
        "schema_results": dict(Counter(r["validation"]["schema"] for r in records)),
        "semantic_results": dict(Counter(r["validation"]["semantic"] for r in records)),
        "schema_target": "X3D 4.1 XSD", "jsonl_sha256": digest.hexdigest(),
        "license_note": "Review each file's declarations and associated assets before reuse. "
                        "Missing declarations are null. This index contains metadata and links only.",
        "build_note": "No archive programs were executed. Python build and self-test status is not_run.",
    }
    (output_dir / "archives.json").write_bytes(
        (json.dumps(summary, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode())
    return summary


def build(paths, output_dir, version):
    def scans():
        for path in paths:
            match = re.fullmatch(r"X3dExamples([A-Za-z0-9]+)\.zip", path.name)
            if not match:
                raise ValueError(f"Expected an official X3dExamples*.zip filename, got {path.name}")
            with ZipFile(path) as archive:
                members = [(m.filename, m.CRC, m.file_size) for m in archive.infolist()
                           if not m.is_dir()]
                yield scan(match[1], members, archive.read)

    return write_snapshot(scans(), output_dir, version)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", type=Path, nargs="+")
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--version", required=True)
    args = parser.parse_args()
    summary = build(args.paths, args.output_dir, args.version)
    print(f"{summary['version']}: {summary['record_count']} scenes, {summary['jsonl_sha256']}")


if __name__ == "__main__":
    main()
