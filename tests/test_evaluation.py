"""Regression tests for the semantic coverage measurements."""
from zipfile import ZipFile

from evaluation.ablation_matrix import DOC, level4
from evaluation.coordindex_archives import scan


def test_ablation_ignores_info_only_reports():
    assert not level4(DOC.format(body="<Shape><Box/></Shape>"))
    assert level4(DOC.format(body="<Shape/>"))
    assert not level4(DOC.format(body="<Shape><Sphere radius='big'/></Shape>"))


def test_archive_scan_keeps_parse_failures_separate(tmp_path):
    path = tmp_path / "collection.zip"
    with ZipFile(path, "w") as archive:
        archive.writestr("no-geometry.x3d", DOC.format(body="<Group/>"))
        archive.writestr("bad.xml", "not an X3D member")
        archive.writestr("broken.x3d", "?<X3D/>")
        archive.writestr("example.x3d", DOC.format(body="""
            <Shape><IndexedFaceSet coordIndex="0 1 3 -1">
              <Coordinate point="0 0 0 1 0 0 0 1 0"/>
            </IndexedFaceSet></Shape>"""))
    result = scan(path)
    assert result["documents"] == 3
    assert result["parse_errors"] == 1
    assert result["mesh_documents"] == result["meshes"] == 1
    assert result["error_documents"] == 1
    assert result["diagnostics"] == {"coordindex-out-of-range": 1}
