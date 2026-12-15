"""Exercise each JSON-producing MCP entry point with the actual SDK."""
import asyncio
import json

import pytest
from mcp.server.fastmcp import FastMCP
from lxml import etree

from x3d_mcp.tools import convert, granular, validate_tool, workflow
from x3d_mcp.validation.validate import validate_json, validate_xml


XML = """<X3D version="4.1" profile="Full"><Scene>
<!-- a comment --><Shape><Appearance><PhysicalMaterial>
<ImageTexture containerField="normalTexture" url='&quot;normal.png&quot;'/>
</PhysicalMaterial></Appearance>
<IndexedFaceSet coordIndex="0 1 2 -1" solid="false">
<Coordinate point="0 0 0, 1 0 0, 0 1 0"/>
<TextureCoordinate point="0 0, 1 0, 0 1"/>
<ColorRGBA color="1 0 0 1, 0 1 0 1, 0 0 1 1"/>
</IndexedFaceSet></Shape></Scene></X3D>"""


@pytest.fixture
def call():
    mcp = FastMCP("roundtrip")
    for module in (workflow, granular, convert, validate_tool):
        module.register(mcp)

    def invoke(name, **kwargs):
        response = asyncio.run(mcp.call_tool(name, kwargs))
        content = response[0] if isinstance(response, tuple) else response
        return content[0].text
    return invoke


@pytest.mark.parametrize("name,kwargs", [
    ("create_scene", {"description": 'A "quoted" title & snow ☃'}),
    ("create_geometry", {"shape": "box", "color": [0.2, 0.3, 0.4]}),
    ("compose_scene", {"objects": [{"shape": "sphere", "translation": [1, 2, 3]}]}),
    ("get_scene", {}),
    ("convert_x3d", {"content": XML, "from_encoding": "xml"}),
])
def test_mcp_json(call, name, kwargs):
    if name == "get_scene":
        call("reset_scene")
        call("create_node", node_type="Transform")
    key = "to_encoding" if name == "convert_x3d" else "encoding"
    text = call(name, **kwargs, **{key: "json"})
    root = json.loads(text)["X3D"]
    assert root["@version"] == "4.1"
    assert root["encoding"] == "UTF-8" and "Scene" in root
    result = validate_json(text)
    assert result["valid"], result
    if name == "create_scene":
        assert root["head"]["meta"][0]["@content"] == kwargs["description"]
    if name == "convert_x3d":
        shape = root["Scene"]["-children"][1]["Shape"]
        mat = shape["-appearance"]["Appearance"]["-material"]["PhysicalMaterial"]
        assert mat["-normalTexture"]["ImageTexture"]["@url"] == ["normal.png"]
        mesh = shape["-geometry"]["IndexedFaceSet"]
        assert mesh["@solid"] is False
        assert mesh["@coordIndex"] == [0, 1, 2, -1]
        assert mesh["-texCoord"]["TextureCoordinate"]["@point"] == [0, 0, 1, 0, 0, 1]
        assert len(mesh["-color"]["ColorRGBA"]["@color"]) == 12


def test_empty_xml_has_scene(call):
    assert validate_xml(call("create_scene", description="empty"))["valid"]


def test_conversion_preserves_attributes_comments_and_vectors(call):
    xml = call("convert_x3d", content=XML, from_encoding="xml", to_encoding="xml")
    assert "a comment" in xml and 'containerField="normalTexture"' in xml
    model = convert._parse_xml_to_model(XML)
    out = etree.fromstring(model.XML().encode())
    assert out.find(".//ImageTexture").get("containerField") == "normalTexture"
    assert out.find(".//TextureCoordinate") is not None
    assert out.find(".//ColorRGBA") is not None
    assert "ColorRGBA" in model.VRML()


def test_multiple_children_same_field(call):
    xml = """<X3D version="4.0" profile="Full"><Scene><Shape><Appearance>
    <MultiTexture><ImageTexture url='"a"'/><ImageTexture url='"b"'/></MultiTexture>
    </Appearance><Box/></Shape></Scene></X3D>"""
    model = convert._parse_xml_to_model(xml)
    assert len(etree.fromstring(model.XML().encode()).findall(".//ImageTexture")) == 2
    text = call("convert_x3d", content=xml, from_encoding="xml", to_encoding="json")
    assert validate_json(text)["valid"]
    texture = json.loads(text)["X3D"]["Scene"]["-children"][0]["Shape"]
    textures = texture["-appearance"]["Appearance"]["-texture"]["MultiTexture"]["-texture"]
    assert [node["ImageTexture"]["@url"] for node in textures] == [["a"], ["b"]]


def test_legacy_children_and_prototype_values(call):
    content = """<X3D profile='Full' version='3.3'><Scene>
    <ProtoDeclare name='ColorProto'><ProtoInterface>
    <field type='SFColor' name='tint' accessType='inputOutput' value='1 0 0'/>
    </ProtoInterface><ProtoBody><Group/></ProtoBody></ProtoDeclare>
    <ProtoInstance name='ColorProto'><fieldValue name='tint' value='0 1 0'/></ProtoInstance>
    <LoadSensor><Inline containerField='watchList' url='"a.x3d"'/>
    <Inline containerField='watchList' url='"b.x3d"'/></LoadSensor>
    <WorldInfo><MetadataString name='location' value='"one" "two"'/></WorldInfo>
    </Scene></X3D>"""
    text = call("convert_x3d", content=content, from_encoding="xml", to_encoding="json")
    children = json.loads(text)["X3D"]["Scene"]["-children"]
    assert children[1]["ProtoInstance"]["fieldValue"][0]["@value"] == [0, 1, 0]
    assert len(children[2]["LoadSensor"]["-children"]) == 2
    assert children[3]["WorldInfo"]["-metadata"]["MetadataString"]["@value"] == ["one", "two"]


def test_schema_compatibility_is_explicit_and_rejects_invalid_nodes():
    doc = {"X3D": {"@profile": "Full", "encoding": "UTF-8", "@version": "4.1", "Scene": {}}}
    result = validate_json(json.dumps(doc))
    assert result["valid"] and "4.0" in result["warning"]
    doc["X3D"]["Scene"]["-children"] = [{"Bogus": {}}]
    assert not validate_json(json.dumps(doc))["valid"]
    doc["X3D"].update({"@version": "8.0", "Scene": {}})
    assert not validate_json(json.dumps(doc))["valid"]


def test_json_preserves_escaped_mfstrings():
    from x3d_mcp.x3d_utils.encoding import decode_field
    assert decode_field(r'"a \"b\"" "a\\b" ""', "MFString") == ['a "b"', 'a\\b', '']


def test_navigation_type_compatibility_does_not_change_strict_schema(call):
    content = """<X3D profile="Full" version="4.0"><Scene>
    <NavigationInfo type='"FLY" "ANY"'/></Scene></X3D>"""
    text = call("convert_x3d", content=content, from_encoding="xml", to_encoding="json")
    result = validate_json(text)
    assert result["valid"] and "MFString" in result["warning"]
    assert not validate_json(text, strict=True)["valid"]
    assert not json.loads(call("validate_x3d", content=text, encoding="json",
                               strict_json=True))["valid"]
    assert not validate_json(text.replace('"FLY"', "123"))["valid"]
    assert validate_json(text)["valid"]
