"""Consistency checks that run without an index account or network."""

import json
from pathlib import Path
import tomllib

import pytest

from ci.check_release import check_manifest, distribution_files

ROOT = Path(__file__).resolve().parents[1]
PROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
DESCRIPTION = (ROOT / PROJECT["readme"]).read_text()


def manifest():
    return json.loads((ROOT / "server.json").read_text())


def test_registry_package_matches_local_release():
    check_manifest(PROJECT, manifest(), DESCRIPTION)


def test_reject_inconsistent_package_version():
    server = manifest()
    server["packages"][0]["version"] = "0.0.0"
    with pytest.raises(ValueError, match="version"):
        check_manifest(PROJECT, server, DESCRIPTION)


def test_require_pypi_ownership_marker():
    with pytest.raises(ValueError, match="marker"):
        check_manifest(PROJECT, manifest(), "")


def test_reject_unintended_hosted_service():
    with pytest.raises(ValueError, match="endpoint"):
        check_manifest(PROJECT, dict(manifest(), remotes=[{"type": "sse"}]), DESCRIPTION)


def test_uv_build_output_and_stale_distributions(tmp_path):
    stem = "example-1.0"
    wheel = tmp_path / f"{stem}-py3-none-any.whl"
    source = tmp_path / f"{stem}.tar.gz"
    for item in (tmp_path / ".gitignore", wheel, source):
        item.touch()
    assert distribution_files(tmp_path, stem) == (wheel, source)
    (tmp_path / "example-0.9.tar.gz").touch()
    with pytest.raises(ValueError, match="exactly"):
        distribution_files(tmp_path, stem)
