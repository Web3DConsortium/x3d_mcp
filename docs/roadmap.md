# X3D MCP roadmap

This page groups the open work by what a user should be able to do next. See [installation and client setup](../README.md#quickstart) for what works today.

## Install and operate the server

- [Distribution · #24](https://github.com/Web3DConsortium/x3d_mcp/issues/24). The wheel installs under `x3d_mcp` and includes the validation assets. [CI](../.github/workflows/test.yml) exercises both launch commands in a clean environment. Before publishing, verify package ownership, license and release metadata, then test the published artifact in a fresh client. Register the verified package with the MCP Registry.
- [Endpoint setup · #30](https://github.com/Web3DConsortium/x3d_mcp/issues/30). The [HTTP guide](../README.md#streamable-http-transport) covers self-hosting, client URLs, health checks and the limits of remote sessions. Any shared service needs an operator, authentication, resource limits and a data retention policy. PNG rendering remains local to trusted stdio sessions.
- [Studio proposal · PR #32](https://github.com/Web3DConsortium/x3d_mcp/pull/32). Decide where the web client belongs and who would maintain it. Before integration, review API authorization and input limits, pin the viewer, remove unrelated files and add tests for the API, UI and a complete authoring session.

## Improve validation

[The QA pipeline · #23](https://github.com/Web3DConsortium/x3d_mcp/issues/23) tracks individual rules from the Scene Authoring Hints and Schematron. For each rule, identify the source, show what escapes existing checks, add positive and negative tests, and include a row in the [ablation matrix](../evaluation/ablation_matrix.py). Examine archive results before assigning error severity.

- [IndexedFaceSet · PR #25](https://github.com/Web3DConsortium/x3d_mcp/pull/25) checks static index bounds and face structure. See the [archive results](#archive-results) below. Checking coincident positions under different indices would require a separate rule.
- [Direct Schematron evaluation · #29](https://github.com/Web3DConsortium/x3d_mcp/issues/29) is a separate experiment within #23. Compare an optional local Saxon backend with the existing checks on the same scenes. Measure additional findings, false positives, download size and run time. Keep large stylesheets out of the default installation.
- [Model documentation · #28](https://github.com/Web3DConsortium/x3d_mcp/issues/28). Evaluate a pinned local copy of X3dToXhtml.xslt using the animation-chain example. Check field descriptions, links and escaping before offering generated HTML. Share the optional XSLT runtime with #29 if it fits both use cases.

### Archive results

On 15 December 2026 the [mesh scanner](../evaluation/coordindex_archives.py) read every `.x3d` member of seven [Web3D Example Archives](https://www.web3d.org/x3d/content/examples/X3dResources.html#Examples). Counts include original files and copies. A mesh is an IndexedFaceSet definition, excluding USE references. Files with errors are a subset of flagged files.

| Collection | Files | XML parse failures | Files with meshes | Meshes | Flagged files | Files with errors |
|---|---:|---:|---:|---:|---:|---:|
| Basic | 745 | 1 | 251 | 1,381 | 18 | 1 |
| Conformance NIST | 763 | 0 | 218 | 384 | 2 | 0 |
| Humanoid Animation | 932 | 0 | 859 | 8,516 | 10 | 8 |
| Savage | 13,342 | 2 | 431 | 7,784 | 65 | 8 |
| VRML 2 Sourcebook | 418 | 0 | 79 | 127 | 3 | 0 |
| X3D for Advanced Modeling | 164 | 0 | 95 | 3,152 | 15 | 8 |
| X3D for Web Authors | 274 | 0 | 61 | 99 | 7 | 0 |
| **Total** | **16,638** | **3** | **1,994** | **21,443** | **120** | **25** |

The original PR reported errors in 29 files. Accounting for prototype and runtime bindings removed four of those findings. No additional file gained an error. The revised check also flags repeated vertices inside faces terminated by `-1`. In all, 95 files had warnings alone. Examples of errors include index 95 in a 95-point array and index 1314 in a 26-point array. Three members could not be parsed as XML (`4ducks.x3d`, `master03.x3d` and `master04.x3d`). These results measure a single rule. They do not establish whether an entire scene conforms to X3D. See [reproduction instructions](../README.md#checking-mesh-diagnostics-against-the-example-archives) and [the test log](../output/logs/25.log).

## Query scenes and compare standards

[Ontology support · #16](https://github.com/Web3DConsortium/x3d_mcp/issues/16) provides a read-only Turtle resource and three [query tools](../README.md#semantic-query-tools). The ontology describes the standard. It has no access to an author's in-memory scene.

- [Scene queries · #20](https://github.com/Web3DConsortium/x3d_mcp/issues/20). Build guided examples around the [existing Turtle fixtures](../tests/test_scene_semantics_fixtures.py). Then prototype `query_scene_semantics` over supplied Turtle and the local ontology, with the same read-only query restrictions and no external retrieval. Confirm known answers for DEF/USE references and animation chains.
- [Ontology 4.1 · #26](https://github.com/Web3DConsortium/x3d_mcp/issues/26). Compare the draft with the bundled 4.0 ontology. Record the changes in [XSD agreement](../evaluation/cross_validate_ontology.py), unexpected rejections and inconclusive cases before changing the default. Ontology containment answers remain advisory.

## Build a reproducible research dataset

1. [Archive index and corpus · #22](https://github.com/Web3DConsortium/x3d_mcp/issues/22). Start with a small versioned metadata index linking to the source encodings. Record provenance, checksums, licenses and validation outcomes. Verify redistribution rights before packaging examples.
2. [Training data · #31](https://github.com/Web3DConsortium/x3d_mcp/issues/31). Use that index to select tested examples and label design patterns. Keep all encodings and variants of one scene in the same train or evaluation split.
3. [Benchmark · #12](https://github.com/Web3DConsortium/x3d_mcp/issues/12). Reuse published Web3D 2024 prompts where possible. Compare direct generation and MCP-assisted generation with the same model, prompts and budget. Report XML validity, semantic findings, visual task completion, retries and cost separately.
4. [Web3D 2026 materials · #15](https://github.com/Web3DConsortium/x3d_mcp/issues/15). The [paper](Model_Context_Protocol__MCP__for_Machine_Aided_X3D_Authoring.pdf) is available. Link the proceedings, slides and recording when available for distribution.
