"""Measure the IndexedFaceSet rule on local Web3D archive ZIPs or trees.

    python -m evaluation.coordindex_archives path/to/X3dExamples*.zip

Reads .x3d members in place. No external resources are resolved or rendered.
Counts diagnostics separately from affected documents and reports parse failures.
"""

import argparse
from collections import Counter
import json
from pathlib import Path
from zipfile import ZipFile

from lxml import etree

from x3d_mcp.validation.semantic import _check_coordindex_health


def documents(path):
    if path.is_dir():
        for scene in sorted(path.rglob("*.x3d")):
            yield str(scene.relative_to(path)), scene.read_bytes()
    elif path.suffix.lower() == ".zip":
        with ZipFile(path) as archive:
            for member in archive.infolist():
                if member.filename.lower().endswith(".x3d"):
                    yield member.filename, archive.read(member)
    else:
        yield path.name, path.read_bytes()


def scan(path, verbose=False, *, large_files=False):
    counts = Counter()
    checks = Counter()
    parser = etree.XMLParser(no_network=True, load_dtd=False, resolve_entities=False,
                             huge_tree=large_files)
    for name, data in documents(path):
        counts["documents"] += 1
        try:
            root = etree.fromstring(data, parser)
        except etree.XMLSyntaxError as exc:
            counts["parse_errors"] += 1
            if verbose:
                print(json.dumps({"file": name, "error": str(exc)}))
            continue
        meshes = sum(1 for el in root.iter("{*}IndexedFaceSet") if not el.get("USE"))
        if not meshes:
            continue
        counts["mesh_documents"] += 1
        counts["meshes"] += meshes
        diagnostics = _check_coordindex_health(root)
        if diagnostics:
            counts["flagged_documents"] += 1
        if any(d.level == "error" for d in diagnostics):
            counts["error_documents"] += 1
        for d in diagnostics:
            checks[d.check] += 1
            if verbose:
                print(json.dumps({"file": name, "level": d.level,
                                  "check": d.check, "message": d.message}))
    return {"archive": path.name, **counts, "diagnostics": dict(checks)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="+", type=Path)
    parser.add_argument("--verbose", action="store_true")
    parser.add_argument("--large-files", action="store_true",
                        help="Allow large XML attributes in trusted local archives only")
    args = parser.parse_args()
    for path in args.paths:
        print(json.dumps(scan(path, args.verbose, large_files=args.large_files)), flush=True)
