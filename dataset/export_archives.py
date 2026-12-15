"""Export the packaged Example Archives index as a versioned JSONL research dataset.

    python -m dataset.export_archives --output-dir build/example-archives

The input is an offline metadata snapshot. This command does not retrieve,
execute or redistribute models. Each scene's encoding links stay in one row.
"""

import argparse
from collections import Counter, defaultdict
from contextlib import ExitStack
import gzip
import hashlib
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

DATA_DIR = Path(__file__).resolve().parents[1] / "src" / "x3d_mcp" / "data"
SPLITS = ("train", "validation", "test")
FACETS = ("encodings", "components", "nodes", "patterns", "metadata_gaps")


def _check_record(row, collections):
    """Fail closed on missing provenance or data the search index cannot consume."""
    for key in ("id", "group_id", "title", "source_path", "source_url", "archive_version"):
        if not isinstance(row.get(key), str) or not row[key].strip():
            raise ValueError(f"Missing {key}")
    for field in ("sha256", "scene_sha256"):
        if not re.fullmatch(r"[a-f0-9]{64}", row.get(field, "")):
            raise ValueError(f"Invalid {field}")
    if row.get("split") not in SPLITS:
        raise ValueError("Invalid split")
    if row.get("collection") not in collections:
        raise ValueError("Unknown collection")
    if row["archive_version"] != collections[row["collection"]]["archive_version"]:
        raise ValueError("Mismatched archive_version")
    if "license" not in row or not isinstance(row["license"], str | None):
        raise ValueError("Missing license field (use null if undeclared)")
    if not isinstance(row.get("catalogued"), bool):
        raise ValueError("Invalid catalogued flag")
    if not isinstance(row.get("description"), str):
        raise ValueError("Invalid description")
    links = row.get("encodings")
    if not isinstance(links, dict) or links.get("xml") != row["source_url"]:
        raise ValueError("Missing or inconsistent XML encoding link")
    if not all(isinstance(url, str) and url.startswith("https://www.web3d.org/x3d/content/examples/")
               for url in links.values()):
        raise ValueError("Invalid Web3D encoding link")
    for key in ("components", "nodes", "patterns", "metadata_gaps", "license_references", "creators"):
        if not isinstance(row.get(key), list) or not all(isinstance(v, str) for v in row[key]):
            raise ValueError(f"Invalid {key}")
    checks = row.get("validation")
    if not isinstance(checks, dict) or not all(
        isinstance(checks.get(test), str)
        for test in ("xml", "schema", "python_build", "python_self_test")
    ):
        raise ValueError("Missing validation status")
    for key in ("schema_codes", "semantic_codes"):
        codes = checks.get(key, [])
        if not isinstance(codes, list) or not all(isinstance(code, str) for code in codes):
            raise ValueError(f"Invalid {key}")


def _qa():
    return {
        "record_count": 0,
        "missing_license": 0,
        "splits": Counter(),
        "validation": defaultdict(Counter),
        **{field: Counter() for field in FACETS},
    }


def _observe(qa, row):
    qa["record_count"] += 1
    qa["missing_license"] += not row["license"]
    qa["splits"][row["split"]] += 1
    for field in FACETS:
        qa[field].update(set(row[field]))
    for test, result in row["validation"].items():
        if test in ("schema_codes", "semantic_codes"):
            qa["validation"][test].update(set(result))
        else:
            qa["validation"][test][result] += 1


def _export_rows(data_dir, staging, summary):
    collections = {c["name"]: c for c in summary["collections"]}
    seen = set()
    assigned = {"group_id": {}, "sha256": {}, "scene_sha256": {}}
    checksum = hashlib.sha256()
    counts = Counter()
    overall, catalogued, uncatalogued = _qa(), _qa(), _qa()
    with ExitStack() as stack:
        streams = {
            name: stack.enter_context((staging / f"{name}.jsonl").open("wb"))
            for name in SPLITS
        }
        source = stack.enter_context(gzip.open(data_dir / "examples.jsonl.gz", "rb"))
        for number, line in enumerate(source, 1):
            checksum.update(line)
            try:
                row = json.loads(line)
                _check_record(row, collections)
            except ValueError as exc:
                raise ValueError(f"Archive row {number}: {exc}") from exc
            key, split = row["id"], row["split"]
            if key in seen:
                raise ValueError(f"Duplicate ID: {key}")
            seen.add(key)
            for field, mapping in assigned.items():
                if mapping.setdefault(row[field], split) != split:
                    raise ValueError(f"Cross-split {field} at {key}")

            counts[row["collection"]] += 1
            _observe(overall, row)
            _observe(catalogued if row["catalogued"] else uncatalogued, row)
            text = json.dumps(row, sort_keys=True, separators=(",", ":"),
                              ensure_ascii=False, allow_nan=False)
            streams[split].write((text + "\n").encode("utf-8"))

    if checksum.hexdigest() != summary["jsonl_sha256"]:
        raise ValueError("Snapshot JSONL checksum mismatch")
    if len(seen) != summary["record_count"] or overall["splits"] != Counter(summary["splits"]):
        raise ValueError("Snapshot record or split count mismatch")
    expected = Counter({name: c["record_count"] for name, c in collections.items()})
    if counts != expected:
        raise ValueError("Snapshot collection count mismatch")
    if catalogued["record_count"] != summary["catalogued_count"]:
        raise ValueError("Snapshot catalogued count mismatch")
    if "encodings" in summary and overall["encodings"] != Counter(summary["encodings"]):
        raise ValueError("Snapshot encoding count mismatch")
    for check in ("schema", "semantic"):
        result = summary.get(check + "_results")
        if result is not None and overall["validation"][check] != Counter(result):
            raise ValueError(f"Snapshot {check} count mismatch")
    return {
        "version": summary["version"],
        "distinct_groups": len(assigned["group_id"]),
        "distinct_xml_sha256": len(assigned["sha256"]),
        "distinct_scene_sha256": len(assigned["scene_sha256"]),
        "catalogued": catalogued,
        "uncatalogued": uncatalogued,
        **overall,
    }


def _write_json(path, obj):
    text = json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False)
    path.write_bytes((text + "\n").encode("utf-8"))


def export_archives(output_dir: Path, data_dir: Path = DATA_DIR) -> dict:
    """Validate all rows before replacing any output files. Return the manifest."""
    summary = json.loads((data_dir / "archives.json").read_bytes())
    if summary.get("schema_version") != 1:
        raise ValueError("Unsupported Example Archives schema version")

    output_dir.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output_dir) as tmp:
        staging = Path(tmp)
        qa = _export_rows(data_dir, staging, summary)
        _write_json(staging / "qa.json", qa)
        files = {}
        for path in sorted(staging.iterdir()):
            with path.open("rb") as fp:
                digest = hashlib.file_digest(fp, "sha256").hexdigest()
            files[path.name] = {"sha256": digest, "bytes": path.stat().st_size}
        manifest = {**summary, "export_files": files}
        _write_json(staging / "manifest.json", manifest)
        for name in [*files, "manifest.json"]:
            (staging / name).replace(output_dir / name)
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True, help="Destination for the five files")
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR, help="Local snapshot directory")
    args = parser.parse_args()
    manifest = export_archives(args.output_dir, args.data_dir)
    print(f"Exported {manifest['record_count']} scene records from {manifest['version']}")
    for split in SPLITS:
        print(f"{split}: {manifest['splits'].get(split, 0)}")


if __name__ == "__main__":
    main()
