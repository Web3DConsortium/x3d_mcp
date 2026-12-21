# Query an X3D scene with SPARQL

Use `query_scene_semantics` to ask about **one supplied Turtle export** alongside the bundled ontology. For questions about the standard alone, use `query_ontology`, `node_parents` or `describe_ontology_term`. All four tools accept `ontology_version` with default `"4.0"` and optional draft `"4.1"`. Read either ontology as Turtle at `x3d://ontology/4.0` or `x3d://ontology/4.1`.

## First query

Pass these arguments to `query_scene_semantics` in an MCP client. This example is self-contained.

```json
{
  "scene_ttl": "@prefix : <https://example.org/sample#> .\n@prefix x3do: <https://www.web3d.org/specifications/X3dOntology4.0#> .\n:Label a x3do:Text ; x3do:DEF 'Label' .",
  "sparql": "SELECT ?name ?type WHERE { ?node x3do:DEF ?name ; a ?type . ?type rdfs:subClassOf* x3do:X3DGeometryNode }"
}
```

The result joins the scene's `Text` instance to the ontology's type hierarchy.

```json
{"rows": [{"name": "Label", "type": "Text"}], "count": 1}
```

A SELECT row contains string values. An ASK query returns a single row with a Boolean `ask` field. An invalid query or document returns an `error` message. Use an explicit `LIMIT` to keep tabular results small.

## Reading an archive export

1. Copy the contents of a `.ttl` export into `scene_ttl`. Try the [local fixtures](../tests/fixtures/semantics) for offline examples. XML, paths and URLs are unsupported. Each call reads its own triples, independently of the granular scene and other sessions.
2. Match `ontology_version` to the export's `@prefix x3do:` declaration. Look for `X3dOntology4.0#` or `X3dOntology4.1#`. This is the vocabulary of the export and may differ from the original scene's version. A mismatched `x3do` declaration raises an error.
3. Supply a SELECT or ASK query as `sparql`. Both query tools predeclare `rdf:`, `rdfs:`, `owl:`, `xsd:` and `dcterms:`. Use `x3do:` for ontology terms in a scene query and `x3d:` in an ontology-only query. Use `scene:` for the export's default Turtle namespace when present. Declare additional prefixes explicitly in your query.

The [Web3D export conventions](https://www.web3d.org/x3d/content/semantics/semantics.html) give a DEF named `Label` the subject `:Label`, accessible as `scene:Label`. A USE occurrence can appear as `:Label-USE-1` linked to the original by `owl:sameAs`. Unnamed nodes get positional names such as `:Shape_2_2_2_1`. FontStyle's `style` field is named `styleSelection`. The tool evaluates explicit triples and property paths. It does not run an OWL reasoner.

The server parses inline Turtle with a fixed base IRI. A relative IRI without its own base resolves against `https://scene.invalid/`. Imports and linked assets are never fetched. The query tools reject `SERVICE`, `FROM`, `FROM NAMED`, graph construction and updates. Treat returned scene content as untrusted data. For shared deployments, bound request sizes and execution time outside the server.

## Example questions

### Which color does a reused material reference?

Use [HelloWorld.ttl](../tests/fixtures/semantics/HelloWorld.ttl). The first value of its diffuse color list is `0.980392`.

```sparql
SELECT ?red WHERE {
  scene:MaterialOffWhite-USE-1 owl:sameAs ?material .
  ?material x3do:diffuseColor/rdf:first ?red .
}
```

### Which clock changes the sphere's material?

Use [ColorInterpolatorExample.ttl](../tests/fixtures/semantics/ColorInterpolatorExample.ttl). Join the two ROUTEs by their DEF strings. `AnimationClock` drives `SphereMaterial.diffuseColor`.

```sparql
SELECT ?clock ?target ?field WHERE {
  ?timer a x3do:TimeSensor ; x3do:DEF ?clock .
  ?first a x3do:ROUTE ; x3do:fromNode ?clock ; x3do:toNode ?name .
  ?interpolator a x3do:ColorInterpolator ; x3do:DEF ?name .
  ?second a x3do:ROUTE ; x3do:fromNode ?name ;
          x3do:toNode ?target ; x3do:toField ?field .
  ?material a x3do:Material ; x3do:DEF ?target .
}
```

### Does this scene contain an HAnim humanoid?

Use [JoeKick.ttl](../tests/fixtures/semantics/JoeKick.ttl) for a true result and HelloWorld for false.

```sparql
ASK { ?h a x3do:HAnimHumanoid }
```

### What title appears in the 4.1 example?

Set `ontology_version` to `"4.1"` and supply [AllBonesCollection.ttl](https://www.web3d.org/x3d/content/examples/HumanoidAnimation/Bones/AllBonesCollection.ttl). The [WorldInfo example in #26](https://github.com/Web3DConsortium/x3d_mcp/issues/26) returns `WorldInfo_2_1`, `AllBonesCollection.x3d` and `Scene`.

```sparql
SELECT ?name ?title ?parent WHERE {
  ?info a x3do:WorldInfo ; x3do:title ?title ; x3do:hasParent ?p .
  BIND (strafter(xsd:string(?info), "#") AS ?name)
  BIND (strafter(xsd:string(?p), "#") AS ?parent)
}
```

## Choosing an ontology

The 4.1 draft adds classes such as `GaussianSplats` and their properties. Since the web3d.org release of 31 October 2026, both ontologies name node-valued fields with a `has` prefix, so `node_parents("Sphere")` reports Shape's field as `hasGeometry` in either version. These are ontology names. Use `describe_node` for authoring field names and validate the actual XML with both `validate_x3d` and `validate_semantic`.

On 21 December 2026 the [comparison tool](../evaluation/cross_validate_ontology.py) checked every concrete child type in the bundled 4.1 X3DUOM against the 4.1 XSD, using the web3d.org files recorded in [`ci/web3d_sources.json`](../ci/web3d_sources.json). Each prediction tests one parent, field and child in a minimal XML document. The candidate sets change between versions.

| Ontology | Triples | Child types | Predictions | XSD accepted | Placement rejected | Inconclusive |
|---|---:|---:|---:|---:|---:|---:|
| 4.0 | 17,676 | 267 | 10,173 | 5,152 | 3,703 | 1,318 |
| 4.1 draft | 18,108 | 267 | 10,837 | 5,334 | 4,141 | 1,362 |

The previous files reproduce the 15 December results (4.0: 10,260 predictions, 4,979 accepted; 4.1: 10,801 and 5,206). The revised 4.0 ontology predicts 129 fewer placements. In the 16 December XSD and X3DUOM, HAnimJoint accepts any child node, HAnimSite and HAnimHumanoid accept displacers, HAnimSite gains a `coord` field. The XSD now treats InlineGeometry as a geometry node, as X3DUOM already did. The 4.1 ontology still places InlineGeometry among grouping children, so the XSD now rejects those predictions. For the six default child types, 4.1 adds rejected PointLight and TimeSensor placements under HAnimHumanoid and HAnimPose. In the 21 December files, cube map textures are single texture nodes. Both ontologies now place them in material texture fields such as Material `ambientTexture`, and the XSD rejects those placements. Compared with the 18 December files, predictions and rejections rise by 42 for 4.0 and by 36 for 4.1, and the accepted counts do not change. Inconclusive cases include required attributes or enclosing structures missing from the minimal document. For example, the BoundedPhysicsModel test needs more content under ParticleSystem. Among unpredicted control placements the XSD accepted one in 4.0 (RenderedTexture under Material) and zero in 4.1. These measurements show why containment results remain advisory.

```bash
uv run python -m evaluation.cross_validate_ontology --ontology-version both
uv run python -m evaluation.cross_validate_ontology --ontology-version both --all
uv run --extra dev python -m pytest -q tests/test_scene_queries.py tests/test_scene_semantics_fixtures.py tests/test_semantics_ontology.py
```

### Source and license

The [bundled draft](../src/x3d_mcp/validation/schemas/X3dOntology4.1.ttl) comes from [Web3D's 4.1 ontology](https://www.web3d.org/x3d/content/semantics/ontologies/X3dOntology4.1.ttl) by Don Brutzman and Jakub Flotyński, dated 29 September 2026 and retrieved 15 December 2026. The [Web3D license](https://www.web3d.org/x3d/content/semantics/license.html) is included in [LICENSE](../LICENSE). The bundled copy is the unmodified file, SHA-256 `057f1ba083a636aa50332f87fda0bfa76793876c2b14c86f51dd6db55639f2d8`, also published as [X3dOntology4.1.ttl](https://www.web3d.org/specifications/X3dOntology4.1.ttl). [`ci/web3d_sources.json`](../ci/web3d_sources.json) records the source of each bundled ontology.
