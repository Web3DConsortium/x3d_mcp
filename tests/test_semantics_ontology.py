"""Tests for the X3D Ontology loader and semantics tools."""

import json

import pytest

from x3d_mcp.x3d_utils.ontology import get_ontology


@pytest.fixture(scope="module")
def onto():
    return get_ontology()


def test_ontology_loads(onto):
    assert len(onto.graph) > 15000


def test_singleton():
    assert get_ontology() is get_ontology()


def test_sphere_is_geometry_node(onto):
    rows = onto.query("""
ASK { x3d:Sphere rdfs:subClassOf x3d:X3DGeometryNode }
""")
    assert rows == [{"ask": True}]


def test_select_returns_rows(onto):
    rows = onto.query("""
SELECT ?cls WHERE { ?cls rdfs:subClassOf x3d:X3DGeometryNode } LIMIT 5
""")
    assert len(rows) == 5
    assert all("cls" in r for r in rows)


def test_node_parents_sphere(onto):
    rows = onto.node_parents("Sphere")
    parents = {r["parent"] for r in rows}
    # Canonical geometry parents from the specification
    assert "Shape" in parents
    assert "ParticleSystem" in parents
    assert "RigidBody" in parents
    # The admitting field is reported alongside each parent. Since the
    # 31 October 2026 release, the 4.0 ontology names node-valued fields
    # hasGeometry, hasAppearance and so on, as the 4.1 draft does.
    shape_fields = {r["field"] for r in rows if r["parent"] == "Shape"}
    assert "hasGeometry" in shape_fields


def test_node_parents_material(onto):
    rows = onto.node_parents("Material")
    parents = {r["parent"] for r in rows}
    assert "Appearance" in parents


def test_describe_term_class(onto):
    info = onto.describe_term("Sphere")
    assert info["term"] == "Sphere"
    assert "X3DGeometryNode" in info["superClasses"]


def test_describe_term_property(onto):
    info = onto.describe_term("hasGeometry")
    assert "http://www.w3.org/2002/07/owl#ObjectProperty" in info["types"]
    assert "hasChild" in info["superProperties"]
    assert "X3DGeometryNode" in info["ranges"]
    assert "Shape" in info["domains"]


def test_describe_term_unknown(onto):
    info = onto.describe_term("NotARealTerm")
    assert "error" in info


def test_mcp_tools_registered():
    from mcp.server.fastmcp import FastMCP
    from x3d_mcp.tools import semantics

    mcp = FastMCP("test")
    semantics.register(mcp)
    import asyncio
    tools = asyncio.run(mcp.list_tools())
    names = {t.name for t in tools}
    assert {"query_ontology", "node_parents", "describe_ontology_term"} <= names


def test_query_ontology_tool_output():
    from mcp.server.fastmcp import FastMCP
    from x3d_mcp.tools import semantics

    mcp = FastMCP("test")
    semantics.register(mcp)
    # Invoke the underlying function through the tool manager
    import asyncio
    result = asyncio.run(
        mcp.call_tool("node_parents", {"node_type": "Sphere"})
    )
    content = result[0] if not isinstance(result, tuple) else result[0]
    if isinstance(content, list):
        content = content[0]
    payload = json.loads(content.text)
    assert payload["nodeType"] == "Sphere"
    assert any(p["parent"] == "Shape" for p in payload["parents"])


def test_query_ontology_bad_sparql():
    from mcp.server.fastmcp import FastMCP
    from x3d_mcp.tools import semantics

    mcp = FastMCP("test")
    semantics.register(mcp)
    import asyncio
    result = asyncio.run(
        mcp.call_tool("query_ontology", {"sparql": "SELECT WHERE nonsense"})
    )
    content = result[0] if not isinstance(result, tuple) else result[0]
    if isinstance(content, list):
        content = content[0]
    payload = json.loads(content.text)
    assert "error" in payload


# --- Issue #37 #3: untrusted SPARQL must not reach the network -------------

def _listener():
    """A local TCP listener that records whether anything connected."""
    import socket
    import threading

    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    srv.settimeout(0.5)
    hits = []

    def accept():
        try:
            conn, _ = srv.accept()
            hits.append(conn.recv(64))
            conn.close()
        except OSError:
            pass
        finally:
            srv.close()

    thread = threading.Thread(target=accept)
    thread.start()
    return srv.getsockname()[1], hits, thread


@pytest.mark.parametrize("template", [
    "SELECT * WHERE {{ SERVICE <http://127.0.0.1:{port}/sparql> {{ ?s ?p ?o }} }}",
    "SELECT * WHERE {{ ?a ?b ?c . SERVICE SILENT <http://127.0.0.1:{port}/x> {{ ?s ?p ?o }} }}",
    "SELECT * FROM <http://127.0.0.1:{port}/g.ttl> WHERE {{ ?s ?p ?o }}",
    "SELECT * FROM NAMED <http://127.0.0.1:{port}/g.ttl> WHERE {{ GRAPH ?g {{ ?s ?p ?o }} }}",
])
def test_query_rejects_remote_access(onto, template):
    port, hits, thread = _listener()
    with pytest.raises(ValueError, match="not allowed"):
        onto.query(template.format(port=port))
    thread.join()
    assert hits == [], "query made an outbound request"


def test_query_ontology_tool_reports_rejection():
    from mcp.server.fastmcp import FastMCP
    from x3d_mcp.tools.semantics import register

    mcp = FastMCP("t")
    register(mcp)
    fn = mcp._tool_manager.get_tool("query_ontology").fn
    out = json.loads(fn("SELECT * WHERE { SERVICE <http://127.0.0.1:9/x> { ?s ?p ?o } }"))
    assert "not allowed" in out["error"]


def test_plain_queries_still_work(onto):
    rows = onto.query("ASK { x3d:Sphere ?p ?o }")
    assert rows == [{"ask": True}]


def test_unrecognized_node_text_returns_no_parents(onto):
    assert onto.node_parents("not a node!") == []


def test_resource_serves_bundled_ontology():
    import asyncio
    from mcp.server.fastmcp import FastMCP
    from x3d_mcp.tools.semantics import register
    from x3d_mcp.x3d_utils.ontology import ONTOLOGY_PATH

    async def verify():
        server = FastMCP("ontology")
        register(server)
        resources = await server.list_resources()
        resource = next(r for r in resources if str(r.uri) == "x3d://ontology/4.0")
        assert resource.mimeType == "text/turtle"
        (content,) = await server.read_resource(str(resource.uri))
        assert content.content == ONTOLOGY_PATH.read_text(encoding="utf-8")

    asyncio.run(verify())
