"""X3D encoding conversion tools.

Converts X3D content between XML, JSON, and ClassicVRML encodings
using X3DUOM field types and x3d.py's ClassicVRML serializer.
"""

from lxml import etree
import x3d.x3d as x3d_mod
from x3d.x3d import X3D, Scene, head, meta
from mcp.server.fastmcp import FastMCP

from x3d_mcp.x3d_utils.encoding import child_field, decode_field, fields_for, xml_to_json


def _parse_xml_to_model(xml_string: str) -> X3D:
    """Parse X3D XML and rebuild as x3d.py model."""
    root = etree.fromstring(xml_string.encode("utf-8"))
    profile = root.get("profile", "Interchange")
    version = root.get("version", "4.1")

    head_node = None
    head_el = root.find("{*}head")
    if head_el is not None:
        metas = []
        for m in head_el.findall("{*}meta"):
            metas.append(meta(name=m.get("name", ""), content=m.get("content", "")))
        if metas:
            head_node = head(children=metas)

    scene_el = root.find("{*}Scene")
    if scene_el is None:
        raise ValueError("Missing Scene element")
    children = _parse_children(scene_el)

    return X3D(
        profile=profile,
        version=version,
        head=head_node,
        Scene=Scene(children=children),
    )


def _parse_children(parent_el: etree._Element) -> list:
    """Recursively parse XML elements into x3d.py node objects."""
    children = []
    for el in parent_el:
        if not isinstance(el.tag, str):
            continue
        tag = etree.QName(el).localname
        cls = getattr(x3d_mod, tag, None)
        fields = fields_for(tag)
        if cls is None or not fields:
            raise ValueError(f"Unsupported X3D element: {tag}")
        kwargs = {}
        for name, value in el.attrib.items():
            if name == "containerField" or name.startswith("{"):
                continue
            key = name + "_" if name in ("class", "id", "style") else name
            kwargs[key] = decode_field(value, fields.get(name))
        for child, node in zip((c for c in el if isinstance(c.tag, str)),
                                _parse_children(el), strict=True):
            slot = child_field(tag, child)
            if fields.get(slot) == "MFNode":
                kwargs.setdefault(slot, []).append(node)
            elif fields.get(slot) == "SFNode" and slot not in kwargs:
                kwargs[slot] = node
            else:
                raise ValueError(f"Invalid or duplicate container {tag}.{slot}")
        children.append(cls(**kwargs))
    return children


def register(mcp: FastMCP):

    @mcp.tool()
    def convert_x3d(content: str, from_encoding: str,
                    to_encoding: str) -> str:
        """Convert X3D content between encodings.

        Args:
            content: The X3D content string.
            from_encoding: Source encoding - "xml".
            to_encoding: Target encoding - "xml", "json", or "vrml".
        """
        if from_encoding != "xml":
            return f"Parsing from '{from_encoding}' is not yet supported. Use 'xml' as source."

        if to_encoding == "xml":
            etree.fromstring(content.encode())
            return content
        elif to_encoding == "json":
            return xml_to_json(content)
        elif to_encoding == "vrml":
            return _parse_xml_to_model(content).VRML()
        else:
            return f"Unknown target encoding: {to_encoding}"
