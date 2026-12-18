"""Tests for the semantic validation pipeline.

Mirrors the 19-test inventory in
https://github.com/niknarra/x3d-mcp/blob/main/tests/test_semantic_check.py
(Nikhil Narra, Nicholas Polys -- Virginia Tech / Web3D Consortium).
"""

from x3d_mcp.validation.semantic import validate_semantic


def _wrap(scene_body: str, profile: str = "Immersive") -> str:
    """Wrap scene body XML in an X3D 4.1 document."""
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<X3D profile="{profile}" version="4.1">\n'
        f'  <Scene>{scene_body}</Scene>\n'
        f'</X3D>'
    )


# ---- Shape completeness ----

def test_shape_no_geometry():
    xml = _wrap("<Shape><Appearance><Material/></Appearance></Shape>")
    report = validate_semantic(xml)
    assert "shape-no-geometry" in report
    assert "Warning" in report or "warning" in report


def test_shape_no_appearance():
    xml = _wrap("<Shape><Box/></Shape>")
    report = validate_semantic(xml)
    assert "shape-no-appearance" in report


def test_complete_shape_no_warning():
    xml = _wrap("<Shape><Appearance><Material/></Appearance><Box/></Shape>")
    report = validate_semantic(xml)
    assert "shape-no-geometry" not in report
    assert "shape-no-appearance" not in report


# ---- Empty grouping nodes ----

def test_empty_transform():
    xml = _wrap("<Transform/>")
    report = validate_semantic(xml)
    assert "empty-group" in report


def test_transform_with_children_ok():
    xml = _wrap("<Transform><Shape><Box/></Shape></Transform>")
    report = validate_semantic(xml)
    assert "empty-group" not in report


# ---- DEF/USE consistency ----

def test_use_references_undefined_def():
    xml = _wrap('<Shape USE="GhostShape"/>')
    report = validate_semantic(xml)
    assert "use-undefined-def" in report
    assert "GhostShape" in report


def test_unused_def_info():
    xml = _wrap('<Shape DEF="Lonely"><Box/></Shape>')
    report = validate_semantic(xml)
    assert "unused-def" in report
    assert "Lonely" in report


def test_consistent_def_use():
    xml = _wrap(
        '<Shape DEF="Master"><Box/></Shape>'
        '<Transform><Shape USE="Master"/></Transform>'
    )
    report = validate_semantic(xml)
    assert "use-undefined-def" not in report
    assert "unused-def" not in report


# ---- Duplicate DEFs ----

def test_duplicate_def_names():
    xml = _wrap(
        '<Shape DEF="Twin"><Box/></Shape>'
        '<Shape DEF="Twin"><Sphere/></Shape>'
    )
    report = validate_semantic(xml)
    assert "duplicate-def" in report
    assert "Twin" in report


def test_unique_defs_ok():
    xml = _wrap(
        '<Shape DEF="A"><Box/></Shape>'
        '<Shape DEF="B"><Sphere/></Shape>'
    )
    report = validate_semantic(xml)
    assert "duplicate-def" not in report


# ---- ROUTE validity ----

def test_route_nonexistent_from_node():
    xml = _wrap(
        '<TimeSensor DEF="Clock" cycleInterval="2"/>'
        '<Transform DEF="Spinner"/>'
        '<ROUTE fromNode="GhostNode" fromField="fraction_changed" '
        'toNode="Spinner" toField="set_rotation"/>'
    )
    report = validate_semantic(xml)
    assert "route-missing-from-node" in report


def test_route_nonexistent_to_node():
    xml = _wrap(
        '<TimeSensor DEF="Clock" cycleInterval="2"/>'
        '<ROUTE fromNode="Clock" fromField="cycleTime" '
        'toNode="GhostNode" toField="set_fraction"/>'
    )
    report = validate_semantic(xml)
    assert "route-missing-to-node" in report


def test_route_invalid_field():
    xml = _wrap(
        '<TimeSensor DEF="Clock" cycleInterval="2"/>'
        '<Transform DEF="Spinner"><Shape><Box/></Shape></Transform>'
        '<ROUTE fromNode="Clock" fromField="totally_made_up_field" '
        'toNode="Spinner" toField="set_translation"/>'
    )
    report = validate_semantic(xml)
    assert "route-invalid-from-field" in report


def test_valid_route_no_error():
    xml = _wrap(
        '<TimeSensor DEF="Clock" cycleInterval="2" loop="true"/>'
        '<Transform DEF="Spinner"><Shape><Box/></Shape></Transform>'
        '<ROUTE fromNode="Clock" fromField="cycleTime" '
        'toNode="Spinner" toField="rotation"/>'
    )
    report = validate_semantic(xml)
    assert "route-missing-from-node" not in report
    assert "route-missing-to-node" not in report
    assert "route-invalid-from-field" not in report
    assert "route-invalid-to-field" not in report


# ---- Missing viewpoint ----

def test_no_viewpoint_info():
    xml = _wrap("<Shape><Box/></Shape>")
    report = validate_semantic(xml)
    assert "no-viewpoint" in report


def test_with_viewpoint_ok():
    xml = _wrap(
        '<Viewpoint position="0 0 10"/>'
        '<Shape><Appearance><Material/></Appearance><Box/></Shape>'
    )
    report = validate_semantic(xml)
    assert "no-viewpoint" not in report


# ---- Overall report shape ----

def test_clean_scene_structure():
    xml = _wrap(
        '<Viewpoint position="0 0 10"/>'
        '<Shape><Appearance><Material/></Appearance><Box/></Shape>'
    )
    report = validate_semantic(xml)
    assert "All Clear" in report


def test_multiple_issues_all_reported():
    xml = _wrap(
        '<Shape DEF="Twin"><Box/></Shape>'        # no appearance -> info
        '<Shape DEF="Twin"><Sphere/></Shape>'     # duplicate DEF -> error
        '<Shape><Appearance><Material/></Appearance></Shape>'  # no geometry -> warning
        '<Transform/>'                             # empty group -> warning
        '<Shape USE="GhostShape"/>'                # USE without DEF -> error
    )
    report = validate_semantic(xml)
    assert "duplicate-def" in report
    assert "shape-no-geometry" in report
    assert "empty-group" in report
    assert "use-undefined-def" in report
    assert "no-viewpoint" in report
    assert "## Errors" in report
    assert "## Warnings" in report
    assert "## Info" in report


def test_invalid_xml_source():
    report = validate_semantic("<broken")
    assert "Parse Error" in report


# ---- ROUTEs into dynamic interfaces (Script <field> + ProtoInstance) ----
# A Script's user-declared fields and a ProtoInstance's interface are not in
# X3DUOM, so the route-validity check must read them from the scene -- otherwise
# every valid ROUTE into a Script/proto field is false-flagged route-invalid.

def test_route_to_script_declared_field_is_valid():
    xml = _wrap(
        '<TimeSensor DEF="T" cycleInterval="2" loop="true"/>'
        '<Script DEF="S" directOutput="true">'
        '<field name="arrived" type="SFTime" accessType="inputOnly"/></Script>'
        '<ROUTE fromNode="T" fromField="cycleTime" toNode="S" toField="arrived"/>')
    report = validate_semantic(xml)
    assert "route-invalid-to-field" not in report   # 'arrived' is a declared field


def test_route_to_protoinstance_interface_field_is_valid():
    xml = _wrap(
        '<ProtoDeclare name="Mover"><ProtoInterface>'
        '<field name="set_time" type="SFTime" accessType="inputOnly"/>'
        '</ProtoInterface><ProtoBody><Transform/></ProtoBody></ProtoDeclare>'
        '<TimeSensor DEF="T" cycleInterval="2"/>'
        '<Mover DEF="M"/>'
        '<ROUTE fromNode="T" fromField="cycleTime" toNode="M" toField="set_time"/>')
    report = validate_semantic(xml)
    assert "route-invalid-to-field" not in report   # 'set_time' is in the interface


_NAV_PROTO = (
    '<ProtoDeclare name="NavProto"><ProtoInterface>'
    '<field accessType="outputOnly" name="isBound" type="SFBool"/>'
    '<field accessType="inputOutput" name="type" type="MFString" value=\'"EXAMINE"\'/>'
    '</ProtoInterface><ProtoBody><NavigationInfo/></ProtoBody></ProtoDeclare>'
)


def test_route_from_xml_protoinstance_field_is_valid():
    # The XML encoding writes an instance as <ProtoInstance name="...">, so the
    # interface must be found by the name attribute, not the element tag.
    # Reduced from NIST BindableNodes/NavigationInfo/default_binding_proto.x3d.
    xml = _wrap(
        _NAV_PROTO
        + '<ProtoInstance DEF="NAV1" name="NavProto"/>'
        '<Script DEF="S"><field name="printType1" type="SFBool" accessType="inputOnly"/></Script>'
        '<ROUTE fromNode="NAV1" fromField="isBound" toNode="S" toField="printType1"/>')
    report = validate_semantic(xml)
    assert "route-invalid-from-field" not in report
    assert "route-type-mismatch" not in report


def test_route_to_xml_protoinstance_inputoutput_alias_is_valid():
    xml = _wrap(
        _NAV_PROTO
        + '<ProtoInstance DEF="NAV1" name="NavProto"/>'
        '<Script DEF="S"><field name="out" type="MFString" accessType="outputOnly"/></Script>'
        '<ROUTE fromNode="S" fromField="out" toNode="NAV1" toField="set_type"/>')
    report = validate_semantic(xml)
    assert "route-invalid-to-field" not in report


def test_route_to_missing_xml_protoinstance_field_still_flagged():
    xml = _wrap(
        _NAV_PROTO
        + '<ProtoInstance DEF="NAV1" name="NavProto"/>'
        '<Script DEF="S"><field name="printType1" type="SFBool" accessType="inputOnly"/></Script>'
        '<ROUTE fromNode="NAV1" fromField="isBoundTypo" toNode="S" toField="printType1"/>')
    report = validate_semantic(xml)
    assert "route-invalid-from-field" in report


def test_route_xml_protoinstance_type_and_access_still_checked():
    xml = _wrap(
        _NAV_PROTO
        + '<ProtoInstance DEF="NAV1" name="NavProto"/>'
        '<Script DEF="S"><field name="t" type="SFTime" accessType="inputOnly"/></Script>'
        '<ROUTE fromNode="NAV1" fromField="isBound" toNode="S" toField="t"/>'
        '<TimeSensor DEF="T"/>'
        '<ROUTE fromNode="T" fromField="isActive" toNode="NAV1" toField="isBound"/>')
    report = validate_semantic(xml)
    assert "route-type-mismatch" in report       # SFBool -> SFTime
    assert "route-wrong-access-type" in report   # outputOnly isBound as destination


def test_route_unresolvable_extern_proto_skips_only_that_side():
    # An ExternProtoDeclare with no declared fields cannot be resolved here, so
    # its side is not guessed at -- but the known side is still checked.
    xml = _wrap(
        '<ExternProtoDeclare name="Far" url=\'"far.x3d#Far"\'/>'
        '<ProtoInstance DEF="F" name="Far"/>'
        '<TimeSensor DEF="T"/>'
        '<ROUTE fromNode="T" fromField="cycleTime" toNode="F" toField="anything"/>'
        '<ROUTE fromNode="T" fromField="noSuchField" toNode="F" toField="anything"/>')
    report = validate_semantic(xml)
    assert "route-invalid-to-field" not in report
    assert "fromField='noSuchField'" in report


def test_route_nested_proto_scope_is_respected():
    # A prototype declared inside a ProtoBody is local to it (ISO 19775-1 4.4.4);
    # a same-named nested declaration must not replace the scene-level one.
    xml = _wrap(
        '<ProtoDeclare name="A"><ProtoInterface>'
        '<field name="go" type="SFTime" accessType="inputOnly"/></ProtoInterface>'
        '<ProtoBody><Group>'
        '<ProtoDeclare name="A"><ProtoInterface>'
        '<field name="other" type="SFBool" accessType="inputOnly"/></ProtoInterface>'
        '<ProtoBody><Group/></ProtoBody></ProtoDeclare>'
        '</Group></ProtoBody></ProtoDeclare>'
        '<ProtoInstance DEF="I" name="A"/>'
        '<TimeSensor DEF="T"/>'
        '<ROUTE fromNode="T" fromField="cycleTime" toNode="I" toField="go"/>')
    report = validate_semantic(xml)
    assert "route-invalid-to-field" not in report


def test_route_missing_proto_is_reported_once_and_other_endpoint_checked():
    xml = _wrap(
        '<ProtoInstance DEF="I" name="Typo"/>'
        '<TimeSensor DEF="T"/>'
        '<ROUTE fromNode="I" fromField="any" toNode="T" toField="bad"/>'
        '<ROUTE fromNode="T" fromField="cycleTime" toNode="I" toField="any"/>')
    report = validate_semantic(xml)
    assert report.count("route-undefined-prototype") == 1
    assert "Typo" in report
    assert "route-invalid-to-field" in report


def test_route_proto_declaration_outside_scope_or_after_instance_is_unavailable():
    body = (
        '<ProtoInstance name="NavProto" DEF="I"/><TimeSensor DEF="T"/>'
        '<ROUTE fromNode="I" fromField="isBound" toNode="T" toField="set_enabled"/>')
    local = ('<ProtoDeclare name="Wrapper"><ProtoBody><Group>' + _NAV_PROTO
             + '</Group></ProtoBody></ProtoDeclare>')
    for scene in (local + body, body + _NAV_PROTO):
        assert "route-undefined-prototype" in validate_semantic(_wrap(scene))


def test_route_cannot_cross_prototype_def_boundaries():
    xml = _wrap(
        _NAV_PROTO + '<TimeSensor DEF="Outer"/>'
        '<ProtoDeclare name="Wrapper"><ProtoBody>'
        '<ProtoInstance name="NavProto" DEF="Inner"/>'
        '<ROUTE fromNode="Inner" fromField="isBound" toNode="Outer" toField="enabled"/>'
        '</ProtoBody></ProtoDeclare>'
        '<ROUTE fromNode="Inner" fromField="isBound" toNode="Outer" toField="enabled"/>')
    report = validate_semantic(xml)
    assert "route-missing-to-node" in report
    assert "route-missing-from-node" in report


def test_route_instance_binds_before_later_nested_shadow_and_alias_works():
    # Both ROUTEs follow the nested declaration. Only the second instance uses it.
    xml = _wrap(
        _NAV_PROTO + '<ProtoDeclare name="Wrapper"><ProtoBody><Group>'
        '<ProtoInstance DEF="A" name="NavProto"/>'
        + _NAV_PROTO.replace('name="type"', 'name="other"')
        + '<ProtoInstance DEF="B" name="NavProto"/>'
        '<Script DEF="S"><field name="inbox" type="MFString" accessType="inputOnly"/></Script>'
        '<ROUTE fromNode="A" fromField="type_changed" toNode="S" toField="inbox"/>'
        '<ROUTE fromNode="B" fromField="other_changed" toNode="S" toField="inbox"/>'
        '</Group></ProtoBody></ProtoDeclare>')
    assert "route-" not in validate_semantic(xml)


def test_namespaced_route_checks_declared_proto_fields():
    xml = _wrap(
        _NAV_PROTO + '<ProtoInstance DEF="I" name="NavProto"/>'
        '<TimeSensor DEF="T"/>'
        '<ROUTE fromNode="I" fromField="typo" toNode="T" toField="enabled"/>')
    xml = xml.replace('<X3D ', '<X3D xmlns="urn:example:x3d" ')
    assert "route-invalid-from-field" in validate_semantic(xml)


def test_route_requires_prior_endpoint_definitions():
    xml = _wrap(
        _NAV_PROTO + '<TimeSensor DEF="T"/>'
        '<ROUTE fromNode="I" fromField="isBound" toNode="T" toField="enabled"/>'
        '<ProtoInstance DEF="I" name="NavProto"/>')
    assert "route-missing-from-node" in validate_semantic(xml)


def test_route_to_truly_missing_script_field_still_flagged():
    xml = _wrap(
        '<TimeSensor DEF="T" cycleInterval="2"/>'
        '<Script DEF="S"><field name="arrived" type="SFTime" accessType="inputOnly"/></Script>'
        '<ROUTE fromNode="T" fromField="cycleTime" toNode="S" toField="nonexistent"/>')
    report = validate_semantic(xml)
    assert "route-invalid-to-field" in report        # a real typo is still caught


# ---- Naming conventions (X3D Scene Authoring Hints) ----
# Periods break ClassicVRML ROUTE syntax; hyphens become subtraction
# operators in generated identifiers. x3d.py's NMTOKEN check catches
# periods on the construction path only and accepts hyphens everywhere,
# so this Level-4 check is the sole guard covering raw-XML editing.

def test_def_with_period_warned():
    report = validate_semantic(_wrap('<Transform DEF="my.name"><Shape/></Transform>'))
    assert "naming-convention" in report
    assert "ClassicVRML ROUTE" in report


def test_def_with_hyphen_warned():
    report = validate_semantic(_wrap('<Transform DEF="my-name"><Shape/></Transform>'))
    assert "naming-convention" in report
    assert "subtraction" in report


def test_use_and_name_attrs_also_checked():
    report = validate_semantic(_wrap(
        '<Transform DEF="Ok"><Shape/></Transform>'
        '<Transform USE="bad-ref"/>'))
    assert "naming-convention" in report

    report2 = validate_semantic(_wrap(
        '<HAnimHumanoid name="humanoid.1" containerField="children"/>'))
    assert "naming-convention" in report2


def test_leading_digit_is_error():
    report = validate_semantic(_wrap('<Transform DEF="3start"><Shape/></Transform>'))
    assert "naming-convention" in report
    assert "starts with a digit" in report


def _naming_errors(report: str) -> list[str]:
    errors = report.split("## Errors", 1)[1].split("## ", 1)[0] if "## Errors" in report else ""
    return [line for line in errors.splitlines() if "naming-convention" in line]


def test_cad_and_metadata_names_may_contain_spaces():
    # CAD and Metadata nodes type 'name' as plain SFString (X3DUOM 4.1, X3D
    # Scene Authoring Hints "name typing"), so spaces are legal there.
    # Reduced from NIST STEP/CTC03/NistCtc03Asme1Ap242Spri.x3d.
    report = validate_semantic(_wrap(
        '<CADAssembly name="NIST PMI CTC 03"><CADPart name="NIST PMI CTC 03 ASME1">'
        '<CADFace name="1 face"/></CADPart></CADAssembly>'
        '<WorldInfo><MetadataString name="part number" value=\'"A1"\'/></WorldInfo>',
        profile="Full"))
    assert _naming_errors(report) == []
    assert "contains whitespace" not in report
    assert "starts with a digit" not in report


def test_digit_leading_nmtoken_is_a_portability_warning():
    # XML 1.0 section 2.3 permits a digit at the start of an Nmtoken.
    from x3d_mcp.validation.validate import validate_xml

    xml = _wrap('<HAnimHumanoid name="1person"/>'
                '<ProtoDeclare name="2parts"><ProtoBody><Group/></ProtoBody></ProtoDeclare>',
                profile="Full")
    assert validate_xml(xml)["valid"]
    report = validate_semantic(xml)
    assert not _naming_errors(report)
    assert report.count("starts with a digit") == 2


def test_digit_leading_ids_and_references_remain_errors():
    report = validate_semantic(_wrap('<Group DEF="1A"/><Group USE="1A"/>'))
    errors = _naming_errors(report)
    assert len(errors) == 2
    assert all("starts with a digit" in line for line in errors)


def test_nmtoken_names_still_reject_spaces():
    report = validate_semantic(_wrap(
        '<HAnimHumanoid name="my humanoid" containerField="children"/>'
        '<ProtoDeclare name="Has Space"><ProtoBody><Group/></ProtoBody></ProtoDeclare>',
        profile="Full"))
    errors = _naming_errors(report)
    assert any("HAnimHumanoid" in e for e in errors)
    assert any("ProtoDeclare" in e for e in errors)


def test_same_name_value_checked_per_element_typing():
    # A value first seen on a free-text CADPart name must still be checked when
    # it reappears on an NMTOKEN-typed HAnimHumanoid name.
    report = validate_semantic(_wrap(
        '<CADPart name="two words"/>'
        '<HAnimHumanoid name="two words" containerField="children"/>',
        profile="Full"))
    errors = _naming_errors(report)
    assert len(errors) == 1 and "HAnimHumanoid" in errors[0]


def test_cad_names_still_get_period_and_hyphen_warnings():
    report = validate_semantic(_wrap('<CADPart name="part-1.a"/>', profile="Full"))
    assert "subtraction" in report and "ClassicVRML ROUTE" in report


def test_clean_names_not_flagged():
    report = validate_semantic(_wrap(
        '<Transform DEF="CamelCaseName"><Shape>'
        '<Appearance><Material/></Appearance><Box/></Shape></Transform>'
        '<Viewpoint description="v"/>'))
    assert "naming-convention" not in report


# ---- IndexedFaceSet coordIndex health (ISO/IEC 19775-1 13.3.6) ----
# The XSD types coordIndex as an int array and Coordinate.point as floats,
# and checks no relation between them: both fault fixtures below pass
# validate_xml (measured, valid: True). A bad index renders corrupt or blank
# depending on the player, so this Level-4 check is the only guard.

def test_coordindex_out_of_range_error():
    report = validate_semantic(_wrap(
        "<Shape><IndexedFaceSet coordIndex='0 1 3 -1'>"
        "<Coordinate point='0 0 0 1 0 0 0 1 0'/></IndexedFaceSet></Shape>"))
    assert "coordindex-out-of-range" in report
    assert "3 point" in report          # message quotes the real counts


def test_coordindex_in_range_clean():
    report = validate_semantic(_wrap(
        "<Shape><IndexedFaceSet coordIndex='0 1 2 -1'>"
        "<Coordinate point='0 0 0 1 0 0 0 1 0'/></IndexedFaceSet></Shape>"))
    assert "coordindex-" not in report


def test_coordindex_trailing_separator_optional():
    # The spec: "The last face may be (but does not have to be) followed by
    # a -1 index." A separator-free all-distinct list is a legal single face.
    report = validate_semantic(_wrap(
        "<Shape><IndexedFaceSet coordIndex='0 1 2'>"
        "<Coordinate point='0 0 0 1 0 0 0 1 0'/></IndexedFaceSet></Shape>"))
    assert "coordindex-" not in report


def test_coordindex_negative_index_error():
    report = validate_semantic(_wrap(
        "<Shape><IndexedFaceSet coordIndex='0 -2 2 -1'>"
        "<Coordinate point='0 0 0 1 0 0 0 1 0'/></IndexedFaceSet></Shape>"))
    assert "coordindex-out-of-range" in report


def test_coordindex_empty_warned():
    report = validate_semantic(_wrap(
        "<Shape><IndexedFaceSet>"
        "<Coordinate point='0 0 0 1 0 0 0 1 0'/></IndexedFaceSet></Shape>"))
    assert "coordindex-empty" in report


def test_coordindex_no_coordinate_node_error():
    report = validate_semantic(_wrap(
        "<Shape><IndexedFaceSet coordIndex='0 1 2 -1'/></Shape>"))
    assert "coordindex-out-of-range" in report


def test_coordindex_use_coordinate_resolved():
    # The out-of-range defect must be caught through a <Coordinate USE=.../>.
    report = validate_semantic(_wrap(
        "<Shape><IndexedFaceSet coordIndex='0 1 2 -1'>"
        "<Coordinate DEF='Pts' point='0 0 0 1 0 0 0 1 0'/></IndexedFaceSet></Shape>"
        "<Shape><IndexedFaceSet coordIndex='0 1 5 -1'>"
        "<Coordinate USE='Pts'/></IndexedFaceSet></Shape>"))
    assert "coordindex-out-of-range" in report


def test_coordindex_missing_separator_warned():
    # Repeated indices with no -1 anywhere mean concatenated faces: a single
    # valid polygon never revisits a vertex.
    report = validate_semantic(_wrap(
        "<Shape><IndexedFaceSet coordIndex='0 1 2 0 2 3'>"
        "<Coordinate point='0 0 0 1 0 0 0 1 0 1 1 0'/></IndexedFaceSet></Shape>"))
    assert "coordindex-missing-separator" in report


def test_coordindex_degenerate_face_error():
    report = validate_semantic(_wrap(
        "<Shape><IndexedFaceSet coordIndex='0 1 1 -1'>"
        "<Coordinate point='0 0 0 1 0 0 0 1 0'/></IndexedFaceSet></Shape>"))
    assert "coordindex-degenerate-face" in report

    report2 = validate_semantic(_wrap(
        "<Shape><IndexedFaceSet coordIndex='0 1 -1'>"
        "<Coordinate point='0 0 0 1 0 0 0 1 0'/></IndexedFaceSet></Shape>"))
    assert "coordindex-degenerate-face" in report2


def test_coordindex_use_ifs_skipped():
    # A USE'd IndexedFaceSet reuses the DEF'd node wholesale; only the DEF
    # site is checked, and a healthy DEF produces no coordindex diagnostics.
    report = validate_semantic(_wrap(
        "<Shape><IndexedFaceSet DEF='Mesh' coordIndex='0 1 2 -1'>"
        "<Coordinate point='0 0 0 1 0 0 0 1 0'/></IndexedFaceSet></Shape>"
        "<Shape><IndexedFaceSet USE='Mesh'/></Shape>"))
    assert "coordindex-" not in report


def test_coordindex_dynamic_fields_are_indeterminate():
    for body in (
        "<IndexedFaceSet coordIndex='0 1 2'><ProtoInstance name='Coords' containerField='coord'/></IndexedFaceSet>",
        "<IndexedFaceSet coordIndex='0 1 2'><IS><connect nodeField='coord' protoField='c'/></IS></IndexedFaceSet>",
        "<IndexedFaceSet><IS><connect nodeField='coordIndex' protoField='indices'/></IS></IndexedFaceSet>",
        "<IndexedFaceSet coordIndex='0 1 2'><Coordinate><IS><connect nodeField='point' protoField='points'/></IS></Coordinate></IndexedFaceSet>",
    ):
        assert "coordindex-" not in validate_semantic(_wrap("<Shape>" + body + "</Shape>"))


def test_coordindex_still_checks_known_faces_with_dynamic_points():
    xml = _wrap("<Shape><IndexedFaceSet coordIndex='0 1 1 -1'>"
                "<ProtoInstance name='Points' containerField='coord'/>"
                "</IndexedFaceSet></Shape>")
    result = validate_semantic(xml)
    assert "coordindex-out-of-range" not in result
    assert "coordindex-degenerate-face" in result


def test_coordindex_repeats_are_per_face_and_bounded():
    indices = "0 1 2 1 -1 " * 1000 + "0 1 2 -1 0 2 1 -1"
    result = validate_semantic(_wrap(
        f"<Shape><IndexedFaceSet coordIndex='{indices}'>"
        "<Coordinate point='0 0 0 1 0 0 0 1 0'/></IndexedFaceSet></Shape>"))
    assert result.count("coordindex-repeated-index") == 1
    assert "1000 faces" in result and "0, 1, 2" in result
    assert "coordindex-missing-separator" not in result
    assert len(result) < 1500


def test_coordindex_degenerate_diagnostics_are_bounded():
    indices = "0 0 1 -1 " * 500
    result = validate_semantic(_wrap(
        f"<Shape><IndexedFaceSet coordIndex='{indices}'>"
        "<Coordinate point='0 0 0 1 0 0 0 1 0'/></IndexedFaceSet></Shape>"))
    assert result.count("coordindex-degenerate-face") == 1
    assert "500 faces" in result and len(result) < 1500


def test_coordindex_respects_proto_scopes():
    coord = "<Coordinate DEF='C' point='0 0 0 1 0 0 0 1 0'/>"
    xml = _wrap(f"<Shape><IndexedFaceSet coordIndex='0 1 2'>{coord}</IndexedFaceSet></Shape>"
                "<ProtoDeclare name='P'><ProtoBody><Shape><PointSet>"
                "<Coordinate DEF='C' point='0 0 0'/></PointSet></Shape></ProtoBody></ProtoDeclare>"
                "<Shape><IndexedFaceSet coordIndex='0 1 2'><Coordinate USE='C'/>"
                "</IndexedFaceSet></Shape>")
    assert "coordindex-out-of-range" not in validate_semantic(xml)


def test_coordindex_namespaced_face_and_invalid_negative():
    result = validate_semantic("<Scene xmlns='urn:test'><Shape><IndexedFaceSet coordIndex='0,1,-2,-1'>"
                               "<CoordinateDouble point='0 0 0, 1 0 0, 0 1 0'/>"
                               "</IndexedFaceSet></Shape></Scene>")
    assert "coordindex-out-of-range" in result


def test_coordindex_runtime_routes_do_not_imply_empty_mesh():
    xml = _wrap("<Shape><IndexedFaceSet DEF='Mesh'><Coordinate DEF='C'/></IndexedFaceSet></Shape>"
                "<Shape><IndexedFaceSet coordIndex='0 1 2'><Coordinate USE='C'/></IndexedFaceSet></Shape>"
                "<ROUTE fromNode='Script' fromField='points' toNode='C' toField='point'/>"
                "<ROUTE fromNode='Script' fromField='indices' toNode='Mesh' toField='set_coordIndex'/>")
    assert "coordindex-" not in validate_semantic(xml)


def test_name_on_element_without_declared_name_field_is_only_warned():
    # Transform declares no 'name' field, so its typing can't be confirmed:
    # whitespace is reported as a warning, not as a schema-fact error.
    report = validate_semantic(_wrap('<Transform name="a b"><Shape/></Transform>'))
    assert _naming_errors(report) == []
    assert "contains whitespace" in report


# ---- Enumeration values renamed in X3D 4.1 ----

_TEXTURED = ("<Viewpoint description='v'/><Shape><Appearance><MultiTexture {mt}>"
             "<ImageTexture url='\"a.png\"'/></MultiTexture></Appearance>"
             "<IndexedFaceSet coordIndex='0 1 2 -1'><Coordinate point='0 0 0 1 0 0 0 1 0'/>"
             "<TextureCoordinateGenerator mode='{mode}'/></IndexedFaceSet></Shape>")


def _versioned(body: str, version: str) -> str:
    return _wrap(body).replace('version="4.1"', f'version="{version}"')


def test_old_spellings_in_41_scene_get_warnings_with_new_spelling():
    report = validate_semantic(_wrap(_TEXTURED.format(
        mt="mode='\"MODULATE2X\" \"SELECTARG1\"' function='\"ALPHAREPLICATE\"'", mode="SPHERE-REFLECT")))
    assert report.count("[renamed-enum-value]") == 4
    for old, new in [("MODULATE2X", "MODULATE_2X"), ("SELECTARG1", "SELECT_ARG1"),
                     ("ALPHAREPLICATE", "ALPHA_REPLICATE"), ("SPHERE-REFLECT", "SPHERE_REFLECT")]:
        assert f"'{old}' is the X3D 3.0-4.0 spelling. X3D 4.1 renames it '{new}'." in report
    assert "## Warnings" in report


def test_old_spellings_in_40_scene_are_info_with_migration_hint():
    report = validate_semantic(_versioned(_TEXTURED.format(mt="mode='\"MODULATE\"'", mode="COORD-EYE"), "4.0"))
    assert "'COORD-EYE' is correct for X3D 4.0, but X3D 4.1 renames it 'COORD_EYE'" in report
    assert "## Warnings" not in report or "renamed-enum-value" not in report.split("## Info")[0]


def test_new_spelling_in_33_scene_warns():
    report = validate_semantic(_versioned(_TEXTURED.format(mt="mode='\"ADD_SIGNED\"'", mode="SPHERE"), "3.3"))
    assert "'ADD_SIGNED' is the X3D 4.1 spelling. X3D 3.3 uses 'ADDSIGNED'." in report


def test_current_spellings_need_no_hint():
    report = validate_semantic(_wrap(_TEXTURED.format(mt="mode='\"MODULATE_2X\"'", mode="CAMERA_SPACE_NORMAL")))
    assert "renamed-enum-value" not in report
