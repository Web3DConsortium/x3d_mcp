"""Exercise the README quickstart against a local Streamable HTTP server."""

import asyncio
from contextlib import asynccontextmanager
import json
import os

from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


@asynccontextmanager
async def session(url):
    async with streamable_http_client(url) as (reader, writer, _):
        async with ClientSession(reader, writer) as client:
            await client.initialize()

            async def call(tool, *, expect_error=False, **arguments):
                result = await client.call_tool(tool, arguments)
                assert result.isError == expect_error, result
                return result.content[0].text

            yield call


async def check():
    port = int(os.environ.get("PORT", "8000"))
    url = f"http://127.0.0.1:{port}/mcp"
    async with session(url) as author:
        xml = await author("create_geometry", shape="sphere", size=[1.5],
                           color=[0.9, 0.1, 0.1], encoding="xml")
        assert "Sphere" in xml and "1.5" in xml, xml
        assert json.loads(await author("validate_x3d", content=xml))["valid"]
        assert "viewpoint" in (await author("validate_semantic", content=xml)).lower()
        assert "<html" in (await author("x3dom_page", content=xml)).lower()

        examples = json.loads(await author("search_examples", collection="X3dForWebAuthors",
                                           node="TimeSensor", pattern="animation-chain", limit=1))
        assert examples["total"] > 0 and len(examples["results"]) == 1

        created = await author("create_node", node_type="Transform")
        await author("def_node", node_id=created.split("ID: ")[1], name="PrivateTransform")
        async with session(url) as other:
            assert "PrivateTransform" not in await other("get_scene")
            assert "disabled" in await other("render_image", content=xml)
            assert "disabled" in await other("render_current_scene")
            assert "disabled" in await other("document_x3d", content=xml, expect_error=True)
            qa = json.loads(await other("validate_schematron", content=xml))
            assert "stdio" in qa["error"], qa
            report = json.loads(await other("validate_x3d", path="example.x3d"))
            assert not report["valid"] and "disabled" in report["errors"][0]
        assert "PrivateTransform" in await author("get_scene")
    async with session(url) as fresh:
        assert "PrivateTransform" not in await fresh("get_scene")
    print("HTTP quickstart, session isolation, reconnect and transport restrictions OK")


if __name__ == "__main__":
    asyncio.run(check())
