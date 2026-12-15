"""X3D Model Documentation, including a local Web3D integration check."""

import asyncio
import os

import pytest
from lxml import etree, html
from mcp.server.fastmcp import FastMCP

from x3d_mcp.tools import documentation

ANIMATION = """<X3D profile="Immersive" version="4.0">
  <head><meta name="title" content="R&amp;D &lt;animation&gt; café"/></head>
  <Scene>
    <TimeSensor DEF="Clock" cycleInterval="10"/>
    <OrientationInterpolator DEF="Spin" key="0 1" keyValue="0 1 0 0 0 1 0 1"/>
    <ROUTE fromNode="Clock" fromField="fraction_changed" toNode="Spin" toField="set_fraction"/>
    <Transform DEF="Earth"><Shape><Sphere/></Shape></Transform>
    <Transform USE="Earth"/>
    <ROUTE fromNode="Spin" fromField="value_changed" toNode="Earth" toField="set_rotation"/>
  </Scene>
</X3D>"""


def _call(**kwargs):
    mcp = FastMCP("documentation-test")
    documentation.register(mcp)
    tool = mcp._tool_manager.get_tool("document_x3d")
    return asyncio.run(tool.fn(**kwargs))


@pytest.mark.parametrize("transport", ["HTTP", "streamable-http"])
def test_documentation_rejects_remote_input_before_reading(monkeypatch, transport):
    monkeypatch.setenv("MCP_TRANSPORT", transport)
    monkeypatch.setattr(documentation, "load_x3d_source", lambda *a: pytest.fail("Unexpected read"))
    with pytest.raises(ValueError, match="disabled over HTTP"):
        _call(path="input.x3d")


def test_documentation_requires_one_source_and_configured_stylesheet(monkeypatch):
    monkeypatch.delenv(documentation.STYLESHEET_ENV, raising=False)
    with pytest.raises(ValueError, match="both"):
        _call(content=ANIMATION, path="scene.x3d")
    with pytest.raises(ValueError, match=documentation.STYLESHEET_ENV):
        _call(content=ANIMATION)


def test_documentation_offline_page_and_settings(monkeypatch, tmp_path):
    path = tmp_path / "model.x3d"
    path.write_text(ANIMATION, encoding="utf-8")

    def transform(content, **kwargs):
        assert content == ANIMATION
        assert kwargs["stylesheet_env"] == "X3D_DOCUMENTATION_XSLT"
        assert kwargs["sha256"] == documentation.STYLESHEET_SHA256
        assert kwargs["parameters"]["produceSVGfigures"] == "false"
        stylesheet = b"""<xsl:stylesheet xmlns:xsl="http://www.w3.org/1999/XSL/Transform">
            <xsl:template match="/"><xsl:result-document href="side.svg"/><article/></xsl:template>
        </xsl:stylesheet>"""
        filtered = etree.fromstring(kwargs["stylesheet_filter"](stylesheet))
        assert filtered.find(".//article") is not None
        assert filtered.find(".//{*}result-document") is None
        return """<html><head><title>R&amp;D &lt;animation&gt; café</title>
            <link rel="icon" href="example.png"/></head><body>
            <a href="#EventGraph">ROUTEs</a><a id="EventGraph"/><a id="EventGraph"/>
            <a href="https://www.web3d.org/" target="_blank">Reference</a>
            <a id="line4"></a><a href="#4">4</a><a href="#"><img src="up.png"/></a>
            <a href="file:///demo">Model</a><img src="texture.jpg"/>Earth</body></html>"""

    monkeypatch.setattr(documentation, "transform_xml", transform)
    page = _call(path=str(path))
    assert "R&amp;D &lt;animation&gt; café" in page
    assert "Earth" in page and "Content-Security-Policy" in page
    root = html.document_fromstring(page)
    assert len(root.xpath("//*[@id='EventGraph']")) == 1
    assert root.xpath("//a/@href") == ["#EventGraph", "https://www.web3d.org/", "#line4", "#"]
    assert root.xpath("//a[@href='#']/text()") == ["Back to top"]
    assert not root.xpath("//img|//link")


@pytest.mark.skipif(not os.getenv(documentation.STYLESHEET_ENV), reason="Web3D XSLT not configured")
def test_web3d_animation_documentation():
    pytest.importorskip("saxonche")
    root = html.document_fromstring(_call(content=ANIMATION))
    assert "R&D <animation> café" in root.findtext("head/title")
    for bookmark in ("EventGraph", "Clock", "Earth", "Spin", "ROUTE_1"):
        assert root.xpath("//*[@id=$id]", id=bookmark)
        assert root.xpath("//a[@href=$href]", href="#" + bookmark)
    assert "fraction_changed" in root.text_content()
    assert root.xpath("//*[@title and contains(@title, 'TimeSensor')]")
    assert not root.xpath("//img|//audio|//script|//iframe")
