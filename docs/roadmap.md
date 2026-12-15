# X3D MCP roadmap

This page groups the open work by what a user should be able to do next. See [installation and client setup](../README.md#quickstart) for what works today.

## Install and operate the server

- [Distribution · #24](https://github.com/Web3DConsortium/x3d_mcp/issues/24). The [release guide](releasing.md) covers wheel and source archives, versioned Docker images and MCP Registry metadata. CI prepares artifacts. Publication to TestPyPI, PyPI, GitHub Container Registry and the MCP Registry is a separate manual process.
- [Endpoint setup · #30](https://github.com/Web3DConsortium/x3d_mcp/issues/30). The [HTTP guide](../README.md#streamable-http-transport) covers self-hosting, client URLs, health checks and the limits of remote sessions. Any shared service needs an operator, authentication, resource limits and a data retention policy. PNG rendering remains local to trusted stdio sessions.
- [Studio proposal · PR #32](https://github.com/Web3DConsortium/x3d_mcp/pull/32). Deferred. We recommend a separate `Web3DConsortium/x3d-studio` repository for the Next.js client, with its own maintainers, dependencies and release cadence. Keep the integration at the MCP boundary. Before accepting the client, review API authorization and input limits, pin the viewer, remove unrelated files and test an end-to-end authoring session.

## Improve validation

[The QA pipeline · #23](https://github.com/Web3DConsortium/x3d_mcp/issues/23) tracks individual rules from the Scene Authoring Hints and Schematron. For each rule, identify the source, show what escapes existing checks, add positive and negative tests, and include a row in the [ablation matrix](../evaluation/ablation_matrix.py). Examine archive results before assigning error severity.

- [IndexedFaceSet · PR #25](https://github.com/Web3DConsortium/x3d_mcp/pull/25) checks static index bounds and face structure. See the [archive results](#archive-results) below. Checking coincident positions under different indices would require a separate rule.
- [Direct Schematron evaluation · #29](https://github.com/Web3DConsortium/x3d_mcp/issues/29). [Optional Schematron validation](schematron.md) runs the Web3D rules through SaxonC. Its results are advisory. Continue measuring high-value checks for the native validator in #23, including malformed resource URLs and fallback ordering.
- [Model documentation · #28](https://github.com/Web3DConsortium/x3d_mcp/issues/28). [Generate HTML documentation](model-documentation.md) with the pinned Web3D X3dToXhtml stylesheet. The tool shares the local XSLT worker with Schematron.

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

- [Scene queries · #20](https://github.com/Web3DConsortium/x3d_mcp/issues/20). [Guided examples](scene-queries.md) cover `query_scene_semantics` on inline Turtle, including DEF/USE references and animation chains. Conversion of XML into triples remains a possible follow-up.
- [Ontology 4.1 · #26](https://github.com/Web3DConsortium/x3d_mcp/issues/26). The 4.1 draft is available by request. Keep 4.0 as the default and [compare both versions](scene-queries.md) against the XSD when updating the bundled assets. Ontology answers remain advisory.

## Build a reproducible research dataset

1. [Archive index and corpus · #22](https://github.com/Web3DConsortium/x3d_mcp/issues/22). The [search tool and MCP resources](example-archives.md) cover seven collections. CI builds versioned JSONL partitions and checks their provenance. Keep the upstream ZIP fingerprints with each refresh.
2. [Training data · #31](https://github.com/Web3DConsortium/x3d_mcp/issues/31). The [dataset card](archive-build.md) records validation differences, metadata coverage, design patterns and split rules. Review rights and group boundaries before selecting scenes for training. Instruction pairs, training runs and third-party hosting remain separate follow-ups.
3. [Benchmark · #12](https://github.com/Web3DConsortium/x3d_mcp/issues/12). Reuse published Web3D 2024 prompts where possible. Compare direct generation and MCP-assisted generation with the same model, prompts and budget. Report XML validity, semantic findings, visual task completion, retries and cost separately.
4. [Web3D 2026 materials · #15](https://github.com/Web3DConsortium/x3d_mcp/issues/15). The [paper](Model_Context_Protocol__MCP__for_Machine_Aided_X3D_Authoring.pdf) is available. Link the proceedings, slides and recording when available for distribution.
