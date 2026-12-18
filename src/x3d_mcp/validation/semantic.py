"""Semantic validation for X3D scenes beyond XSD schema checks.

Detects common authoring issues that XSD cannot catch: missing geometry,
unused DEFs, broken ROUTE references, empty groups, duplicate DEF names,
and missing viewpoints.

Adapted from semantic_check.py in https://github.com/niknarra/x3d-mcp by
Nikhil Narra and Nicholas Polys (Virginia Tech / Web3D Consortium).
"""

import re
from dataclasses import dataclass
from lxml import etree

from x3d_mcp.x3d_utils.encoding import decode_field, fields_for
from x3d_mcp.x3d_utils.x3duom import get_x3duom


_GROUPING_NODES = {
    "Transform", "Group", "Switch", "Collision", "LOD", "Anchor",
    "Billboard", "StaticGroup", "CADAssembly", "CADLayer", "CADPart",
    "GeoLOD", "EspduTransform", "ReceiverPdu", "SignalPdu",
    "TransmitterPdu", "HAnimJoint", "HAnimSegment", "HAnimSite",
    "LayoutGroup", "ScreenGroup", "Viewport",
}

_GEOMETRY_NODES: set[str] | None = None


def _get_geometry_nodes() -> set[str]:
    """Return the set of concrete node names that can serve as geometry in a Shape.

    Walks X3DUOM inheritance to find every node ultimately based on
    X3DGeometryNode, then unions a hardcoded core set for safety.
    """
    global _GEOMETRY_NODES
    if _GEOMETRY_NODES is not None:
        return _GEOMETRY_NODES

    uom = get_x3duom()
    nodes = uom.get_concrete_nodes()
    abstracts = uom.get_abstract_types()

    geometry_types: set[str] = set()
    for name, info in nodes.items():
        if _inherits_from(info, "X3DGeometryNode", nodes, abstracts):
            geometry_types.add(name)

    geometry_types.update({
        "Box", "Sphere", "Cylinder", "Cone", "Text",
        "IndexedFaceSet", "IndexedLineSet", "IndexedTriangleSet",
        "PointSet", "LineSet", "TriangleSet",
        "ElevationGrid", "Extrusion",
    })

    _GEOMETRY_NODES = geometry_types
    return _GEOMETRY_NODES


def _inherits_from(info: dict, target: str, nodes: dict, abstracts: dict,
                   visited: set | None = None) -> bool:
    """Walk the baseType chain to determine if a node inherits from target."""
    if visited is None:
        visited = set()
    base = info.get("baseType")
    if not base or base in visited:
        return False
    visited.add(base)
    if base == target:
        return True
    parent = abstracts.get(base) or nodes.get(base)
    if parent is None:
        return False
    return _inherits_from(parent, target, nodes, abstracts, visited)


@dataclass
class Diagnostic:
    level: str
    check: str
    message: str
    node_tag: str = ""
    def_name: str = ""


def _local_tag(el: etree._Element) -> str:
    """Strip XML namespace prefix from an element tag.

    Returns an empty string for non-element nodes (Comment,
    ProcessingInstruction, Entity) whose `el.tag` is a Cython
    callable rather than a string.
    """
    tag = el.tag
    if not isinstance(tag, str):
        return ""
    if tag.startswith("{"):
        return tag.split("}", 1)[1]
    return tag


def _check_duplicate_defs(scene: etree._Element) -> list[Diagnostic]:
    diagnostics: list[Diagnostic] = []
    seen: dict[str, str] = {}
    for el in scene.iter():
        def_name = el.get("DEF")
        if not def_name:
            continue
        tag = _local_tag(el)
        if def_name in seen:
            diagnostics.append(Diagnostic(
                level="error",
                check="duplicate-def",
                message=f"Duplicate DEF name '{def_name}': first used on {seen[def_name]}, "
                        f"also used on {tag}. DEF names must be unique within a scene.",
                node_tag=tag,
                def_name=def_name,
            ))
        else:
            seen[def_name] = tag
    return diagnostics


def _check_def_use_consistency(scene: etree._Element) -> list[Diagnostic]:
    diagnostics: list[Diagnostic] = []
    defs: dict[str, str] = {}
    uses: set[str] = set()
    for el in scene.iter():
        tag = _local_tag(el)
        def_name = el.get("DEF")
        if def_name and def_name not in defs:
            defs[def_name] = tag
        use_name = el.get("USE")
        if use_name:
            uses.add(use_name)

    for use_name in sorted(uses):
        if use_name not in defs:
            available = ", ".join(sorted(defs.keys())) or "(none)"
            diagnostics.append(Diagnostic(
                level="error",
                check="use-undefined-def",
                message=f"USE='{use_name}' references a DEF that does not exist in this scene. "
                        f"Available DEF names: {available}.",
                def_name=use_name,
            ))

    for def_name in sorted(set(defs.keys()) - uses):
        diagnostics.append(Diagnostic(
            level="info",
            check="unused-def",
            message=f"DEF='{def_name}' ({defs[def_name]}) is defined but never USE'd. "
                    f"This is fine if you reference it via ROUTE or externally.",
            node_tag=defs[def_name],
            def_name=def_name,
        ))

    return diagnostics


def _check_shape_completeness(scene: etree._Element) -> list[Diagnostic]:
    diagnostics: list[Diagnostic] = []
    geometry_nodes = _get_geometry_nodes()
    for shape in scene.iter("Shape"):
        def_name = shape.get("DEF", "")
        child_tags = {_local_tag(child) for child in shape}
        has_geometry = bool(child_tags & geometry_nodes)
        has_appearance = "Appearance" in child_tags
        label = f" (DEF={def_name!r})" if def_name else ""
        if not has_geometry:
            diagnostics.append(Diagnostic(
                level="warning",
                check="shape-no-geometry",
                message=f"Shape{label} has no geometry child. "
                        f"Add a geometry node like Box, Sphere, or IndexedFaceSet.",
                node_tag="Shape",
                def_name=def_name,
            ))
        if not has_appearance:
            diagnostics.append(Diagnostic(
                level="info",
                check="shape-no-appearance",
                message=f"Shape{label} has no Appearance. "
                        f"The shape will render with a default white material.",
                node_tag="Shape",
                def_name=def_name,
            ))
    return diagnostics


# HAnim grouping nodes are meaningful even when childless: an HAnimJoint
# defines an articulation center, and HAnimSegment/HAnimSite mark named body
# locations -- LOA-3/LOA-4 skeletons legitimately have many empty leaf joints.
_EMPTY_GROUP_EXEMPT = {"HAnimJoint", "HAnimSegment", "HAnimSite"}


def _check_empty_groups(scene: etree._Element) -> list[Diagnostic]:
    diagnostics: list[Diagnostic] = []
    for tag in _GROUPING_NODES:
        if tag in _EMPTY_GROUP_EXEMPT:
            continue
        for el in scene.iter(tag):
            if len(el) == 0:
                if el.get("USE"):
                    # A USE reference reuses the DEF'd node wholesale; it is
                    # intentionally childless and not an empty group.
                    continue
                def_name = el.get("DEF", "")
                label = f" (DEF={def_name!r})" if def_name else ""
                diagnostics.append(Diagnostic(
                    level="warning",
                    check="empty-group",
                    message=f"{tag}{label} has no children. "
                            f"Empty grouping nodes have no effect.",
                    node_tag=tag,
                    def_name=def_name,
                ))
    return diagnostics


def _resolve_route_field(fields: dict, field_name: str, direction: str) -> dict | None:
    """Look up a ROUTE field, honoring X3D event-model aliases.

    Every inputOutput field X implicitly provides an inputOnly set_X and an
    outputOnly X_changed (ISO 19775-1 clause 4.4.2.2), so ROUTEs may name
    either form. direction is "in" for toField, "out" for fromField.
    """
    info = fields.get(field_name)
    if info is not None:
        return info
    if direction == "in" and field_name.startswith("set_"):
        base = fields.get(field_name[len("set_"):])
        if base is not None and base.get("accessType") == "inputOutput":
            return base
    if direction == "out" and field_name.endswith("_changed"):
        base = fields.get(field_name[: -len("_changed")])
        if base is not None and base.get("accessType") == "inputOutput":
            return base
    return None


def _declared_fields(el: etree._Element) -> dict:
    """Read field declarations shared by Script, ProtoInterface and ExternProtoDeclare."""
    return {f.get("name"): {"name": f.get("name"), "type": f.get("type", ""),
                            "accessType": f.get("accessType", "")}
            for f in el if _local_tag(f) == "field" and f.get("name")}


def _proto_scope(el: etree._Element):
    """The nearest enclosing ProtoBody of `el`, or None at scene scope."""
    return next((a for a in el.iterancestors() if _local_tag(a) == "ProtoBody"), None)


def _route_contexts(scene: etree._Element):
    """Yield ROUTEs with prior DEFs from their own scope (ISO 19775-1 4.4.8.2).

    Prototype *types* can be inherited from outer scopes. Bind them when an
    instance occurs, after the declaration closes, so a later local declaration
    cannot change an earlier instance's interface (4.4.4.4).
    """
    declarations: dict[str, dict] = {}
    definitions: dict = {}
    for event, el in etree.iterwalk(scene, events=("start", "end")):
        tag = _local_tag(el)
        if event == "end":
            if tag in ("ProtoDeclare", "ExternProtoDeclare") and el.get("name"):
                declarations.setdefault(el.get("name"), {})[_proto_scope(el)] = el
        elif tag == "ROUTE":
            yield el, definitions.get(_proto_scope(el), {})
        elif el.get("DEF"):
            name = el.get("name") if tag == "ProtoInstance" else tag
            candidates = declarations.get(name, {})
            declaration = candidates.get(None)
            if candidates:
                for parent in el.iterancestors():
                    if parent in candidates:
                        declaration = candidates[parent]
                        break
            definitions.setdefault(_proto_scope(el), {})[el.get("DEF")] = (el, tag, declaration)


def _endpoint_fields(el, tag, declaration, nodes, diagnostics) -> dict | None:
    """Resolve an endpoint, distinguishing an unknown prototype from an opaque extern."""
    if tag == "ProtoInstance" and declaration is None:
        diagnostics.append(Diagnostic(
            level="error", check="route-undefined-prototype",
            message=f"ProtoInstance DEF='{el.get('DEF')}' names '{el.get('name', '')}' "
                    "without a preceding prototype declaration in scope.",
        ))
        return None

    interface = {}
    if declaration is not None:
        if _local_tag(declaration) == "ExternProtoDeclare":
            interface = _declared_fields(declaration)
            if not interface:
                return None  # no local interface, never fetch the external file
        else:
            for child in declaration:
                if _local_tag(child) == "ProtoInterface":
                    interface = _declared_fields(child)
                    break
        if tag == "ProtoInstance":
            return interface

    fields = {f["name"]: f for f in nodes.get(tag, {}).get("fields", [])}
    if tag == "Script":
        fields.update(_declared_fields(el))
    # Retain support for instances written using their prototype name as a tag.
    return {**interface, **fields} if interface else fields


def _check_route_validity(scene: etree._Element) -> list[Diagnostic]:
    if next(scene.iter("{*}ROUTE"), None) is None:
        return []
    diagnostics: list[Diagnostic] = []
    nodes = get_x3duom().get_concrete_nodes()
    resolved: dict = {}

    def fields_for_endpoint(el, tag, declaration):
        if el not in resolved:
            resolved[el] = _endpoint_fields(el, tag, declaration, nodes, diagnostics)
        return resolved[el]

    for route, def_map in _route_contexts(scene):
        from_node = route.get("fromNode", "")
        from_field = route.get("fromField", "")
        to_node = route.get("toNode", "")
        to_field = route.get("toField", "")

        if from_node not in def_map:
            available = ", ".join(sorted(def_map.keys())) or "(none)"
            diagnostics.append(Diagnostic(
                level="error",
                check="route-missing-from-node",
                message=f"ROUTE fromNode='{from_node}' not found. "
                        f"Available DEFs: {available}.",
            ))
            continue

        if to_node not in def_map:
            available = ", ".join(sorted(def_map.keys())) or "(none)"
            diagnostics.append(Diagnostic(
                level="error",
                check="route-missing-to-node",
                message=f"ROUTE toNode='{to_node}' not found. "
                        f"Available DEFs: {available}.",
            ))
            continue

        from_type, to_type = def_map[from_node][1], def_map[to_node][1]
        from_fields = fields_for_endpoint(*def_map[from_node])
        to_fields = fields_for_endpoint(*def_map[to_node])
        # An endpoint whose prototype interface is unresolvable (None) is skipped,
        # never guessed; the other, known endpoint is still checked. Only the
        # field-type comparison needs both sides.
        from_field_info = to_field_info = None
        if from_fields is not None:
            from_field_info = _resolve_route_field(from_fields, from_field, "out")
            if from_field_info is None:
                diagnostics.append(Diagnostic(
                    level="error",
                    check="route-invalid-from-field",
                    message=f"ROUTE fromField='{from_field}' does not exist on {from_type} "
                            f"(DEF='{from_node}').",
                ))
                continue

        if to_fields is not None:
            to_field_info = _resolve_route_field(to_fields, to_field, "in")
            if to_field_info is None:
                diagnostics.append(Diagnostic(
                    level="error",
                    check="route-invalid-to-field",
                    message=f"ROUTE toField='{to_field}' does not exist on {to_type} "
                            f"(DEF='{to_node}').",
                ))
                continue

        if from_field_info is not None:
            from_access = from_field_info.get("accessType", "")
            if from_access not in ("outputOnly", "inputOutput"):
                diagnostics.append(Diagnostic(
                    level="error",
                    check="route-wrong-access-type",
                    message=f"ROUTE fromField='{from_field}' on {from_type} has "
                            f"accessType='{from_access}' -- must be 'outputOnly' or "
                            f"'inputOutput' to be a ROUTE source.",
                ))

        if to_field_info is not None:
            to_access = to_field_info.get("accessType", "")
            if to_access not in ("inputOnly", "inputOutput"):
                diagnostics.append(Diagnostic(
                    level="error",
                    check="route-wrong-access-type",
                    message=f"ROUTE toField='{to_field}' on {to_type} has "
                            f"accessType='{to_access}' -- must be 'inputOnly' or "
                            f"'inputOutput' to be a ROUTE destination.",
                ))

        if from_field_info is None or to_field_info is None:
            continue
        from_type_name = from_field_info.get("type", "")
        to_type_name = to_field_info.get("type", "")
        if from_type_name and to_type_name and from_type_name != to_type_name:
            diagnostics.append(Diagnostic(
                level="error",
                check="route-type-mismatch",
                message=f"ROUTE type mismatch: {from_node}.{from_field} is {from_type_name} "
                        f"but {to_node}.{to_field} is {to_type_name}. "
                        f"ROUTE requires matching field types.",
            ))

    return diagnostics


_NODE_FIELD_TYPES = {"SFNode", "MFNode"}


def _type_ancestry(typename: str, nodes: dict, abstracts: dict) -> set[str]:
    """Return {typename} plus every abstract base it inherits from."""
    chain = set()
    pending = [typename]
    while pending:
        name = pending.pop()
        if name in chain:
            continue
        chain.add(name)
        info = nodes.get(name) or abstracts.get(name) or {}
        if info.get("baseType"):
            pending.append(info["baseType"])
        pending.extend(info.get("additionalBases", []))
    return chain


def _node_field_map(typename: str, nodes: dict) -> dict:
    return {f["name"]: f for f in nodes.get(typename, {}).get("fields", [])}


def _field_accepts(field: dict, ancestry: set[str]) -> bool:
    """True if a parent field can hold a node whose type ancestry is given."""
    if field.get("type") not in _NODE_FIELD_TYPES:
        return False
    acc = field.get("acceptableNodeTypes")
    if not acc:
        return True                      # unspecified -> be lenient
    # acceptableNodeTypes is '|'-separated (some sources space-separate); accept both.
    return bool(ancestry & set(re.split(r"[|\s]+", acc.strip())))


def _check_containerfield(scene: etree._Element) -> list[Diagnostic]:
    """Verify every child node's containerField names a parent field that accepts it.

    The single most common silent failure: a node's *default* containerField does
    not fit the parent it's placed under, so a conforming viewer files it in the
    wrong field (or drops it). Examples this catches: an ImageTexture (default
    'texture') inside a PhysicalMaterial (needs baseTexture/normalTexture/...), or
    an HAnimJoint (default 'children') used as an HAnimHumanoid skeleton root
    (needs 'skeleton'). X3D requires an explicit containerField in these cases.
    """
    diagnostics: list[Diagnostic] = []
    uom = get_x3duom()
    nodes = uom.get_concrete_nodes()
    abstracts = uom.get_abstract_types()

    for parent in scene.iter():
        ptag = _local_tag(parent)
        if ptag not in nodes:
            continue
        pfields = _node_field_map(ptag, nodes)
        for child in parent:
            ctag = _local_tag(child)
            if ctag not in nodes:        # skip ROUTE/field/IS/meta/comments
                continue
            cf = child.get("containerField") or nodes[ctag]["containerField"]
            if not cf:
                continue
            anc = _type_ancestry(ctag, nodes, abstracts)
            explicit = child.get("containerField") is not None
            candidates = [n for n, f in pfields.items() if _field_accepts(f, anc)]
            suggest = ""
            if candidates:
                head = f"containerField='{candidates[0]}'"
                more = f" (or {', '.join(candidates[1:])})" if len(candidates) > 1 else ""
                suggest = f" Use {head}{more} to place a {ctag} here."
            field = pfields.get(cf)
            hint = "" if explicit else (
                f" {ctag}'s default containerField is '{cf}', which does not fit a {ptag} "
                f"-- an explicit containerField is required here.")
            if field is None:
                diagnostics.append(Diagnostic(
                    level="error", check="containerfield-unknown",
                    message=f"{ctag} containerField='{cf}' but {ptag} has no field "
                            f"named '{cf}'.{hint}{suggest}",
                    node_tag=ctag, def_name=child.get("DEF", "")))
            elif field.get("type") not in _NODE_FIELD_TYPES:
                diagnostics.append(Diagnostic(
                    level="error", check="containerfield-not-node",
                    message=f"{ctag} containerField='{cf}' targets {ptag}.{cf}, which is a "
                            f"{field.get('type')} value field, not a node container.{suggest}",
                    node_tag=ctag, def_name=child.get("DEF", "")))
            elif not _field_accepts(field, anc):
                acc = field.get("acceptableNodeTypes", "")
                alt = [c for c in candidates if c != cf]
                s2 = (f" Use containerField='{alt[0]}'." if alt else "")
                diagnostics.append(Diagnostic(
                    level="error", check="containerfield-type-mismatch",
                    message=f"{ptag}.{cf} does not accept a {ctag} (accepts: {acc}).{s2}",
                    node_tag=ctag, def_name=child.get("DEF", "")))
    return diagnostics


def _check_use_before_def(scene: etree._Element) -> list[Diagnostic]:
    """A USE must reference a DEF that PRECEDES it in document order (ISO 19775-1).

    The existing DEF/USE check confirms the DEF exists somewhere; this catches the
    distinct failure where the DEF is authored *after* the USE -- valid-looking but
    unresolvable in a single-pass reader.
    """
    diagnostics: list[Diagnostic] = []
    all_defs = {el.get("DEF") for el in scene.iter() if el.get("DEF")}
    seen: set[str] = set()
    for el in scene.iter():
        use_name = el.get("USE")
        if use_name and use_name not in seen and use_name in all_defs:
            diagnostics.append(Diagnostic(
                level="error", check="use-before-def",
                message=f"USE='{use_name}' ({_local_tag(el)}) appears before its DEF in "
                        f"document order. A USE must follow the DEF it references.",
                node_tag=_local_tag(el), def_name=use_name))
        def_name = el.get("DEF")
        if def_name:
            seen.add(def_name)
    return diagnostics


# Floats per key for each interpolator's keyValue (None = a variable multiple of
# the base tuple, e.g. CoordinateInterpolator stores numCoords*3 per key).
_INTERP_ARITY = {
    "ScalarInterpolator": 1, "SplineScalarInterpolator": 1,
    "PositionInterpolator2D": 2, "SplinePositionInterpolator2D": 2,
    "PositionInterpolator": 3, "SplinePositionInterpolator": 3, "GeoPositionInterpolator": 3,
    "ColorInterpolator": 3,
    "OrientationInterpolator": 4, "SquadOrientationInterpolator": 4,
    "CoordinateInterpolator": None, "NormalInterpolator": None,
    "CoordinateInterpolator2D": None,
}
_INTERP_BASE = {"CoordinateInterpolator": 3, "NormalInterpolator": 3,
                "CoordinateInterpolator2D": 2}


def _count(attr: str) -> int:
    return len([x for x in re.split(r"[\s,]+", attr.strip()) if x])


def _check_interpolator_keys(scene: etree._Element) -> list[Diagnostic]:
    """key and keyValue array lengths must agree (ISO 19775-1 19.x).

    A mismatch is a common silent animation bug: the interpolator clamps or
    produces garbage, and nothing warns. e.g. an OrientationInterpolator needs
    exactly 4 keyValue floats (one SFRotation) per key.
    """
    diagnostics: list[Diagnostic] = []
    for tag, arity in _INTERP_ARITY.items():
        for el in scene.iter(tag):
            key, kv = el.get("key"), el.get("keyValue")
            if key is None or kv is None:
                continue
            nk, nv = _count(key), _count(kv)
            label = f" (DEF={el.get('DEF')!r})" if el.get("DEF") else ""
            if nk == 0:
                continue
            if nv % nk != 0:
                diagnostics.append(Diagnostic(
                    level="error", check="interpolator-key-length",
                    message=f"{tag}{label}: keyValue has {nv} values, not divisible by the "
                            f"{nk} key(s). Each key needs a whole keyValue entry.",
                    node_tag=tag, def_name=el.get("DEF", "")))
                continue
            per = nv // nk
            if arity is not None and per != arity:
                diagnostics.append(Diagnostic(
                    level="error", check="interpolator-key-length",
                    message=f"{tag}{label}: expected {arity} keyValue float(s) per key "
                            f"({nk} keys -> {nk * arity}), got {per} per key ({nv} total).",
                    node_tag=tag, def_name=el.get("DEF", "")))
            elif arity is None:
                base = _INTERP_BASE.get(tag, 1)
                if per % base != 0:
                    diagnostics.append(Diagnostic(
                        level="error", check="interpolator-key-length",
                        message=f"{tag}{label}: {per} keyValue float(s) per key is not a "
                                f"multiple of {base} (one coordinate is {base} floats).",
                        node_tag=tag, def_name=el.get("DEF", "")))
    return diagnostics


_NAMING_HINTS_URL = (
    "https://www.web3d.org/x3d/content/examples/"
    "X3dSceneAuthoringHints.html#NamingConventions"
)


def _name_typing(tag: str) -> str:
    """How X3D types the 'name' attribute of element `tag`: "nmtoken", "string"
    or "unknown".

    Unlike DEF (xs:ID) and USE (xs:IDREF), 'name' is typed per element in
    X3DUOM 4.1 and the 4.1 XSD. HAnim nodes, ProtoInstance, the vertex
    attribute nodes and statements such as ProtoDeclare, field and component
    use xs:NMTOKEN (directly or as baseType). The CAD nodes and Metadata nodes
    use plain SFString, where spaces are legal (X3D Scene Authoring Hints,
    "name typing")."""
    uom = get_x3duom()
    info = uom.get_concrete_nodes().get(tag)
    fields = info["fields"] if info else uom.get_statement_fields(tag)
    for f in fields:
        if f["name"] == "name":
            if "xs:NMTOKEN" in (f.get("type"), f.get("baseType")):
                return "nmtoken"
            return "string"
    return "unknown"


def _check_naming_conventions(scene: etree._Element) -> list[Diagnostic]:
    """Flag DEF/USE/name values that break cross-encoding compatibility.

    Periods collide with ClassicVRML ROUTE syntax and hyphens become
    subtraction operators when names are turned into programming-language
    identifiers (X3D Scene Authoring Hints, Naming Conventions). x3d.py's
    NMTOKEN check rejects periods on the construction path, but hyphens
    pass it, and content edited as raw XML never reaches x3d.py at all --
    this check is the only guard covering both paths.
    """
    diagnostics: list[Diagnostic] = []
    seen: set[tuple[str, str, str]] = set()
    for el in scene.iter():
        tag = _local_tag(el)
        if not tag:
            continue
        for attr in ("DEF", "USE", "name"):
            value = el.get(attr)
            if not value:
                continue
            # DEF/USE are always ID/IDREF; 'name' typing depends on the element.
            # The typing is part of the key, so a value first seen on a free-text
            # CADPart name is still checked when it reappears on an HAnimJoint.
            typing = _name_typing(tag) if attr == "name" else "nmtoken"
            if (attr, value, typing) in seen:
                continue
            seen.add((attr, value, typing))
            problems = []
            if "." in value:
                problems.append("'.' interferes with ClassicVRML ROUTE syntax")
            if "-" in value:
                problems.append("'-' becomes a subtraction operator in "
                                "generated class/variable names")
            if problems:
                diagnostics.append(Diagnostic(
                    level="warning",
                    check="naming-convention",
                    message=f"{attr}='{value}' on {tag}: " + "; ".join(problems)
                            + f". See {_NAMING_HINTS_URL}",
                    node_tag=tag,
                    def_name=value if attr in ("DEF", "USE") else "",
                ))
            if typing == "string":
                continue        # SFString name: spaces and leading digits are legal
            # Element not in X3DUOM, or with no declared 'name' field: the typing
            # can't be confirmed, so the ID rules are reported as warnings only.
            id_level = "error" if typing == "nmtoken" else "warning"
            if value != value.strip() or any(c.isspace() for c in value):
                diagnostics.append(Diagnostic(
                    level=id_level,
                    check="naming-convention",
                    message=f"{attr}='{value}' on {tag} contains whitespace, "
                            f"which is illegal in ID/NMTOKEN values.",
                    node_tag=tag,
                    def_name=value if attr in ("DEF", "USE") else "",
                ))
            elif value[0].isdigit():
                # XML 1.0 §2.3 allows a leading digit in NMTOKEN, unlike ID/IDREF.
                reason = ("which can break generated identifiers" if attr == "name"
                          else "which is illegal for XML IDs and references")
                diagnostics.append(Diagnostic(
                    level="warning" if attr == "name" else "error",
                    check="naming-convention",
                    message=f"{attr}='{value}' on {tag} starts with a digit, {reason}.",
                    node_tag=tag,
                    def_name=value if attr in ("DEF", "USE") else "",
                ))
    return diagnostics


_IFS_SPEC_URL = (
    "https://www.web3d.org/specifications/X3Dv4/"
    "ISO-IEC19775-1v4-IS/Part01/components/geometry3D.html#IndexedFaceSet"
)

# Concrete X3DCoordinateNode types an IndexedFaceSet can index into.
_COORDINATE_TAGS = {"Coordinate", "CoordinateDouble", "GeoCoordinate"}


def _dynamic_field(el, field, routes):
    """An IS binding can replace a literal. ROUTEs can populate empty arrays."""
    for binding in el.findall("{*}IS/{*}connect"):
        if binding.get("nodeField") in (field, "set_" + field):
            return True
    return (not (el.get(field) or "").strip() and el.get("DEF") is not None
            and (_proto_scope(el), el.get("DEF"), field) in routes)


def _point_count(mesh, definitions, routes):
    """None means unknown at authoring time. Zero means statically empty."""
    if _dynamic_field(mesh, "coord", routes):
        return None
    coord = next((c for c in mesh if _local_tag(c) in _COORDINATE_TAGS), None)
    if coord is None:
        if any(_local_tag(c) == "ProtoInstance" and c.get("containerField", "coord") == "coord"
               for c in mesh):
            return None
        return 0
    if coord.get("USE"):
        coord = definitions.get((_proto_scope(coord), coord.get("USE")))
        if coord is None:
            return None  # the DEF/USE checker handles unresolved names
    if _dynamic_field(coord, "point", routes):
        return None
    return _count(coord.get("point", "")) // 3


def _face_health(indices):
    """Count bad faces while keeping at most three examples of each problem."""
    counts = {"degenerate": 0, "repeated": 0}
    samples = {key: [] for key in counts}
    vertices = set()
    start = 0
    face = 0
    for end, index in enumerate(indices):
        if index != -1:
            vertices.add(index)
            continue
        if len(vertices) < 3:
            problem = "degenerate"
        elif len(vertices) < end - start:
            problem = "repeated"
        else:
            problem = None
        if problem:
            counts[problem] += 1
            if len(samples[problem]) < 3:
                samples[problem].append(str(face))
        face += 1
        vertices.clear()
        start = end + 1
    for key, count in counts.items():
        if count:
            yield key, count, ", ".join(samples[key])


def _check_coordindex_health(scene: etree._Element) -> list[Diagnostic]:
    """Compare IndexedFaceSet indices with statically available coordinates.

    ISO/IEC 19775-1 13.3.6 permits omitting the final -1. Fewer than three
    distinct indices proves degeneracy. Coincident positions under distinct
    indices require a separate geometry check. Repeats alone are warnings.
    """
    diagnostics: list[Diagnostic] = []
    definitions = {}
    routes = set()
    for el in scene.iter():
        tag = _local_tag(el)
        if tag in _COORDINATE_TAGS and el.get("DEF"):
            definitions[_proto_scope(el), el.get("DEF")] = el
        elif tag == "ROUTE":
            routes.add((_proto_scope(el), el.get("toNode"),
                        el.get("toField", "").removeprefix("set_")))

    for el in scene.iter("{*}IndexedFaceSet"):
        if el.get("USE") or _dynamic_field(el, "coordIndex", routes):
            continue
        name = el.get("DEF", "")
        label = f"IndexedFaceSet (DEF={name!r})" if name else "IndexedFaceSet"

        def report(level, check, text):
            diagnostics.append(Diagnostic(level, "coordindex-" + check,
                                          f"{label}: {text}", "IndexedFaceSet", name))

        tokens = el.get("coordIndex", "").replace(",", " ").split()
        if not tokens:
            report("warning", "empty", "No coordIndex values. This mesh defines no faces.")
            continue
        try:
            indices = [int(t) for t in tokens]
        except ValueError:
            continue  # lexical diagnostics belong to the XSD checker

        points = _point_count(el, definitions, routes)
        minimum, maximum = min(indices), max(indices)
        if minimum < -1:
            report("error", "out-of-range",
                   f"Index {minimum} is invalid. Only -1 may separate faces.")
        if points is not None and maximum >= points:
            report("error", "out-of-range",
                   f"Index {maximum} needs at least {maximum + 1} points, "
                   f"but the coordinate array has {points} point(s). See {_IFS_SPEC_URL}")

        has_separator = -1 in indices
        if indices[-1] != -1:
            indices.append(-1)
        for kind, count, examples in _face_health(indices):
            summary = f"{count} face{'s' if count != 1 else ''} (zero-based indices {examples})"
            if kind == "degenerate":
                report("error", "degenerate-face",
                       f"{summary} with fewer than three distinct indices. "
                       f"Remove empty faces and check repeated vertices. See {_IFS_SPEC_URL}")
            elif has_separator:
                report("warning", "repeated-index",
                       f"{summary} with repeated vertices. Check each polygon for overlaps.")
            else:
                report("warning", "missing-separator",
                       "Repeated indices without any -1. Check for missing face separators.")
    return diagnostics


_URL_HINTS = "https://www.web3d.org/x3d/content/examples/X3dSceneAuthoringHints.html#urls"
_HTTP_URL = re.compile(r"https?://[^/?#\s]", re.I)
_SCHEME = re.compile(r"[a-z][a-z0-9+.\-]*:", re.I)


def _url_hints(values):
    """Examine each MFString entry separately, without resolving any address."""
    first_protocol = {}
    malformed = local_file = relative_later = https_later = False
    # Archive scenes often group a relative and online link for each encoding.
    # Only flag HTTP(S) in first position, not later pairs of .x3d/.wrl links.
    online_first = bool(values and _HTTP_URL.match(values[0].strip()))
    for value in values:
        url = value.strip()
        scheme, _, target = url.partition(":")
        if _HTTP_URL.match(url):
            previous = first_protocol.setdefault(target, scheme.lower())
            if previous == "http" and scheme.lower() == "https":
                https_later = True
        elif url.lower().startswith(("http:", "https:")):
            malformed = True
        elif url.lower().startswith("file:"):
            local_file = True
        elif (online_first and url and not url.startswith(("/", "#", "?"))
              and not _SCHEME.match(url)):
            relative_later = True

    if malformed:
        yield ("warning", "url-malformed-http",
               "An HTTP(S) address needs // followed by a host name.")
    if local_file:
        yield ("warning", "url-local-file",
               "A file: address depends on a local filesystem. Consider a relative path.")
    if relative_later:
        yield ("info", "url-relative-first",
               "Prefer relative paths before online fallbacks unless the online copy takes priority.")
    if https_later:
        yield ("info", "url-https-first",
               "Consider trying the listed HTTPS address before its HTTP equivalent.")


def _check_url_portability(scene: etree._Element) -> list[Diagnostic]:
    """Apply Web3D URL hints and Schematron checks to declared MFString URL fields."""
    diagnostics = []
    for el in scene.iter():
        if el.get("USE"):
            continue
        for field in el.attrib:
            if not field.endswith(("url", "Url")):
                continue
            tag = _local_tag(el)
            if fields_for(tag).get(field) != "MFString":
                continue
            for level, check, hint in _url_hints(decode_field(el.get(field), "MFString")):
                name = el.get("DEF", "")
                label = f"{tag} (DEF={name!r})" if name else tag
                diagnostics.append(Diagnostic(
                    level, check, f"{label}.{field} — {hint} See {_URL_HINTS}", tag, name))
    return diagnostics


def _check_missing_viewpoint(scene: etree._Element) -> list[Diagnostic]:
    if list(scene.iter("Viewpoint")):
        return []
    return [Diagnostic(
        level="info",
        check="no-viewpoint",
        message="Scene has no Viewpoint node. The browser will use a default camera. "
                "Consider adding a Viewpoint for a defined initial view.",
    )]


# X3D 4.1 added underscores to these enumeration values. Its XSD notes "previously no
# underscores in X3D 3.0-4.0". Each table maps the X3D 3.0-4.0 spelling to the 4.1 one.
_RENAMED_VALUES = {
    ("TextureCoordinateGenerator", "mode", "SFString"): {
        "CAMERASPACENORMAL": "CAMERA_SPACE_NORMAL",
        "CAMERASPACEPOSITION": "CAMERA_SPACE_POSITION",
        "CAMERASPACEREFLECTIONVECTOR": "CAMERA_SPACE_REFLECTION_VECTOR",
        "SPHERE-LOCAL": "SPHERE_LOCAL",
        "COORD-EYE": "COORD_EYE",
        "NOISE-EYE": "NOISE_EYE",
        "SPHERE-REFLECT": "SPHERE_REFLECT",
        "SPHERE-REFLECT-LOCAL": "SPHERE_REFLECT_LOCAL",
    },
    ("MultiTexture", "mode", "MFString"): {
        "ADDSIGNED": "ADD_SIGNED",
        "ADDSIGNED2X": "ADD_SIGNED_2X",
        "ADDSMOOTH": "ADD_SMOOTH",
        "BLENDCURRENTALPHA": "BLEND_CURRENT_ALPHA",
        "BLENDDIFFUSEALPHA": "BLEND_DIFFUSE_ALPHA",
        "BLENDFACTORALPHA": "BLEND_FACTOR_ALPHA",
        "BLENDTEXTUREALPHA": "BLEND_TEXTURE_ALPHA",
        "DOTPRODUCT3": "DOT_PRODUCT_3",
        "MODULATE2X": "MODULATE_2X",
        "MODULATE4X": "MODULATE_4X",
        "MODULATEALPHA_ADDCOLOR": "MODULATE_ALPHA_ADD_COLOR",
        "MODULATEINVALPHA_ADDCOLOR": "MODULATE_INV_ALPHA_ADD_COLOR",
        "MODULATEINVCOLOR_ADDALPHA": "MODULATE_INV_COLOR_ADD_ALPHA",
        "SELECTARG1": "SELECT_ARG1",
        "SELECTARG2": "SELECT_ARG2",
    },
    ("MultiTexture", "function", "MFString"): {"ALPHAREPLICATE": "ALPHA_REPLICATE"},
}


def _scene_version(scene: etree._Element) -> tuple[int, int] | None:
    """Return the version declared on the enclosing X3D element, if any."""
    parent = scene.getparent()
    if parent is None or _local_tag(parent) != "X3D":
        return None
    match = re.fullmatch(r"\s*(\d+)\.(\d+)\s*", parent.get("version", ""))
    return (int(match[1]), int(match[2])) if match else None


def _check_renamed_values(scene: etree._Element) -> list[Diagnostic]:
    """Hint at enumeration values that X3D 4.1 renamed, in either direction."""
    version = _scene_version(scene)
    legacy = version is not None and version < (4, 1)
    named = f"X3D {version[0]}.{version[1]}" if version else ""
    diagnostics: list[Diagnostic] = []
    for (tag, field, kind), renamed in _RENAMED_VALUES.items():
        previous = {new: old for old, new in renamed.items()}
        for el in scene.iter(tag):
            raw = el.get(field)
            if raw is None:
                continue
            values = decode_field(raw, kind) if kind == "MFString" else [raw.strip()]
            for value in values:
                where = f"{tag} {field} '{value}'"
                if value in renamed and legacy:
                    level, message = "info", (
                        f"{where} is correct for {named}, but X3D 4.1 renames it "
                        f"'{renamed[value]}'. validate_x3d uses the X3D 4.1 schema, so it reports "
                        f"the old spelling. Use '{renamed[value]}' when you move the scene to 4.1.")
                elif value in renamed:
                    level, message = "warning", (
                        f"{where} is the X3D 3.0-4.0 spelling. X3D 4.1 renames it "
                        f"'{renamed[value]}'.")
                elif value in previous and legacy:
                    level, message = "warning", (
                        f"{where} is the X3D 4.1 spelling. {named} uses '{previous[value]}'. "
                        f"Use that spelling or declare version 4.1.")
                else:
                    continue
                diagnostics.append(Diagnostic(
                    level=level, check="renamed-enum-value", message=message,
                    node_tag=tag, def_name=el.get("DEF", "")))
    return diagnostics


_ALL_CHECKS = [
    _check_duplicate_defs,
    _check_def_use_consistency,
    _check_use_before_def,
    _check_containerfield,
    _check_shape_completeness,
    _check_empty_groups,
    _check_route_validity,
    _check_naming_conventions,
    _check_interpolator_keys,
    _check_coordindex_health,
    _check_url_portability,
    _check_renamed_values,
    _check_missing_viewpoint,
]


def _find_scene(root: etree._Element) -> etree._Element | None:
    """Find the Scene element under the X3D root, namespace-tolerant."""
    if _local_tag(root) == "Scene":
        return root
    for child in root.iter():
        if _local_tag(child) == "Scene":
            return child
    return None


def semantic_diagnostics(scene: etree._Element) -> list[Diagnostic]:
    """Run native checks on a parsed Scene without formatting or reparsing XML."""
    return [diagnostic for check in _ALL_CHECKS for diagnostic in check(scene)]


def validate_semantic(xml_string: str) -> str:
    """Run all semantic checks on an X3D XML string and return a markdown report."""
    try:
        root = etree.fromstring(xml_string.encode("utf-8"))
    except etree.XMLSyntaxError as e:
        return f"# Semantic Check: Parse Error\n\n{e}"

    scene = _find_scene(root)
    if scene is None:
        return "# Semantic Check: No Scene\n\nNo Scene element found in the X3D document."

    all_diagnostics = semantic_diagnostics(scene)

    if not all_diagnostics:
        return (
            "# Semantic Check: All Clear\n\n"
            "No semantic issues found. The scene looks well-structured.\n"
            "Note: This checks common authoring issues beyond XSD schema validation. "
            "Use validate_x3d for schema-level validation."
        )

    errors = [d for d in all_diagnostics if d.level == "error"]
    warnings = [d for d in all_diagnostics if d.level == "warning"]
    infos = [d for d in all_diagnostics if d.level == "info"]

    lines = [
        "# Semantic Check Report",
        "",
        f"Found {len(errors)} error(s), {len(warnings)} warning(s), {len(infos)} info(s).",
        "",
    ]

    if errors:
        lines.append("## Errors")
        lines.append("")
        for d in errors:
            lines.append(f"- **[{d.check}]** {d.message}")
        lines.append("")

    if warnings:
        lines.append("## Warnings")
        lines.append("")
        for d in warnings:
            lines.append(f"- **[{d.check}]** {d.message}")
        lines.append("")

    if infos:
        lines.append("## Info")
        lines.append("")
        for d in infos:
            lines.append(f"- **[{d.check}]** {d.message}")

    return "\n".join(lines)
