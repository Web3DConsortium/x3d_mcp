"""Check a staged distribution and optionally compare it with an index.

Run after 'python -m build'. This command never uploads a file.
"""

import argparse
from email.parser import BytesParser
from hashlib import sha256
import json
from pathlib import Path
import tarfile
import tomllib
from urllib.request import urlopen
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]


def require(ok, message):
    if not ok:
        raise ValueError(message)


def check_manifest(project, server, description):
    """Check the fields shared by the registry, the package and the entry point."""
    name, version = project["name"], project["version"]
    require(name in project["scripts"], "uvx needs an executable matching the package name")
    require(server["version"] == version, "server.json version differs from pyproject.toml")
    require(server["repository"]["url"] == project["urls"]["Homepage"], "Wrong source repository")
    require(server["name"] == f"io.github.Web3DConsortium/{name}", "Wrong registry namespace")
    require(f"<!-- mcp-name: {server['name']} -->" in description, "Missing PyPI ownership marker")
    require(not server.get("remotes"), "No public endpoint is offered")
    package, = server["packages"]
    require(package["registryType"] == "pypi" and package["identifier"] == name,
            "Registry package does not match the distribution")
    require(package["version"] == version, "Registry package version mismatch")
    require(package["transport"]["type"] == "stdio" and package["runtimeHint"] == "uvx",
            "Expected a local uvx launch")


def distribution_files(dist, stem):
    wheel = dist / f"{stem}-py3-none-any.whl"
    source = dist / f"{stem}.tar.gz"
    # uv build creates a .gitignore in its output directory.
    files = set(dist.iterdir()) - {dist / ".gitignore"}
    require(files == {source, wheel}, "Expected exactly the current wheel and sdist")
    return wheel, source


def check_dist(dist, index=None):
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    server = json.loads((ROOT / "server.json").read_text())
    version = project["version"]
    stem = project["name"].replace("-", "_") + "-" + version
    wheel, source = distribution_files(dist, stem)
    license_bytes = (ROOT / "LICENSE").read_bytes()
    with ZipFile(wheel) as z:
        metadata = BytesParser().parsebytes(z.read(f"{stem}.dist-info/METADATA"))
        require(metadata["Name"] == project["name"] and metadata["Version"] == version,
                "Wrong wheel metadata")
        require(z.read(f"{stem}.dist-info/licenses/LICENSE") == license_bytes, "Wrong license")
        check_manifest(project, server, metadata.get_payload(decode=True).decode())
        for asset in (ROOT / "src/x3d_mcp/validation/schemas").iterdir():
            if asset.is_file() and not asset.name.startswith("."):
                require(z.read(asset.relative_to(ROOT / "src").as_posix()) == asset.read_bytes(),
                        f"Stale asset {asset.name}")
        for name in ("archives.json", "examples.jsonl.gz"):
            path = f"x3d_mcp/data/{name}"
            require(z.read(path) == (ROOT / "src" / path).read_bytes(), f"Stale {name}")
    with tarfile.open(source) as tar:
        for path in ("LICENSE", "PYPI.md", "server.json", "pyproject.toml"):
            require(tar.extractfile(f"{stem}/{path}").read() == (ROOT / path).read_bytes(),
                    f"Wrong sdist file {path}")
    hashes = {file.name: sha256(file.read_bytes()).hexdigest() for file in (source, wheel)}
    if index:
        require(index in ("test.pypi.org", "pypi.org"), "Unknown index")
        with urlopen(f"https://{index}/pypi/{project['name']}/{version}/json", timeout=20) as response:
            actual = {item["filename"]: item["digests"]["sha256"]
                      for item in json.load(response)["urls"] if not item["yanked"]}
        require(hashes == actual, f"{index} files differ from the staged release")
    for name, digest in hashes.items():
        print(f"{digest}  {name}")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--dist", type=Path, default=ROOT / "dist")
    cli.add_argument("--index", choices=["test.pypi.org", "pypi.org"])
    args = cli.parse_args()
    check_dist(args.dist, args.index)
