# Search the Web3D Example Archives

Use `search_examples` to find models by structure, subject or encoding. The MCP server searches a local metadata snapshot of the [Web3D Example Archives](https://www.web3d.org/x3d/content/examples/X3dResources.html#Examples). You can search and read records offline. Opening a model link is a separate action that requires access to the source.

## Find a scene

Read the MCP resource `x3d://examples/index` to see the snapshot version, included collections, counts, validation target, input fingerprints and exclusions. For a first search, call `search_examples` with these arguments.

```json
{
  "query": "HelloWorld",
  "collection": "X3dForWebAuthors",
  "component": "Geometry3D",
  "node": "Sphere",
  "encoding": "turtle",
  "catalogued": true,
  "schema": "pass",
  "has_license": true,
  "limit": 1
}
```

Read the `uri` from the first result as an MCP resource. For HelloWorld it is `x3d://examples/X3dForWebAuthors%2FChapter01TechnicalOverview%2FHelloWorld`. This uses the resource template `x3d://examples/{scene_id}`. The ID is case-sensitive, with slashes encoded as `%2F`. Use the returned URI unchanged.

The full record contains the source path, file and scene hashes, archive version, title, description, creators, license references, validation checks, typed node and component lists, pattern labels, split and links. Use `documentation_url` for the model's documentation when available. Each key of `encodings` maps to a source URL. For [scene-level SPARQL](scene-queries.md), retrieve the confirmed Turtle export separately and pass its **text** to `query_scene_semantics`.

## Narrow the search

Filters combine with AND. Text filters ignore case. The response includes `version`, `total`, `offset`, `next_offset` and `results`. Catalogued records appear first, then other records, with each group ordered by ID. Use the same filters and set `offset` to `next_offset` for the next page. A null `next_offset` ends the result set.

| Argument | Behavior |
|---|---|
| `query` | Literal substring of the ID, title or description, up to 256 characters |
| `collection` | An exact name from the index, such as `Basic` or `X3dForWebAuthors` |
| `component`, `node` | Exact names, such as `Interpolation` and `TimeSensor` |
| `pattern` | Structural label, such as `animation-chain`, `def-use`, `indexed-mesh` or `typed-metadata` |
| `encoding` | `xml`, `classicvrml`, `json`, `python`, `java` or `turtle` |
| `catalogued` | True requires an HTML documentation file and at least one alternate encoding in the archive. False selects the remaining files, including many terrain tiles. Omit to search both. |
| `schema` | `pass`, `fail` or `not_run` against the X3D 4.1 XSD bundled when the snapshot was built ([changes since](archive-build.md#interpreting-qa)) |
| `has_license` | True requires a recorded declaration. False finds files missing one. |
| `split` | `train`, `validation` or `test` |
| `limit`, `offset` | Page size of 1–50 (default 10) and nonnegative start index (default 0) |

For example, this query finds catalogued animation chains with a Turtle export and a time sensor.

```json
{
  "collection": "X3dForWebAuthors",
  "node": "TimeSensor",
  "component": "Interpolation",
  "pattern": "animation-chain",
  "encoding": "turtle",
  "catalogued": true,
  "limit": 5
}
```

In snapshot `2026.12.18`, 83 examples match. A structural label indicates a candidate pattern. Verify intended behavior in the model itself. The schema result concerns the XML file only. Availability of another encoding records its presence in the ZIP. Python build and self-test fields remain `not_run` because the indexing process does not execute archive programs.

## Export the research dataset

Run this standard-library command from a source checkout with Python 3.12 or later. It uses the bundled snapshot by default. To check a rebuilt snapshot, pass `--data-dir` pointing to the directory containing `archives.json` and `examples.jsonl.gz`.

```sh
python -m dataset.export_archives --output-dir build/example-archives
```

The [exporter](../dataset/export_archives.py) checks the uncompressed snapshot digest, provenance fields, scene identities, counts and split boundaries before replacing its five output files.

| File | Contents |
|---|---|
| `train.jsonl`, `validation.jsonl`, `test.jsonl` | One UTF-8 JSON object per scene, with all encoding links in the same row |
| `manifest.json` | Versioned snapshot summary and `export_files` with byte lengths and SHA-256 hashes of each split and the QA report |
| `qa.json` | Group and fingerprint counts, per-scene frequencies for components, nodes, patterns, encodings, missing metadata and validation outcomes, with separate `catalogued` and `uncatalogued` breakdowns |

In each scene's `validation` object, `semantic` records the highest severity from the native checks (`error`, `warning`, `info` or `clean`). Inspect `schema_codes` and `semantic_codes` to identify candidates for review. In `qa.json` each code counts **documents** that reported it, once per document even if multiple nodes triggered the same code. A scene can contribute to several codes.

The [build guide](archive-build.md) explains collection provenance, feature extraction and split assignment. Keep each `group_id` in one split and reserve the test set for evaluation. The exporter checks that no group ID, XML hash or scene hash crosses a split. Similar models can still exist in different groups. Review these for the specific benchmark before drawing conclusions.

### Coverage in snapshot 2026.12.18

| Records | Train | Validation | Test | Total | Missing license declaration |
|---|---:|---:|---:|---:|---:|
| Catalogued | 3,274 | 379 | 385 | 4,038 | 12 |
| All XML scenes | 13,704 | 2,140 | 786 | 16,630 | 12,439 |

For a first study of design patterns, inspect the catalogued subset. Repeated auxiliary XML files can substantially change corpus-wide frequencies. A null `license` indicates missing source metadata. Read `license_references` and check the model and related assets before reuse. A declaration alone does not establish permission to train or redistribute.

To review training candidates without fetching any files, the following command prints IDs and XML links for catalogued animation chains that passed the schema check and have a license declaration.

```sh
python - <<'PY'
import json
from pathlib import Path

with Path("build/example-archives/train.jsonl").open(encoding="utf-8") as source:
    for line in source:
        row = json.loads(line)
        if (row["catalogued"] and row["license"]
                and row["validation"]["schema"] == "pass"
                and "animation-chain" in row["patterns"]):
            print(row["id"], row["source_url"])
PY
```

These research records contain metadata and links. The [instruction dataset tools](../dataset/schema.py) use a different schema with an instruction and model output per row. No instruction pairs or model bodies are included in this export.
