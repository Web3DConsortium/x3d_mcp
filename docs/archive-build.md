# Web3D Example Archives dataset card

Version **2026.12.18** contains one metadata record per parseable X3D scene file in seven collections. Use it to retrieve examples, find recurring structures, investigate QA findings and select material for experiments. The [search and export guide](example-archives.md) explains how to use the MCP resources or write local JSONL partitions.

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

The **X3D 4.1 XSD** bundled when the snapshot was built provides one comparison target even for older scenes. Across all indexed files, 16,517 passed, 112 failed and one validator error was inconclusive. XSD rejections can reflect version differences. The web3d.org XSD of 16 December 2026, bundled since this snapshot, changes two stored results. [AllBonesLOA5SkeletonsComparison](https://www.web3d.org/x3d/content/examples/HumanoidAnimation/Bones/AllBonesLOA5SkeletonsComparison.x3d) and [LaughingUpperSkeleton](https://www.web3d.org/x3d/content/examples/HumanoidAnimation/Medical/LaughingUpperSkeleton.x3d) now pass because InlineGeometry is accepted as geometry. On 18 December 2026, 102 of the 110 indexed scenes that use a node type changed in that XSD still matched their indexed SHA-256, and no other result changed. The new XSD rejects X3D 3.3 TextureCoordinateGenerator modes such as `SPHERE-REFLECT`, which X3D 4.1 renames with underscores. The native semantic validator also checks authoring conventions and graph relationships. Each record stores its highest severity and distinct diagnostic codes. The per-code counts in `qa.json` count documents, so multiple categories may apply to one scene.

| Catalogued subset | Count |
|---|---:|
| XSD pass | 3,960 |
| XSD fail | 77 |
| Validator error | 1 |
| Semantic error | 172 |
| Semantic warning, no errors | 1,045 |
| Semantic information only | 2,318 |
| No semantic findings | 503 |

**153 catalogued examples passed the schema and still had a semantic error.** Use these records to investigate differences between validators. Check prototypes, runtime bindings and intentionally unusual conformance cases before reporting model defects. A starting pool of 2,792 examples passed the schema, had no native warnings or errors, and carried a license declaration. These still require rights and visual review.

Pattern labels are structural hints. For example, `animation-chain` looks for a TimeSensor fraction routed into an interpolator with an outgoing value route. `def-use` looks for a name present in both attributes. Components come from matching element names to the bundled X3DUOM. These labels do not prove behavior, resolve all scoping rules or cover external models.

## Validation comparison for 2026.12.18

We reran the 2026.12.15 inputs with the previous validator (`561b009`) and the combined fixes for [prototype ROUTEs](https://github.com/Web3DConsortium/x3d_mcp/pull/42), [name typing](https://github.com/Web3DConsortium/x3d_mcp/pull/43) and [schema diagnostics](https://github.com/Web3DConsortium/x3d_mcp/pull/44). Every XML hash, collection fingerprint and split assignment stayed the same. The earlier run reproduced all 16,630 stored schema and semantic results.

| Collection | Scenes | Files with semantic errors before | Files with semantic errors after |
|---|---:|---:|---:|
| Basic | 744 | 85 | 61 |
| Conformance NIST | 763 | 4 | 0 |
| Humanoid Animation | 932 | 34 | 26 |
| Savage | 13,335 | 166 | 78 |
| VRML 2 Sourcebook | 418 | 9 | 5 |
| X3D for Advanced Modeling | 164 | 21 | 15 |
| X3D for Web Authors | 274 | 18 | 9 |
| **Total** | **16,630** | **337** | **194** |

The number of semantic error messages fell from 5,153 to 2,445. No file gained its first error. Of the 143 files that cleared the error threshold, 50 still had warnings, 90 had only informational findings and three had no findings. Among catalogued examples, the count with an XSD pass and a semantic error fell from 290 to 153.

The validator now checks a ProtoInstance against its visible interface. This exposed six type mismatches and one connection to an initializeOnly field in five already flagged scenes. Two development examples also exercise inaccessible or forward DEF references. These findings need model-specific review. See the [Schematron comparison](../docs/schematron.md#what-the-checks-found) for the separate 274-file check.

For NIST `ColorInterpolator/keys1000.x3d`, libxml2 still cannot complete a full schema check. The snapshot retains `schema=not_run`. The live `validate_x3d` tool now returns `valid=false` with three diagnostics for the bundled schema's color pattern and a note about partial checks. A partial retry cannot certify the scene. The [upstream pattern discussion](https://github.com/Web3DConsortium/x3d_mcp/issues/41#issuecomment-7814757610) concerns in-range numbers written in scientific notation.

## Split policy

Every encoding for a scene stays in the same record. Before partitioning, the builder joins records transitively when they share source bytes, a parsed Scene subtree fingerprint, or a case-insensitive filename stem. All files under one `/tiles/` subtree also stay together. The subtree fingerprint omits the document head, comments and ignorable blank text. Matching names can group unrelated scenes, and some edited or renamed variants can evade grouping. Review related examples when designing a benchmark.

The smallest ID in a group determines its SHA-256 `group_id`. The first eight hexadecimal digits modulo ten select test (0), validation (1) or train (2–9). These are group assignments. Large families produce uneven row counts. Pin the snapshot version for comparisons because adding a related scene can change a group's smallest ID. For held-out evaluations, exclude the test split from retrieval and training.

## Rebuild from original ZIPs

For ordinary use, run the [offline exporter](example-archives.md) on the packaged snapshot. To refresh it, download the seven original ZIPs listed in the manifest into a dedicated local directory. Retain their original filenames and allow roughly 5 GB for the downloads. Only process trusted archives. The offline builder raises the XML attribute size limit for large coordinate arrays. It reads ZIP members in place and disables DTD loading, entity substitution and network retrieval.

```sh
uv run python -m dataset.build_archives path/to/archives/X3dExamples*.zip \
  --version 2026.12.18 --output-dir build/archive-snapshot
uv run python -m dataset.export_archives --data-dir build/archive-snapshot \
  --output-dir build/example-archives
```

Compare the archive fingerprints and uncompressed row checksum to reproduce this snapshot. The public ZIPs are updated in place, so preserve exact inputs for long-term reproducibility. Use a new version for changed inputs or indexing rules. Review changes in coverage, license gaps, validation findings and split membership before replacing the two files in `src/x3d_mcp/data/`.

The [CI workflow](../.github/workflows/test.yml) rebuilds all three JSONL partitions, the QA report and manifest from the checked-in snapshot without downloading upstream files. It checks record counts, checksums and split isolation before saving the dataset as a build artifact. The versioned snapshot in Git remains available after CI artifacts expire.
