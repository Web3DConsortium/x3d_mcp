"""Bundled Web3D files match their pinned digests. No test here uses the network."""

from hashlib import sha256
import json
from pathlib import Path

import pytest

from ci import check_web3d_sources as sources
from ci.check_web3d_sources import (FetchError, Fetched, ManifestError, Result, apply_update,
                                    check_response, load_manifest, parse_last_modified,
                                    read_pin, rewrite_pin, summary_markdown, validate_manifest)

ROOT = Path(__file__).resolve().parents[1]
SCHEMAS = ROOT / "src/x3d_mcp/validation/schemas"
MANIFEST = load_manifest(ROOT / "ci/web3d_sources.json")
OLD, NEW = "a" * 64, "b" * 64


@pytest.mark.parametrize("entry", MANIFEST["files"], ids=lambda e: Path(e["path"]).name)
def test_bundled_bytes_match_manifest(entry):
    data = (ROOT / entry["path"]).read_bytes()
    assert sha256(data).hexdigest() == entry["sha256"], (
        f"{entry['path']} differs from the reviewed copy of {entry['url']}. "
        "Refresh it with ci/check_web3d_sources.py --update instead of editing it.")


def test_every_bundled_schema_file_has_a_source():
    listed = {entry["path"] for entry in MANIFEST["files"]}
    local = {item["path"] for item in MANIFEST["local_only"]}
    bundled = {p.relative_to(ROOT).as_posix() for p in SCHEMAS.iterdir()
               if p.is_file() and not p.name.startswith(".")}
    assert bundled - listed - local == set(), "add these files to ci/web3d_sources.json"
    assert local <= bundled, "local_only lists a file that is not bundled"


def test_pinned_constants_match_manifest():
    for entry in MANIFEST["files"]:
        for pin in entry.get("pins", []):
            text = (ROOT / pin["file"]).read_text(encoding="utf-8")
            assert read_pin(text, pin["name"]) == entry["sha256"], pin


def test_web3d_files_come_from_web3d_org():
    for entry in MANIFEST["files"]:
        host = entry["url"].split("/")[2]
        assert host == "www.web3d.org" or Path(entry["path"]).name == "xmldsig-core-schema.xsd", entry


def entry(path="schemas/a.xsd", digest=OLD, **extra):
    return {"path": path, "url": f"https://www.web3d.org/specifications/{Path(path).name}",
            "sha256": digest, "last_modified": None, **extra}


def test_reject_inconsistent_manifests():
    with pytest.raises(ManifestError, match="twice"):
        validate_manifest({"files": [entry(), entry()]})
    with pytest.raises(ManifestError, match="https"):
        validate_manifest({"files": [dict(entry(), url="http://www.web3d.org/a.xsd")]})
    with pytest.raises(ManifestError, match="relative"):
        validate_manifest({"files": [entry("../a.xsd")]})
    with pytest.raises(ManifestError, match="pin"):
        validate_manifest({"files": [entry(pins=[{"file": "tidy.py", "name": "not valid"}])]})
    with pytest.raises(ManifestError, match="local_only"):
        validate_manifest({"files": [entry()], "local_only": [{"path": "schemas/a.xsd", "reason": "x"}]})


def test_update_changes_only_changed_entries():
    manifest = {"files": [entry("schemas/a.xsd"), entry("schemas/b.xsd", NEW)]}
    data = b"<schema/>"
    results = [Result(manifest["files"][0], "changed", b"old", Fetched(data, "2026-12-16T18:37:01Z")),
               Result(manifest["files"][1], "failed", b"", error="HTTP 503")]
    updated = apply_update(manifest, results)
    assert updated["files"][0]["sha256"] == sha256(data).hexdigest()
    assert updated["files"][0]["last_modified"] == "2026-12-16T18:37:01Z"
    assert updated["files"][1] == manifest["files"][1]
    assert manifest["files"][0]["sha256"] == OLD


def test_rewrite_pin_plain_and_annotated():
    text = f'"""Doc."""\n\nSTYLESHEET_SHA256 = "{OLD}"\nOTHER_SHA256 = "{OLD}"\n'
    result = rewrite_pin(text, "STYLESHEET_SHA256", NEW)
    assert result == text.replace(f'STYLESHEET_SHA256 = "{OLD}"', f'STYLESHEET_SHA256 = "{NEW}"')
    annotated = f"STYLESHEET_SHA256: str = '{OLD}'  # pinned\n"
    assert rewrite_pin(annotated, "STYLESHEET_SHA256", NEW) == annotated.replace(OLD, NEW)


def test_rewrite_pin_requires_exactly_one_assignment():
    with pytest.raises(ManifestError, match="found 0"):
        rewrite_pin('NAME = "short"\n', "NAME", NEW)
    with pytest.raises(ManifestError, match="found 0"):
        rewrite_pin(f'    NAME = "{OLD}"\n', "NAME", NEW)  # not module level
    with pytest.raises(ManifestError, match="found 2"):
        rewrite_pin(f'NAME = "{OLD}"\nNAME = "{OLD}"\n', "NAME", NEW)
    with pytest.raises(ManifestError, match="SHA-256"):
        rewrite_pin(f'NAME = "{OLD}"\n', "NAME", "xyz")


@pytest.mark.parametrize("status, headers, body, message", [
    (404, {}, b"<x/>", "HTTP 404"),
    (200, {"Content-Type": "text/html; charset=utf-8"}, b"<x/>", "HTML"),
    (200, {}, b"\n<!DOCTYPE html>\n<html><body>Not found</body></html>", "HTML"),
    (200, {}, b'<?xml version="1.0"?>\n<!-- moved --><html lang="en">', "HTML"),
    (200, {}, b"", "empty"),
    (200, {"Content-Length": "100"}, b"<x/>", "truncated"),
    (200, {}, b"<schema><element></schema>", "well-formed"),
])
def test_refuse_unusable_responses(status, headers, body, message):
    with pytest.raises(FetchError, match=message):
        check_response("https://www.web3d.org/specifications/x3d-4.1.xsd", status, headers, body)


def test_accept_dtd_and_xml_with_doctype():
    check_response("https://www.web3d.org/specifications/x3d-4.1.dtd", 200,
                   {"Content-Type": "application/xml-dtd", "Content-Length": "16"}, b"<!ENTITY % a ''>")
    check_response("https://www.w3.org/TR/xmldsig-core-schema.xsd", 200, {},
                   b'<!DOCTYPE schema [<!ENTITY dsig "x">]><schema/>')


def test_parse_last_modified():
    assert parse_last_modified("Wed, 16 Dec 2026 18:37:01 GMT") == "2026-12-16T18:37:01Z"
    assert parse_last_modified(None) is None
    assert parse_last_modified("yesterday") is None


@pytest.fixture
def repo(tmp_path):
    """A repository with one pinned XSD, one unchanged file and one that cannot be fetched."""
    files = {"schemas/a.xsd": b"<a/>\n", "schemas/b.json": b"{}\n", "schemas/c.dtd": b"<!-- c -->\n"}
    for path, data in files.items():
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_bytes(data)
    digest = {p: sha256(d).hexdigest() for p, d in files.items()}
    (tmp_path / "tidy.py").write_text(f'STYLESHEET_SHA256 = "{digest["schemas/a.xsd"]}"\n')
    manifest = {"local_only": [], "files": [
        entry("schemas/a.xsd", digest["schemas/a.xsd"], pins=[{"file": "tidy.py", "name": "STYLESHEET_SHA256"}]),
        entry("schemas/b.json", digest["schemas/b.json"]),
        entry("schemas/c.dtd", digest["schemas/c.dtd"])]}
    (tmp_path / "manifest.json").write_text(json.dumps(manifest))
    return tmp_path


def serve(responses):
    def fetch(url):
        response = responses[Path(url).name]
        if isinstance(response, Exception):
            raise response
        return Fetched(response, "2026-12-16T18:37:01Z")
    return fetch


def run(repo, *args, fetch):
    return sources.main(["--manifest", str(repo / "manifest.json"), *args], fetch=fetch, root=repo)


def test_report_only_changes_nothing(repo, monkeypatch, capsys):
    output = repo / "github_output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    before = {p: p.read_bytes() for p in repo.rglob("*") if p.is_file()}
    fetch = serve({"a.xsd": b"<a>\n</a>\n", "b.json": b"{}\n", "c.dtd": FetchError("HTTP 503")})
    assert run(repo, fetch=fetch) == 0
    assert {p: p.read_bytes() for p in repo.rglob("*") if p.is_file() and p != output} == before
    assert output.read_text() == "changed=true\n"
    table = capsys.readouterr().out
    assert "a.xsd   changed" in table and "b.json  same" in table and "c.dtd   fetch failed  HTTP 503" in table


def test_update_rewrites_file_manifest_and_pin(repo, monkeypatch):
    output = repo / "github_output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    new = b"<a>\n  <b/>\n</a>\n"
    fetch = serve({"a.xsd": new, "b.json": b"{}\n", "c.dtd": FetchError("network error: timed out")})
    assert run(repo, "--update", "--summary", str(repo / "summary.md"), fetch=fetch) == 0
    digest = sha256(new).hexdigest()
    assert (repo / "schemas/a.xsd").read_bytes() == new
    assert (repo / "tidy.py").read_text() == f'STYLESHEET_SHA256 = "{digest}"\n'
    manifest = json.loads((repo / "manifest.json").read_text())
    assert manifest["files"][0]["sha256"] == digest
    assert manifest["files"][0]["last_modified"] == "2026-12-16T18:37:01Z"
    assert manifest["files"][2]["sha256"] == sha256(b"<!-- c -->\n").hexdigest()
    assert not list(repo.rglob("*.tmp"))
    summary = (repo / "summary.md").read_text()
    assert "1 of 3 files differ" in summary and "| 5 → 16 |" in summary and "+3 −1" in summary
    assert "`STYLESHEET_SHA256` in `tidy.py`" in summary and "timed out" in summary
    assert output.read_text() == "changed=true\n"
    # A second run finds nothing to do.
    assert run(repo, "--update", fetch=fetch) == 0
    assert output.read_text() == "changed=true\nchanged=false\n"


def test_missing_pin_aborts_before_any_write(repo):
    (repo / "tidy.py").write_text("# the constant was renamed\n")
    before = {p: p.read_bytes() for p in repo.rglob("*") if p.is_file()}
    fetch = serve({"a.xsd": b"<a>new</a>", "b.json": b"{}\n", "c.dtd": b"<!-- c -->\n"})
    with pytest.raises(ManifestError, match="STYLESHEET_SHA256"):
        run(repo, "--update", fetch=fetch)
    assert {p: p.read_bytes() for p in repo.rglob("*") if p.is_file()} == before


def test_summary_without_changes():
    results = [Result(entry(), "same", b"<a/>", Fetched(b"<a/>", None))]
    assert "No bundled file differs" in summary_markdown(results)
