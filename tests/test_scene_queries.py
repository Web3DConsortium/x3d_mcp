"""Exercise the scene and versioned ontology tools through FastMCP."""

import asyncio
import json
from pathlib import Path

from mcp.server.fastmcp import FastMCP
import pytest

from x3d_mcp.tools.semantics import register
from x3d_mcp.x3d_utils.ontology import ONTOLOGY_PATHS, get_ontology

FIXTURES = Path(__file__).parent / "fixtures" / "semantics"
HELLO = (FIXTURES / "HelloWorld.ttl").read_text(encoding="utf-8")
DRAFT = """@prefix : <https://example.org/bones#> .
@prefix x3do: <https://www.web3d.org/specifications/X3dOntology4.1#> .
:WorldInfo_2_1 a x3do:WorldInfo ;
    x3do:title "AllBonesCollection.x3d" ;
    x3do:hasParent :Scene .
"""


@pytest.fixture(scope="module")
def mcp():
    server = FastMCP("scene-query-test")
    register(server)
    return server


def call(mcp, name, **args):
    result = asyncio.run(mcp.call_tool(name, args))
    content = result[0] if isinstance(result, tuple) else result
    return json.loads(content[0].text)


def scene(mcp, sparql, text=HELLO, **kwargs):
    return call(mcp, "query_scene_semantics", scene_ttl=text, sparql=sparql, **kwargs)


def test_scene_query_joins_ontology_and_preserves_scene_iris(mcp):
    result = scene(mcp, """
        SELECT ?node ?type WHERE {
            ?node x3do:DEF 'TextMessage' ; a ?type .
            ?type rdfs:subClassOf* x3do:X3DGeometryNode .
        }
    """)
    assert result["count"] == 1
    assert result["rows"][0]["node"].endswith("HelloWorld.ttl#TextMessage")
    assert result["rows"][0]["type"] == "Text"


def test_scene_material_use_and_rdf_list(mcp):
    result = scene(mcp, """
        SELECT ?red WHERE {
            scene:MaterialOffWhite-USE-1 owl:sameAs ?material .
            ?material x3do:diffuseColor/rdf:first ?red .
        }
    """)
    assert result == {"count": 1, "rows": [{"red": "0.980392"}]}


def test_scene_route_chain(mcp):
    graph = (FIXTURES / "ColorInterpolatorExample.ttl").read_text(encoding="utf-8")
    result = scene(mcp, """
        SELECT ?clock ?target ?field WHERE {
            ?timer a x3do:TimeSensor ; x3do:DEF ?clock .
            ?first a x3do:ROUTE ; x3do:fromNode ?clock ; x3do:toNode ?name .
            ?interpolator a x3do:ColorInterpolator ; x3do:DEF ?name .
            ?second a x3do:ROUTE ; x3do:fromNode ?name ;
                    x3do:toNode ?target ; x3do:toField ?field .
            ?material a x3do:Material ; x3do:DEF ?target .
        }
    """, graph)
    assert result["rows"] == [
        {"clock": "AnimationClock", "target": "SphereMaterial", "field": "diffuseColor"}
    ]


def test_scene_data_scoped_to_one_call(mcp):
    size = len(get_ontology().graph)
    graph = (FIXTURES / "JoeKick.ttl").read_text(encoding="utf-8")
    ask = "ASK { ?h a x3do:HAnimHumanoid }"
    assert scene(mcp, ask, graph)["rows"] == [{"ask": True}]
    assert scene(mcp, ask)["rows"] == [{"ask": False}]
    assert len(get_ontology().graph) == size
    assert call(mcp, "query_ontology", sparql="ASK { ?h a x3d:HAnimHumanoid }")["rows"] == [
        {"ask": False}
    ]


def test_world_info_and_draft_version_selection(mcp):
    # The WorldInfo query in #26 uses the 4.1 namespace and local node names.
    sparql = """
        SELECT ?name ?title ?parent WHERE {
            ?info a x3do:WorldInfo ; x3do:title ?title ; x3do:hasParent ?p .
            BIND (strafter(xsd:string(?info), "#") AS ?name)
            BIND (strafter(xsd:string(?p), "#") AS ?parent)
        }
    """
    assert "ontology_version" in scene(mcp, sparql, DRAFT)["error"]
    assert scene(mcp, sparql, DRAFT, ontology_version="4.1")["rows"] == [
        {"name": "WorldInfo_2_1", "title": "AllBonesCollection.x3d", "parent": "Scene"}
    ]


def test_versioned_ontology_tools(mcp):
    assert get_ontology() is get_ontology("4.0")
    assert get_ontology("4.1") is not get_ontology()
    ask = "ASK { x3d:GaussianSplats a owl:Class }"
    assert call(mcp, "query_ontology", sparql=ask)["rows"] == [{"ask": False}]
    assert call(mcp, "query_ontology", sparql=ask, ontology_version="4.1")["rows"] == [
        {"ask": True}
    ]
    info = call(mcp, "describe_ontology_term", term="GaussianSplats", ontology_version="4.1")
    assert info["term"] == "GaussianSplats"
    parents = call(mcp, "node_parents", node_type="Sphere", ontology_version="4.1")
    assert {"parent": "Shape", "field": "hasGeometry"} in parents["parents"]
    with pytest.raises(ValueError, match="ontology_version"):
        get_ontology("unknown")


def test_draft_resource_serves_bundled_file(mcp):
    async def verify():
        resource, = await mcp.read_resource("x3d://ontology/4.1")
        assert resource.mime_type == "text/turtle"
        assert resource.content == ONTOLOGY_PATHS["4.1"].read_text(encoding="utf-8")

    asyncio.run(verify())


@pytest.mark.parametrize("text", ["", "# empty", "<X3D/>", "invalid turtle", "HelloWorld.ttl"])
def test_scene_requires_turtle_text(mcp, text):
    assert "scene_ttl" in scene(mcp, "ASK { ?s ?p ?o }", text)["error"]


@pytest.mark.parametrize("sparql", [
    "SELECT * WHERE { SERVICE <https://example.invalid/> { ?s ?p ?o } }",
    "SELECT * FROM <https://example.invalid/> WHERE { ?s ?p ?o }",
    "ASK FROM NAMED <https://example.invalid/> { GRAPH ?g { ?s ?p ?o } }",
    "CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }",
    "DESCRIBE <urn:scene>",
    "INSERT DATA { <urn:s> <urn:p> <urn:o> }",
])
def test_scene_rejects_unsupported_queries_before_evaluation(mcp, monkeypatch, sparql):
    def unexpected(*args, **kwargs):
        pytest.fail("restricted query reached the evaluator")

    monkeypatch.setattr("rdflib.Graph.query", unexpected)
    assert "error" in scene(mcp, sparql)


def test_inline_scene_uses_fixed_base_and_rejects_actual_file_path(mcp):
    result = scene(mcp, "SELECT ?s WHERE { ?s a x3do:Shape }",
                   "<shape> a <https://www.web3d.org/specifications/X3dOntology4.0#Shape> .")
    assert result["rows"] == [{"s": "https://scene.invalid/shape"}]
    path = str(FIXTURES / "HelloWorld.ttl")
    assert "scene_ttl" in scene(mcp, "ASK { ?s ?p ?o }", path)["error"]


def test_draft_comparison_counts_rejections_separately(capsys):
    from evaluation.cross_validate_ontology import main

    main(["Sphere"], "4.1")
    output = capsys.readouterr().out
    assert "REJECTED NurbsSet via hasGeometry" in output
    assert "predicted=10, accepted=5, rejected=3, inconclusive=2" in output
