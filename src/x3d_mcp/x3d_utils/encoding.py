"""Shared X3D serialization and typed XML field decoding."""

import json
import re
from functools import lru_cache

from lxml import etree

from .x3duom import get_x3duom


def model_xml(model) -> str:
    """x3d.py omits the required Scene element when there are no children."""
    xml = model.XML()
    if "<Scene" not in xml:
        xml = xml.replace("</X3D>", "  <Scene/>\n</X3D>")
    return xml


@lru_cache(maxsize=512)
def fields_for(tag: str) -> dict[str, str]:
    uom = get_x3duom()
    fields = uom.get_node_fields(tag) or uom.get_statement_fields(tag)
    return {field["name"]: field["type"] for field in fields}


def _boolean(token):
    if token.lower() not in {"true", "false", "1", "0"}:
        raise ValueError(f"Invalid boolean {token!r}")
    return token.lower() in {"true", "1"}


def decode_field(text: str, kind: str, *, flat=False):
    """JSON uses flat numeric arrays. x3d.py groups multi-value tuples."""
    if kind == "MFString":
        # Only backslash and quote are escaped inside X3D's quoted strings.
        values = re.findall(r'"((?:[^"\\]|\\.)*)"', text, flags=re.S)
        if not values:
            return [text] if text.strip() else []
        return [re.sub(r'\\(["\\])', r'\1', value) for value in values]
    spec = get_x3duom().get_field_types().get(kind)
    if not spec or kind in {"SFString", "SFNode", "MFNode"}:
        return text
    tokens = text.replace(",", " ").split()
    if kind.endswith("Bool"):
        values = [_boolean(v) for v in tokens]
    elif kind.endswith(("Int32", "Image")):
        values = [int(v, 16 if v.lower().startswith("0x") else 10) for v in tokens]
    else:
        values = [float(v) for v in tokens]
    if kind.endswith("Image"):
        return values
    width = spec["tupleSize"]
    if len(values) % width or (kind.startswith("SF") and len(values) != width):
        raise ValueError(f"Wrong number of values for {kind}: {len(values)}")
    if kind.startswith("SF"):
        return values[0] if width == 1 else tuple(values)
    if width == 1 or flat:
        return values
    return [tuple(values[i:i + width]) for i in range(0, len(values), width)]


def child_field(parent, child):
    """Return the effective container name, including statement wrappers."""
    fields = fields_for(parent)
    tag = etree.QName(child).localname
    explicit = child.get("containerField")
    if (parent, explicit) in {("LoadSensor", "watchList"), ("Switch", "choice"),
                              ("LOD", "level")}:
        return "children"
    if explicit:
        return explicit
    if fields.get(tag) in ("SFNode", "MFNode"):
        return tag
    if parent in {"Scene", "ProtoBody", "field", "fieldValue"}:
        return "children"
    if tag.startswith("Metadata") and parent != "MetadataSet":
        return "metadata"
    return get_x3duom().get_container_field(tag) or "children"


def _json_element(el, interfaces):
    tag = etree.QName(el).localname
    fields = fields_for(tag)
    obj = {"encoding": "UTF-8"} if tag == "X3D" else {}
    for name, text in el.attrib.items():
        if name.startswith("{") or name == "containerField":
            continue
        # A USE identifies the original prototype. The JSON USE branch
        # excludes the redundant XML prototype name.
        if tag == "ProtoInstance" and el.get("USE") and name == "name":
            continue
        kind = fields.get(name)
        if name == "value" and tag == "field":
            kind = el.get("type")
        elif name == "value" and tag == "fieldValue":
            kind = interfaces.get((el.getparent().get("name"), el.get("name")))
        obj["@" + name] = decode_field(text, kind, flat=True)

    if tag in {"Script", "ShaderPart", "ShaderProgram"}:
        source = (el.text or "") + "".join(c.tail or "" for c in el)
        if source.strip():
            obj["#sourceCode"] = source.strip().splitlines()

    for child in el:
        if child.tag is etree.Comment:
            obj.setdefault("-children", []).append({"#comment": child.text or ""})
            continue
        if not isinstance(child.tag, str):
            continue
        child_tag = etree.QName(child).localname
        slot = child_field(tag, child)
        value = _json_element(child, interfaces)
        # Named statements such as head, meta, IS or field are unwrapped.
        # Scene children (including ROUTEs) carry their node/statement name.
        if slot == child_tag and slot in fields:
            key = slot
        else:
            key = "-" + slot
            value = {child_tag: value}
        if fields.get(slot) == "MFNode" or slot == "children":
            obj.setdefault(key, []).append(value)
        elif key in obj:
            raise ValueError(f"Multiple values for {tag}.{slot}")
        else:
            obj[key] = value
    return obj


def xml_to_json(xml: str) -> str:
    """Encode an X3D document without using x3d.py's string concatenation."""
    root = etree.fromstring(xml.encode(), etree.XMLParser(resolve_entities=False))
    if etree.QName(root).localname != "X3D":
        raise ValueError("Expected an X3D document")
    interfaces = {}
    for proto in root.iter("ProtoDeclare", "ExternProtoDeclare"):
        for field in proto.xpath("./ProtoInterface/field | ./field"):
            interfaces[proto.get("name"), field.get("name")] = field.get("type")
    return json.dumps({"X3D": _json_element(root, interfaces)},
                      ensure_ascii=False, allow_nan=False, indent=2)
