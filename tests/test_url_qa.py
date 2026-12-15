"""URL fallback and portability checks require no network resolution."""

from lxml import etree
import pytest

from evaluation.ablation_matrix import DOC, level3, level4
from x3d_mcp.validation.semantic import _check_url_portability, validate_semantic


def _findings(links):
    inline = etree.Element("Inline", url=links)
    return {d.check: d.level for d in _check_url_portability(inline)}


@pytest.mark.parametrize("bad", [
    "http:/example.invalid/a.x3d", "HtTpS:example.invalid", "https:///a", "http://"
])
def test_malformed_member_not_masked_by_valid_fallback(bad):
    links = f'"{bad}" "https://example.invalid/b.x3d"'
    assert _findings(links) == {"url-malformed-http": "warning"}


def test_native_check_covers_gap_in_schema():
    xml = DOC.format(body="""<Inline url='"https:/example.invalid/a.x3d"'/>""")
    assert not level3(xml)
    assert level4(xml)
    assert "url-malformed-http" in validate_semantic(xml)


def test_hints_do_not_reject_intentional_online_first_fallbacks():
    assert _findings('"https://example.invalid/a" "a"') == {"url-relative-first": "info"}
    assert _findings('"http://example.invalid/a" "https://example.invalid/a"') == {
        "url-https-first": "info"
    }
    assert _findings('"http://example.invalid/a" "https://example.invalid/b"') == {}
    assert _findings('"a" "https://example.invalid/a" "http://example.invalid/a"') == {}


@pytest.mark.parametrize("links", [
    '"foo.x3d" "https://example.invalid/foo.x3d" "foo.wrl" "https://example.invalid/foo.wrl"',
    '"https://example.invalid/a" "http://example.invalid/a" "https://example.invalid/a"',
    '"local/brick.png" "https://example.invalid/brick.png"',
    '"https://example.invalid/a" "#View" "//cdn.example.invalid/a"',
    '"data:text/plain,http:/none"',
    '"ecmascript:function event() { return \\"http:/test\\" }"',
    '"mailto:someone@example.invalid"',
    '""',
])
def test_non_web_schemes_and_embedded_text(links):
    assert _findings(links) == {}


def test_file_urls_emit_one_warning_per_field_and_do_not_echo_private_paths():
    report = validate_semantic(DOC.format(body="""
        <Background DEF="Sky" frontUrl='"file:///private/one.png" "FILE:/private/two.png"'/>
    """))
    assert report.count("url-local-file") == 1
    assert "Sky" in report and "frontUrl" in report
    assert "/private" not in report


def test_url_fields_use_uom_and_skip_use_nodes():
    root = etree.fromstring(b"""<Scene xmlns="urn:example">
        <Inline USE="One" url='"file:/unused"'/>
        <ExternProtoDeclare name="Agent" url='"file:/agent.x3d"'/>
        <GeoLOD child1Url='"https:/example.invalid/file.x3d"'/>
        <WorldInfo url='"file:/unknown"'/>
        <MetadataString value='"file:/text"'/>
        <!-- Ignore non-elements -->
    </Scene>""")
    assert [(d.node_tag, d.check) for d in _check_url_portability(root)] == [
        ("ExternProtoDeclare", "url-local-file"), ("GeoLOD", "url-malformed-http")
    ]
