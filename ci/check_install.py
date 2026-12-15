"""Run outside the checkout after installing the wheel in a clean environment."""

import asyncio
from importlib.metadata import distribution
import json
from pathlib import Path
import shutil
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


def check_namespace():
    files = distribution("x3d-mcp").files
    assert files
    modules = [str(f) for f in files if f.suffix == ".py"]
    assert "x3d_mcp/server.py" in modules, modules
    assert all(path.startswith("x3d_mcp/") for path in modules), modules
    assert shutil.which("x3d-mcp"), "Missing x3d-mcp executable"


async def exercise(command, args):
    server = StdioServerParameters(command=command, args=args)
    async with stdio_client(server) as streams, ClientSession(*streams) as client:
        await client.initialize()
        names = {t.name for t in (await client.list_tools()).tools}
        assert {"validate_x3d", "create_geometry", "node_parents", "document_x3d",
                "query_scene_semantics", "validate_schematron", "search_examples"} <= names

        async def invoke(tool, **arguments):
            result = await client.call_tool(tool, arguments)
            assert not result.isError, result
            return result.content[0].text

        for encoding in ("xml", "json"):
            scene = await invoke("create_geometry", shape="box", encoding=encoding)
            report = await invoke("validate_x3d", content=scene, encoding=encoding)
            assert json.loads(report)["valid"], report
        assert json.loads(await invoke("node_parents", node_type="Sphere"))["parents"]
        resources = (await client.list_resources()).resources
        summary = next(r for r in resources if str(r.uri) == "x3d://examples/index")
        archive = json.loads((await client.read_resource(summary.uri)).contents[0].text)
        assert archive["record_count"] >= archive["catalogued_count"] > 0
        matches = json.loads(await invoke("search_examples", query="Chapter01TechnicalOverview/HelloWorld",
                                          collection="X3dForWebAuthors", encoding="turtle",
                                          catalogued=True))
        scene = await client.read_resource(matches["results"][0]["uri"])
        record = json.loads(scene.contents[0].text)
        assert record["id"] == matches["results"][0]["id"]
        assert record["encodings"]["turtle"].endswith("/HelloWorld.ttl")
        for version in ("4.0", "4.1"):
            ontology = next(r for r in resources if str(r.uri) == f"x3d://ontology/{version}")
            assert ontology.mimeType == "text/turtle"
            data = await client.read_resource(ontology.uri)
            assert f"X3dOntology{version}" in data.contents[0].text
            scene_query = await invoke(
                "query_scene_semantics", ontology_version=version,
                scene_ttl=f"<urn:test> a <https://www.web3d.org/specifications/X3dOntology{version}#Sphere> .",
                sparql="ASK { <urn:test> a x3do:Sphere }",
            )
            assert json.loads(scene_query)["rows"] == [{"ask": True}], scene_query
        print(f"{Path(command).name} {' '.join(args)}: {len(names)} tools, XML, JSON, SPARQL, Turtle and Example Archives OK")


if __name__ == "__main__":
    check_namespace()
    asyncio.run(exercise("x3d-mcp", []))
    asyncio.run(exercise(sys.executable, ["-m", "x3d_mcp"]))
