"""Local ZIP fixtures for the Example Archives snapshot builder."""

from collections import Counter
import gzip
from hashlib import sha256
import json
from zipfile import ZipFile

from lxml import etree
import pytest

from dataset import build_archives as builder
from dataset.export_archives import export_archives


def scene(title="Test", shape="Sphere", *, license_text=None):
    license_tag = f'<meta name="license" content="{license_text}"/>' if license_text else ""
    return f"""<X3D profile="Immersive" version="4.0">
    <head><meta name="title" content="{title}"/>
          <meta name="creator" content="Contributor &lt;test@example.org&gt;"/>
          {license_tag}</head>
    <Scene><Shape><{shape}/></Shape></Scene></X3D>""".encode()


def archive(folder, collection, members):
    path = folder / f"X3dExamples{collection}.zip"
    with ZipFile(path, "w") as z:
        for name, data in members:
            z.writestr(f"{builder.PREFIX}{collection}/{name}", data)
    return path


def records(folder):
    with gzip.open(folder / "examples.jsonl.gz", "rb") as f:
        return [json.loads(line) for line in f]


def test_builder_preserves_source_attribution_and_links_only_present_encodings(tmp_path):
    xml = scene("Red sphere", license_text="../license.html")
    path = archive(tmp_path, "Basic", [
        ("Shapes/Red (1).x3d", xml), ("Shapes/Red (1).html", b"Documentation"),
        ("Shapes/Red (1).py", b'raise Exception("Never execute me")'),
        ("Shapes/Red (1).ttl", b""), ("Shapes/Red (1).other.json", b"{}"),
    ])
    target = tmp_path / "snapshot"
    summary = builder.build([path], target, "snapshot-1")
    row, = records(target)
    stem = builder.BASE + "Basic/Shapes/Red%20%281%29"
    assert row["source_path"] == builder.PREFIX + "Basic/Shapes/Red (1).x3d"
    assert row["source_url"] == stem + ".x3d"
    assert row["documentation_url"] == stem + ".html"
    assert row["encodings"] == {"xml": stem + ".x3d", "python": stem + ".py"}
    assert row["title"] == "Red sphere" and row["catalogued"]
    assert row["sha256"] == sha256(xml).hexdigest()
    assert row["creators"] == ["Contributor"]
    assert row["license"] == builder.BASE + "Basic/license.html"
    assert row["metadata_gaps"] == ["description", "identifier"]
    assert row["components"] == ["Geometry3D", "Shape"]
    assert row["nodes"] == ["Shape", "Sphere"]
    assert row["validation"]["schema"] == "pass"
    assert row["validation"]["semantic"] == "info"
    assert row["validation"]["semantic_codes"] == ["no-viewpoint", "shape-no-appearance"]
    assert row["validation"]["python_build"] == row["validation"]["python_self_test"] == "not_run"
    assert summary["collections"][0]["archive_version"] == row["archive_version"]
    assert summary["collections"][0]["archive_url"].endswith("/X3dExamplesBasic.zip")
    assert summary["jsonl_sha256"] == sha256(gzip.decompress(
        (target / "examples.jsonl.gz").read_bytes())).hexdigest()
    assert set(export_archives(tmp_path / "out", target)["export_files"]) == {
        "train.jsonl", "validation.jsonl", "test.jsonl", "qa.json",
    }


def test_builder_classifies_parse_failures_separately_from_xsd_failures(tmp_path):
    path = archive(tmp_path, "Basic", [
        ("Invalid.x3d", b"<broken>"), ("Empty.x3d", b"<X3D/>"),
        ("Other.x3d", b"<other><Scene/></other>"), ("Unknown.x3d", scene(shape="MadeUp")),
        ("Minimal.x3d", b'<X3D version="4.0" profile="Interchange"><Scene/></X3D>'),
    ])
    target = tmp_path / "data"
    summary = builder.build([path], target, "snapshot-2")
    assert summary["record_count"] == 2
    collection, = summary["collections"]
    assert collection["xml_members"] == 5
    assert Counter(r["reason"] for r in collection["excluded"]) == {
        "xml_parse": 1, "missing_scene": 2,
    }
    minimal, unknown = records(target)
    assert minimal["title"] == "Minimal.x3d" and minimal["description"] == ""
    assert minimal["license"] is None and minimal["license_references"] == []
    assert minimal["documentation_url"] is None and not minimal["catalogued"]
    assert unknown["validation"]["schema"] == "fail"
    assert unknown["validation"]["schema_codes"]


def test_engine_errors_are_not_scene_rejections(monkeypatch, tmp_path):
    class Inconclusive:
        def validate(self, root):
            raise etree.XMLSchemaValidateError("engine error")

    monkeypatch.setattr(builder, "_get_schema", Inconclusive)
    path = archive(tmp_path, "Basic", [("One.x3d", scene())])
    builder.build([path], tmp_path, "snapshot")
    row, = records(tmp_path)
    assert row["validation"]["schema"] == "not_run"
    assert row["validation"]["schema_codes"] == ["validator_error"]


def test_snapshot_and_splits_do_not_depend_on_input_order(tmp_path):
    a = [("First.x3d", scene()), ("Renamed.x3d", scene("Different heading")),
         ("Fold/First.x3d", scene("Same stem", "Box"))]
    b = [("Copy.x3d", scene()), ("tiles/West.x3d", scene("A", "Cone")),
         ("tiles/East.x3d", scene("B", "Cylinder"))]
    original = archive(tmp_path, "Basic", a)
    other = archive(tmp_path, "ConformanceNist", b)
    one, two = tmp_path / "one", tmp_path / "two"
    builder.build([original, other], one, "v1")
    archive(tmp_path, "Basic", reversed(a))
    builder.build([other, original], two, "v1")
    for f in ("archives.json", "examples.jsonl.gz"):
        assert (one / f).read_bytes() == (two / f).read_bytes()
    assert sorted(Counter(r["group_id"] for r in records(one)).values()) == [2, 4]
    assert len({(r["group_id"], r["split"]) for r in records(one)}) == 2


def test_structural_patterns_require_connected_routes():
    xml = etree.fromstring(b"""<Scene>
        <Transform><Transform DEF="Target"/></Transform>
        <TimeSensor DEF="Clock"/><PositionInterpolator DEF="Move"/>
        <ROUTE fromNode="Clock" fromField="fraction_changed" toNode="Move" toField="set_fraction"/>
        <ROUTE fromNode="Move" fromField="value_changed" toNode="Target" toField="translation"/>
        <Shape><IndexedFaceSet/></Shape>
        <MetadataSet/><Transform USE="Target"/>
    </Scene>""")
    names = builder._features(xml)[2]
    assert names == ["animation-chain", "def-use", "event-routing", "indexed-mesh",
                     "interpolator", "nested-transforms", "typed-metadata"]
    xml.find("ROUTE").set("toNode", "Disconnected")
    assert "animation-chain" not in builder._features(xml)[2]


@pytest.mark.parametrize("member", ["../Other/Bad.x3d", "Bad//Scene.x3d", "Bad\\Scene.x3d"])
def test_unexpected_paths_are_rejected(tmp_path, member):
    path = archive(tmp_path, "Basic", [(member, scene())])
    with pytest.raises(ValueError, match="Unexpected XML member"):
        builder.build([path], tmp_path, "v1")


def test_reject_duplicate_archives(tmp_path):
    path = archive(tmp_path, "Basic", [("One.x3d", scene())])
    with pytest.raises(ValueError, match="Duplicate archive"):
        builder.build([path, path], tmp_path, "v1")


def test_semantic_issue_is_distinct_from_schema_failure(tmp_path):
    xml = b"""<X3D profile="Immersive" version="4.0"><Scene>
    <Viewpoint/><Shape><IndexedFaceSet coordIndex="0 1 3 -1">
    <Coordinate point="0 0 0 1 0 0 0 1 0"/></IndexedFaceSet></Shape>
    </Scene></X3D>"""
    path = archive(tmp_path, "Basic", [("Mesh.x3d", xml)])
    builder.build([path], tmp_path, "v1")
    row, = records(tmp_path)
    assert row["validation"]["schema"] == "pass"
    assert row["validation"]["semantic"] == "error"
    assert "coordindex-out-of-range" in row["validation"]["semantic_codes"]
