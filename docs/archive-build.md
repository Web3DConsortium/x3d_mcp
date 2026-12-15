# Web3D Example Archives dataset card

Version **2026.12.15** contains one metadata record per parseable X3D scene file in seven collections. Use it to retrieve examples, find recurring structures, investigate QA findings and select material for experiments. The [search and export guide](example-archives.md) explains how to use the MCP resources or write local JSONL partitions.

## Coverage

| Collection | XML members | Indexed scenes | Catalogued examples |
|---|---:|---:|---:|
| Basic | 745 | 744 | 732 |
| Conformance NIST | 763 | 763 | 763 |
| Humanoid Animation | 932 | 932 | 479 |
| Savage | 13,342 | 13,335 | 1,235 |
| VRML 2 Sourcebook | 418 | 418 | 418 |
| X3D for Advanced Modeling | 164 | 164 | 138 |
| X3D for Web Authors | 274 | 274 | 273 |
| **Total** | **16,638** | **16,630** | **4,038** |

The [snapshot manifest](../src/x3d_mcp/data/archives.json) lists three XML parse failures and five entries without an X3D scene. Each exclusion has a file path and reason. Each included record has an XML source path, source URL, SHA-256, archive fingerprint, title, creators, description, license metadata, X3D version and profile, encoding links, node and component names, pattern labels and validation results.

A scene is **catalogued** if the ZIP has a nonempty HTML listing with the same stem and at least one alternate encoding. Of those examples, 4,012 have XML, ClassicVRML, JSON, Java, Python and Turtle. Availability means the ZIP contains a nonempty member. Source websites can change. The remaining 12,592 files are auxiliary scenes, including many individual terrain tiles. Use `catalogued=true` to limit the influence of repeated tiles on a study.

## Provenance and use

The [Web3D Example Archives](https://www.web3d.org/x3d/content/examples/X3dResources.html#Examples) supply the source material. This dataset contains links and metadata only. Linked files, their dependencies and the software used to build the index have separate terms. Consult the [Web3D model license](https://www.web3d.org/x3d/content/examples/license.html) and each model's own notices before reuse.

- The builder reads head metadata. It falls back to the filename for a missing title and omits email addresses from creator names. Missing fields remain visible in `metadata_gaps`.
- `license_references` retains multiple declarations, resolving relative license file references against the model URL. `license` is the first declaration, or null. Twelve catalogued examples have no declaration. A declaration alone does not establish permission to use a scene for training.
- Each `archive_version` is a content fingerprint of the ZIP directory. It is SHA-256 over compact UTF-8 JSON of sorted non-directory `[member name, CRC32, uncompressed byte length]` triples. `sha256` covers the individual XML bytes. `jsonl_sha256` covers the complete uncompressed index with LF line endings.
- `python_build` and `python_self_test` are `not_run` for every record. Source presence and XML validation cannot establish Python execution results. The builder never executes downloaded programs, expands prototypes or retrieves scene references.

## Interpreting QA

The bundled **X3D 4.1 XSD** provides one comparison target even for older scenes. Across all indexed files, 16,517 passed, 112 failed and one validator error was inconclusive. XSD rejections can reflect version differences. The native semantic validator also checks authoring conventions and graph relationships. Each record stores its highest severity and distinct diagnostic codes. The per-code counts in `qa.json` count documents, so multiple categories may apply to one scene.

| Catalogued subset | Count |
|---|---:|
| XSD pass | 3,960 |
| XSD fail | 77 |
| Validator error | 1 |
| Semantic error | 313 |
| Semantic warning, no errors | 997 |
| Semantic information only | 2,228 |
| No semantic findings | 500 |

**290 catalogued examples passed the schema and still had a semantic error.** Use these records to investigate differences between validators. Check prototypes, runtime bindings and intentionally unusual conformance cases before reporting model defects. A starting pool of 2,700 examples passed the schema, had no native warnings or errors, and carried a license declaration. These still require rights and visual review.

Pattern labels are structural hints. For example, `animation-chain` looks for a TimeSensor fraction routed into an interpolator with an outgoing value route. `def-use` looks for a name present in both attributes. Components come from matching element names to the bundled X3DUOM. These labels do not prove behavior, resolve all scoping rules or cover external models.

## Split policy

Every encoding for a scene stays in the same record. Before partitioning, the builder joins records transitively when they share source bytes, a parsed Scene subtree fingerprint, or a case-insensitive filename stem. All files under one `/tiles/` subtree also stay together. The subtree fingerprint omits the document head, comments and ignorable blank text. Matching names can group unrelated scenes, and some edited or renamed variants can evade grouping. Review related examples when designing a benchmark.

The smallest ID in a group determines its SHA-256 `group_id`. The first eight hexadecimal digits modulo ten select test (0), validation (1) or train (2–9). These are group assignments. Large families produce uneven row counts. Pin the snapshot version for comparisons because adding a related scene can change a group's smallest ID. For held-out evaluations, exclude the test split from retrieval and training.

## Rebuild from original ZIPs

For ordinary use, run the [offline exporter](example-archives.md) on the packaged snapshot. To refresh it, download the seven original ZIPs listed in the manifest into a dedicated local directory. Retain their original filenames and allow roughly 5 GB for the downloads. Only process trusted archives. The offline builder raises the XML attribute size limit for large coordinate arrays. It reads ZIP members in place and disables DTD loading, entity substitution and network retrieval.

```sh
uv run python -m dataset.build_archives path/to/archives/X3dExamples*.zip \
  --version 2026.12.15 --output-dir build/archive-snapshot
uv run python -m dataset.export_archives --data-dir build/archive-snapshot \
  --output-dir build/example-archives
```

Compare the archive fingerprints and uncompressed row checksum to reproduce this snapshot. The public ZIPs are updated in place, so preserve exact inputs for long-term reproducibility. Use a new version for changed inputs or indexing rules. Review changes in coverage, license gaps, validation findings and split membership before replacing the two files in `src/x3d_mcp/data/`.

The [CI workflow](../.github/workflows/test.yml) rebuilds all three JSONL partitions, the QA report and manifest from the checked-in snapshot without downloading upstream files. It checks record counts, checksums and split isolation before saving the dataset as a build artifact. The versioned snapshot in Git remains available after CI artifacts expire.
