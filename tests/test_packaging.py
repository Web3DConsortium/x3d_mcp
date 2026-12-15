"""Packaging checks (issue #37 #1 and #4)."""

import tomllib
from pathlib import Path

from packaging.requirements import Requirement
from packaging.version import Version

ROOT = Path(__file__).resolve().parent.parent
PYPROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text())


def _requirement(name: str) -> Requirement:
    for spec in PYPROJECT["project"]["dependencies"]:
        req = Requirement(spec)
        if req.name == name:
            return req
    raise AssertionError(f"{name} is not a dependency")


def test_mcp_excludes_v2():
    # mcp 2.x removed mcp.server.fastmcp, which every tool module imports.
    spec = _requirement("mcp").specifier
    assert "1.27.1" in spec
    assert "2.0.0" not in spec
    assert "2.3.0" not in spec


def test_schema_files_are_package_data():
    # The validators, X3DUOM, tooltips and ontology loaders all read
    # validation/schemas/ at runtime; without package data an installed
    # wheel fails with "x3d-4.1.xsd: No such file".
    package_data = PYPROJECT.get("tool", {}).get("setuptools", {}).get("package-data", {})
    patterns = package_data.get("x3d_mcp.validation", [])
    assert any(p.startswith("schemas/") for p in patterns), package_data


def test_x3d_supported_versions():
    spec = _requirement("x3d").specifier
    assert "4.0.65.5" not in spec
    assert "4.0.65.8" in spec
    assert "5" not in spec


def test_ci_minimums_match_pyproject():
    minimums = [Requirement(s) for s in (ROOT / "ci/minimum.txt").read_text().splitlines()
                if s and not s.startswith("#")]
    expected = {Requirement(s).name for s in PYPROJECT["project"]["dependencies"]}
    assert {r.name for r in minimums} == expected
    for req in minimums:
        pinned, = req.specifier
        assert pinned.operator == "=="
        lower, = (s for s in _requirement(req.name).specifier if s.operator == ">=")
        assert Version(lower.version) == Version(pinned.version)
