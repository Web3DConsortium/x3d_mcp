"""The optional Web3D check must remain independent of native validation."""

import asyncio
import hashlib
import json
import os
import threading

from mcp.server.fastmcp import FastMCP
import pytest

from x3d_mcp.tools import validate_tool
from x3d_mcp.validation import schematron
from x3d_mcp.x3d_utils import xslt


SCENE = '<X3D profile="Interchange" version="4.0"><Scene><Viewpoint/></Scene></X3D>'


def _svrl(findings=""):
    return (
        '<svrl:schematron-output xmlns:svrl="http://purl.oclc.org/dsdl/svrl">'
        '<svrl:active-pattern/><svrl:fired-rule context="X3D"/>'
        '<svrl:fired-rule context="Scene"/>'
        + findings + '</svrl:schematron-output>'
    )


@pytest.fixture
def tool(monkeypatch):
    monkeypatch.setenv("MCP_TRANSPORT", "stdio")
    mcp = FastMCP("test")
    validate_tool.register(mcp)
    run = mcp._tool_manager.get_tool("validate_schematron").fn
    return lambda **arguments: asyncio.run(run(**arguments))


def test_tool_uses_only_pinned_stylesheet(tool, tmp_path, monkeypatch):
    caller = threading.get_ident()

    def fake_transform(xml, *, stylesheet_env, sha256, timeout):
        assert threading.get_ident() != caller
        assert xml == SCENE
        assert stylesheet_env == "X3D_SCHEMATRON_XSLT"
        assert sha256 == schematron.STYLESHEET_SHA256
        assert timeout > 0
        return _svrl()

    path = tmp_path / "scene.x3d"
    path.write_text(SCENE, encoding="utf-8")
    monkeypatch.setattr(schematron, "transform_xml", fake_transform)
    expected = {
        "fired_rules": 2,
        "counts": {"error": 0, "warning": 0, "info": 0},
        "findings": [],
        "omitted": 0,
    }
    assert json.loads(tool(content=SCENE)) == expected
    assert json.loads(tool(path=str(path))) == expected


def test_native_validation_does_not_compile_external_rules(monkeypatch):
    def unexpected(*args, **kwargs):
        pytest.fail("native validation launched the XSLT worker")

    monkeypatch.setattr(schematron, "transform_xml", unexpected)
    mcp = FastMCP("test")
    validate_tool.register(mcp)
    assert "All Clear" in mcp._tool_manager.get_tool("validate_semantic").fn(content=SCENE)


@pytest.mark.parametrize("transport", ["http", "streamable-http"])
def test_http_rejects_schematron_before_any_file_or_engine_access(tool, monkeypatch, transport):
    def unexpected(*args, **kwargs):
        pytest.fail("accessed a file or launched the XSLT worker over HTTP")

    monkeypatch.setenv("MCP_TRANSPORT", transport)
    monkeypatch.setenv("X3D_SCHEMATRON_XSLT", "local.xslt")
    monkeypatch.setattr(xslt.Path, "is_file", unexpected)
    monkeypatch.setattr(xslt.subprocess, "run", unexpected)
    assert "stdio" in json.loads(tool(content=SCENE))["error"]
    assert "disabled" in json.loads(tool(path="example.x3d"))["error"]


def test_setup_errors_are_distinct_from_clear_reports(tool, tmp_path, monkeypatch):
    monkeypatch.delenv(schematron.STYLESHEET_ENV, raising=False)
    assert "error" in json.loads(tool())
    assert "error" in json.loads(tool(content=SCENE, path="also.x3d"))
    assert "X3D_SCHEMATRON_XSLT" in json.loads(tool(content=SCENE))["error"]
    fake = tmp_path / "unapproved.xslt"
    fake.write_bytes(b"<xsl:stylesheet/>")
    monkeypatch.setenv("X3D_SCHEMATRON_XSLT", str(fake))
    assert "SHA-256" in json.loads(tool(content=SCENE))["error"]
    monkeypatch.setattr(schematron, "STYLESHEET_SHA256", hashlib.sha256(fake.read_bytes()).hexdigest())
    monkeypatch.setattr(xslt, "find_spec", lambda _: None)
    assert "xslt extra" in json.loads(tool(content=SCENE))["error"]


@pytest.mark.parametrize("bad", [
    "<malformed",
    "<html/>",
    '<schematron-output xmlns="http://purl.oclc.org/dsdl/svrl"/>',
])
def test_missing_or_incomplete_svrl_is_an_error(tool, monkeypatch, bad):
    monkeypatch.setattr(schematron, "transform_xml", lambda *args, **kwargs: bad)
    assert set(json.loads(tool(content=SCENE))) == {"error"}


def test_both_svrl_event_types_can_carry_diagnostics():
    report = schematron._summarize_svrl(_svrl("""
        <svrl:successful-report role="diagnostic"><svrl:text>version</svrl:text></svrl:successful-report>
        <svrl:failed-assert role="warning"><svrl:text>notice</svrl:text></svrl:failed-assert>
        <svrl:successful-report role="error" location="/X3D/Scene/Shape">
            <svrl:text>Missing <svrl:span>geometry</svrl:span> child.</svrl:text>
        </svrl:successful-report>
        <svrl:failed-assert><svrl:text>missing field</svrl:text></svrl:failed-assert>
        <svrl:successful-report role="awrning"><svrl:text>typo</svrl:text></svrl:successful-report>
    """))
    assert report["counts"] == {"error": 2, "warning": 2, "info": 1}
    assert report["findings"][0] == {
        "level": "error", "role": "error", "kind": "successful-report",
        "location": "/X3D/Scene/Shape", "message": "Missing geometry child.",
    }
    assert report["findings"][-1]["role"] == "diagnostic"


def test_limit_keeps_late_errors_before_advisory_messages():
    findings = '<svrl:successful-report role="info"/>' * 100
    findings += '<svrl:failed-assert role="error"><svrl:text>' + 'a' * 4000
    findings += '</svrl:text></svrl:failed-assert>'
    report = schematron._summarize_svrl(_svrl(findings))
    assert report["counts"] == {"error": 1, "warning": 0, "info": 100}
    assert report["omitted"] == 51
    assert len(report["findings"]) == 50
    assert report["findings"][0]["level"] == "error"
    assert len(report["findings"][0]["message"]) < 1100


@pytest.mark.skipif(not os.getenv(schematron.STYLESHEET_ENV), reason="Web3D Schematron not configured")
def test_web3d_schematron_finds_malformed_texture_address(tool):
    pytest.importorskip("saxonche")
    scene = """<X3D profile="Immersive" version="4.0">
      <Scene><Viewpoint/><Shape>
        <Appearance><ImageTexture url='"https:/example.invalid/a.png"'/></Appearance>
        <Sphere/>
      </Shape></Scene>
    </X3D>"""
    report = json.loads(tool(content=scene))
    assert "error" not in report, report
    assert report["fired_rules"] == 7
    assert report["counts"] == {"error": 0, "warning": 3, "info": 5}
    assert any(
        item["location"] == "/X3D/Scene/Shape/Appearance/ImageTexture"
        and "https:/" in item["message"] and item["level"] == "warning"
        for item in report["findings"]
    )
