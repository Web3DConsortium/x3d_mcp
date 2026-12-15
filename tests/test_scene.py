"""Tests for the scene state manager."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import pytest
from x3d_utils.scene import SceneManager, SceneError


@pytest.fixture
def sm():
    return SceneManager()


def test_create_node(sm):
    node_id = sm.create_node("Box", size=(3, 3, 3))
    assert node_id is not None
    assert node_id in sm._nodes


def test_create_node_unknown_type(sm):
    with pytest.raises(SceneError, match="Unknown node type"):
        sm.create_node("FakeNode")


def test_set_field(sm):
    node_id = sm.create_node("Material")
    sm.set_field(node_id, "diffuseColor", (1, 0, 0))
    assert sm._nodes[node_id].diffuseColor == (1, 0, 0)


def test_set_field_invalid(sm):
    node_id = sm.create_node("Box")
    with pytest.raises(SceneError, match="has no field"):
        sm.set_field(node_id, "nonexistent", 42)


def test_add_child(sm):
    parent_id = sm.create_node("Transform")
    child_id = sm.create_node("Shape")
    sm.add_child(parent_id, child_id)
    assert child_id in sm._children[parent_id]
    assert sm._parent[child_id] == parent_id


def test_add_child_appearance_material(sm):
    shape_id = sm.create_node("Shape")
    app_id = sm.create_node("Appearance")
    mat_id = sm.create_node("Material", diffuseColor=(1, 0, 0))
    box_id = sm.create_node("Box")

    sm.add_child(shape_id, app_id)
    sm.add_child(app_id, mat_id)
    sm.add_child(shape_id, box_id)

    xml = sm.to_xml()
    assert "Material" in xml
    assert "diffuseColor" in xml
    assert "Box" in xml


def test_def_node(sm):
    node_id = sm.create_node("Shape")
    sm.def_node(node_id, "MyShape")
    assert sm._def_to_id["MyShape"] == node_id
    assert sm._id_to_def[node_id] == "MyShape"
    xml = sm.to_xml()
    assert "DEF='MyShape'" in xml


def test_def_node_duplicate(sm):
    id1 = sm.create_node("Shape")
    id2 = sm.create_node("Shape")
    sm.def_node(id1, "MyShape")
    with pytest.raises(SceneError, match="DEF name already in use"):
        sm.def_node(id2, "MyShape")


def test_use_node(sm):
    node_id = sm.create_node("Shape")
    sm.def_node(node_id, "MyShape")
    use_id = sm.use_node("MyShape")
    assert use_id != node_id
    xml = sm.to_xml()
    assert "DEF='MyShape'" in xml
    assert "USE='MyShape'" in xml


def test_use_node_unknown(sm):
    with pytest.raises(SceneError, match="No node with DEF name"):
        sm.use_node("NoSuchDef")


def test_add_route(sm):
    t_id = sm.create_node("TimeSensor")
    i_id = sm.create_node("PositionInterpolator")
    sm.def_node(t_id, "Clock")
    sm.def_node(i_id, "Mover")
    sm.add_route(t_id, "fraction_changed", i_id, "set_fraction")
    xml = sm.to_xml()
    assert "ROUTE" in xml
    assert "fromNode='Clock'" in xml
    assert "toNode='Mover'" in xml


def test_add_route_no_def(sm):
    t_id = sm.create_node("TimeSensor")
    i_id = sm.create_node("PositionInterpolator")
    with pytest.raises(SceneError, match="no DEF name"):
        sm.add_route(t_id, "fraction_changed", i_id, "set_fraction")


def test_remove_node(sm):
    node_id = sm.create_node("Box")
    sm.remove_node(node_id)
    assert node_id not in sm._nodes


def test_remove_node_with_parent(sm):
    parent_id = sm.create_node("Transform")
    child_id = sm.create_node("Shape")
    sm.add_child(parent_id, child_id)
    sm.remove_node(child_id)
    assert child_id not in sm._children[parent_id]


def test_add_meta(sm):
    sm.add_meta("title", "Test Scene")
    xml = sm.to_xml()
    assert "title" in xml
    assert "Test Scene" in xml


def test_set_profile(sm):
    sm.set_profile("Full")
    xml = sm.to_xml()
    assert "profile='Full'" in xml


def test_set_profile_invalid(sm):
    with pytest.raises(SceneError, match="Unknown profile"):
        sm.set_profile("FakeProfile")


def test_to_xml(sm):
    sm.create_node("Shape")
    xml = sm.to_xml()
    assert "<?xml" in xml
    assert "<X3D" in xml
    assert "<Scene>" in xml
    assert "<Shape" in xml


def test_to_json(sm):
    sm.create_node("Shape")
    json_out = sm.to_json()
    assert "X3D" in json_out
    assert "Scene" in json_out


def test_to_vrml(sm):
    sm.create_node("Shape")
    vrml = sm.to_vrml()
    assert "#VRML" in vrml
    assert "Shape" in vrml


def test_reset(sm):
    sm.create_node("Box")
    sm.create_node("Sphere")
    sm.add_meta("title", "Test")
    sm.reset()
    assert len(sm._nodes) == 0
    assert len(sm._metas) == 0
    assert len(sm._routes) == 0


def test_complete_scene(sm):
    """Build a complete scene and verify XML output."""
    sm.set_profile("Interchange")
    sm.add_meta("title", "Complete Test Scene")

    xform_id = sm.create_node("Transform", translation=(2, 0, 0))
    shape_id = sm.create_node("Shape")
    app_id = sm.create_node("Appearance")
    mat_id = sm.create_node("Material", diffuseColor=(0, 1, 0))
    sphere_id = sm.create_node("Sphere", radius=1.5)

    sm.add_child(app_id, mat_id)
    sm.add_child(shape_id, app_id)
    sm.add_child(shape_id, sphere_id)
    sm.add_child(xform_id, shape_id)

    sm.def_node(xform_id, "GreenSphere")

    xml = sm.to_xml()
    assert "DEF='GreenSphere'" in xml
    assert "diffuseColor='0 1 0'" in xml
    assert "Sphere" in xml
    assert "Interchange" in xml
    assert "Complete Test Scene" in xml


def test_containerfield_override_nondefault_placement():
    """Granular mode can place a node in a non-default field (the x3d.py gap)."""
    from validation.semantic import validate_semantic
    s = SceneManager()
    ap = s.create_node("Appearance")
    pm = s.create_node("PhysicalMaterial")
    tx = s.create_node("ImageTexture", url=["t.png"])
    s.add_child(ap, pm)
    s.add_child(pm, tx, "baseTexture")            # was impossible before
    xml = s.to_xml()
    assert "baseTexture" in xml
    assert "containerfield" not in validate_semantic(xml)


def test_containerfield_override_rejects_bad_field():
    s = SceneManager()
    pm = s.create_node("PhysicalMaterial")
    tx = s.create_node("ImageTexture")
    try:
        s.add_child(pm, tx, "nonexistentField")
        assert False, "expected SceneError"
    except SceneError:
        pass


# --- Issue #37 #6: serialization must reflect the current tree -------------

def test_removed_child_not_serialized_after_earlier_serialize(sm):
    t = sm.create_node("Transform")
    s = sm.create_node("Shape")
    sm.add_child(t, s)
    assert "<Shape" in sm.to_xml()
    sm.remove_node(s)
    assert "<Shape" not in sm.to_xml()


def test_reparented_child_leaves_old_parent(sm):
    a = sm.create_node("Transform")
    sm.def_node(a, "A")
    b = sm.create_node("Transform")
    sm.def_node(b, "B")
    s = sm.create_node("Shape")
    sm.add_child(a, s)
    sm.to_xml()
    sm.add_child(b, s)
    xml = sm.to_xml()
    assert xml.count("<Shape") == 1


def test_removed_sfnode_child_not_serialized(sm):
    shape = sm.create_node("Shape")
    box = sm.create_node("Box")
    sm.add_child(shape, box)
    assert "<Box" in sm.to_xml()
    sm.remove_node(box)
    assert "<Box" not in sm.to_xml()


def test_references_follow_def_and_disappear_with_subtree(sm):
    group = sm.create_node("Group")
    target = sm.create_node("Transform")
    sm.add_child(group, target)
    sm.def_node(target, "Old")
    clock = sm.create_node("PositionInterpolator")
    sm.def_node(clock, "Track")
    sm.add_route(clock, "value_changed", target, "translation")
    sm.use_node("Old")
    sm.def_node(target, "New")
    xml = sm.to_xml()
    assert "USE='New'" in xml and "toNode='New'" in xml and "Old" not in xml
    sm.set_field(clock, "DEF", "Path")
    assert "fromNode='Path'" in sm.to_xml()
    sm.remove_node(group)
    assert "ROUTE" not in sm.to_xml() and "USE=" not in sm.to_xml()
    assert list(sm._nodes) == [clock]


def test_create_def_and_delete_source(sm):
    a = sm.create_node("TimeSensor", DEF="Clock")
    b = sm.create_node("PositionInterpolator", DEF="Move")
    sm.add_route(a, "fraction_changed", b, "set_fraction")
    sm.remove_node(a)
    assert "ROUTE" not in sm.to_xml()


def test_no_cycles_or_lost_children(sm):
    a, b = sm.create_node("Group"), sm.create_node("Group")
    sm.add_child(a, b)
    before = sm.to_xml()
    for parent in (a, b):
        with pytest.raises(SceneError, match="cycle"):
            sm.add_child(parent, a)
    assert before == sm.to_xml()


def test_invalid_container_is_atomic(sm):
    shape, box = sm.create_node("Shape"), sm.create_node("Box")
    sm.add_child(shape, box)
    other = sm.create_node("Shape")
    before = sm.to_xml()
    with pytest.raises(SceneError):
        sm.add_child(other, box, "appearance")
    assert before == sm.to_xml()
    with pytest.raises(SceneError):
        sm.add_child(shape, sm.create_node("Sphere"))
    with pytest.raises(SceneError):
        sm.add_child(shape, sm.create_node("Material"))


def test_reparent_forgets_previous_container(sm):
    pm, ap = sm.create_node("PhysicalMaterial"), sm.create_node("Appearance")
    tex = sm.create_node("ImageTexture")
    sm.add_child(pm, tex, "normalTexture")
    assert "normalTexture" in sm.to_xml()
    sm.add_child(ap, tex)
    assert "normalTexture" not in sm.to_xml()
    assert "ImageTexture" in sm.to_xml()


def test_secondary_inheritance_and_use_cycle(sm):
    group = sm.create_node("Group", DEF="Parent")
    data = sm.create_node("MetadataString", name="label")
    sm.add_child(group, data, "metadata")
    assert "MetadataString" in sm.to_xml()
    ref = sm.use_node("Parent")
    with pytest.raises(SceneError, match="cycle"):
        sm.add_child(group, ref)
