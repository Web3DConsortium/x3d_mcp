"""The local worker receives only pinned bytes and normalized X3D."""

import hashlib
import subprocess

import pytest
from lxml import etree

from x3d_mcp.x3d_utils import xslt

SCENE = '<X3D profile="Interchange" version="4.0"><Scene/></X3D>'
CONFIG = "X3D_TEST_STYLESHEET"


@pytest.fixture
def sheet(tmp_path, monkeypatch):
    path = tmp_path / "demo.xslt"
    path.write_bytes(b"trusted bytes")
    monkeypatch.setenv(CONFIG, str(path))
    return path


def _transform(content=SCENE, stylesheet=b"trusted bytes", **kwargs):
    return xslt.transform_xml(content, stylesheet_env=CONFIG,
                              sha256=hashlib.sha256(stylesheet).hexdigest(), **kwargs)


@pytest.mark.parametrize("transport", ["http", "streamable-http"])
def test_rejects_remote_calls_before_xml_or_configuration(monkeypatch, transport):
    monkeypatch.setenv("MCP_TRANSPORT", transport)
    with pytest.raises(xslt.XsltError, match="local stdio"):
        _transform(content="invalid")


@pytest.mark.parametrize("content", [
    "<X3D>", "<Scene/>", "<X3D/>",
    '<!DOCTYPE X3D [<!ENTITY caption "Example">]><X3D><Scene>&caption;</Scene></X3D>',
])
def test_rejects_bad_or_entity_based_documents(content):
    with pytest.raises(xslt.XsltError, match="Invalid X3D|X3D root|Entity declarations"):
        _transform(content)


def test_missing_configuration_and_wrong_digest_do_not_start_worker(monkeypatch, sheet):
    monkeypatch.setattr(subprocess, "run", lambda *a, **kw: pytest.fail("Unexpected worker"))
    with pytest.raises(xslt.XsltError, match="SHA-256"):
        _transform(stylesheet=b"different bytes", stylesheet_filter=lambda _: pytest.fail())
    sheet.unlink()
    with pytest.raises(xslt.XsltError, match=CONFIG):
        _transform()
    monkeypatch.delenv(CONFIG)
    with pytest.raises(xslt.XsltError, match=CONFIG):
        _transform()


def test_missing_optional_dependency(monkeypatch, sheet):
    monkeypatch.setattr(xslt, "find_spec", lambda _: None)
    with pytest.raises(xslt.XsltError, match="xslt extra"):
        _transform()


def test_passes_verified_bytes_only_and_strips_external_doctype(sheet, monkeypatch):
    monkeypatch.setattr(xslt, "find_spec", lambda _: True)

    def replace_file(verified):
        sheet.write_bytes(b"changed after digest check")
        return verified

    def worker(argv, *, input, capture_output, timeout, check):
        size = int(argv[-2])
        assert input[:size] == b"trusted bytes"
        assert b"DOCTYPE" not in input and b"x3d.dtd" not in input
        assert etree.fromstring(input[size:]).find("Scene") is not None
        return subprocess.CompletedProcess(argv, 0, stdout=b"result")

    monkeypatch.setattr(subprocess, "run", worker)
    scene = '<!DOCTYPE X3D SYSTEM "x3d.dtd">' + SCENE
    assert _transform(scene, stylesheet_filter=replace_file) == "result"


def test_worker_timeout_releases_lock_and_crash_is_reported(monkeypatch, sheet):
    monkeypatch.setattr(xslt, "find_spec", lambda _: True)

    def stall(argv, **kwargs):
        raise subprocess.TimeoutExpired(argv, kwargs["timeout"])

    monkeypatch.setattr(subprocess, "run", stall)
    with pytest.raises(xslt.XsltError, match="exceeded 7 seconds"):
        _transform(timeout=7)
    monkeypatch.setattr(subprocess, "run", lambda argv, **kw: subprocess.CompletedProcess(argv, 1))
    with pytest.raises(xslt.XsltError, match="failed to produce"):
        _transform()


def test_offline_saxon_worker_denies_secondary_file_access(sheet, tmp_path):
    pytest.importorskip("saxonche")
    secondary = tmp_path / "another.xml"
    secondary.write_text("<Example/>", encoding="utf-8")
    data = f"""<xsl:stylesheet xmlns:xsl="http://www.w3.org/1999/XSL/Transform" version="2.0">
      <xsl:param name="label"/>
      <xsl:template match="/">
        <report label="{{$label}}" node="{{name(/*)}}" available="{{doc-available('{secondary.as_uri()}')}}"/>
      </xsl:template>
    </xsl:stylesheet>""".encode()
    sheet.write_bytes(data)
    result = _transform(stylesheet=data, parameters={"label": "X3D & XML"})
    assert etree.fromstring(result.encode()).attrib == {
        "label": "X3D & XML", "node": "X3D", "available": "false"
    }
