"""Cross-validate X3D Ontology containment answers against the XSD.

For each ontology-predicted (parent, field, child) triple, generate a
minimal X3D document placing the child under the parent (with the
admitting field as containerField when it is not the child's default)
and validate it against the bundled X3D 4.1 XSD. Also run negative
controls: (parent, child) pairs the ontology does NOT predict, to see
whether the XSD rejects them.

This measures how the two spec artifacts agree, and quantifies the
"ontology answers are advisory" caveat in both directions.
"""

import argparse
from collections import Counter
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))


from x3d_mcp.validation.validate import validate_xml
from x3d_mcp.x3d_utils.ontology import ONTOLOGY_PATHS, OntologyVersion, get_ontology
from x3d_mcp.x3d_utils.x3duom import get_x3duom


# Wrapper context needed to legally place a parent node under Scene,
# keyed by the parent's own default containerField. Without this, a
# geometry-node parent (say IndexedFaceSet) is itself rejected under
# Scene and the child placement is never exercised.
_WRAP = {
    "geometry": ("<Shape>", "</Shape>"),
    "appearance": ("<Shape>", "</Shape>"),
    "material": ("<Shape><Appearance>", "</Appearance></Shape>"),
    "texture": ("<Shape><Appearance>", "</Appearance></Shape>"),
    "coord": ("<Shape><IndexedFaceSet>", "</IndexedFaceSet></Shape>"),
    "color": ("<Shape><IndexedFaceSet>", "</IndexedFaceSet></Shape>"),
    "normal": ("<Shape><IndexedFaceSet>", "</IndexedFaceSet></Shape>"),
    "texCoord": ("<Shape><IndexedFaceSet>", "</IndexedFaceSet></Shape>"),
    "layers": ("<LayerSet>", "</LayerSet>"),
    "emitter": ("<ParticleSystem>", "</ParticleSystem>"),
    "physics": ("<ParticleSystem>", "</ParticleSystem>"),
    "joints": ("<HAnimHumanoid>", "</HAnimHumanoid>"),
    "segments": ("<HAnimHumanoid>", "</HAnimHumanoid>"),
    "trimmingContour": ("<Shape><NurbsTrimmedSurface>",
                        "</NurbsTrimmedSurface></Shape>"),
}


def minimal_doc(parent: str, child: str, container_field: str | None,
                parent_cf: str | None) -> str:
    cf = f" containerField='{container_field}'" if container_field else ""
    pre, post = _WRAP.get(parent_cf or "children", ("", ""))
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<X3D profile='Full' version='4.1'>
  <Scene>
    {pre}<{parent}>
      <{child}{cf}/>
    </{parent}>{post}
  </Scene>
</X3D>"""


def main(child_types: list[str], ontology_version: OntologyVersion = "4.0"):
    onto = get_ontology(ontology_version)
    print(f"Ontology {ontology_version} ({len(onto.graph)} triples) vs XSD 4.1")
    totals = Counter()
    uom = get_x3duom()
    nodes = uom.get_concrete_nodes()

    for child in child_types:
        default_cf = nodes.get(child, {}).get("containerField")
        rows = onto.node_parents(child)
        predicted = [(r["parent"], r["field"]) for r in rows
                     if r["parent"] in nodes]  # concrete parents only

        agree, disagree, results, inconclusive = 0, 0, [], []
        for parent, field in predicted:
            # containerField attribute: the ontology's admitting field name,
            # stripping the has* accessor prefix used by some properties
            cf = field
            if cf.startswith("has"):
                cf = cf[3:4].lower() + cf[4:]
            cf_attr = None if cf == default_cf else cf
            parent_cf = nodes.get(parent, {}).get("containerField")
            doc = minimal_doc(parent, child, cf_attr, parent_cf)
            v = validate_xml(doc)
            ok = v["valid"]
            # The child is on line 5. An invalid wrapper, unrelated required
            # attribute or missing descendant cannot establish a placement error.
            if not ok and not any(
                error.startswith(f"Line 5: Element '{child}'") and
                ("not expected" in error or "attribute 'containerField'" in error)
                for error in v["errors"]
            ):
                inconclusive.append((parent, field, v["errors"][0][:80]))
                continue
            agree += ok
            disagree += not ok
            if not ok:
                results.append((parent, field, v["errors"][0][:90]))

        print(f"\n=== child: {child} (default containerField: {default_cf}) ===")
        print(f"ontology-predicted parent/field pairs: {len(predicted)}")
        print(f"  XSD agrees (validates):   {agree}")
        print(f"  XSD disagrees (rejects):  {disagree}")
        print(f"  harness-inconclusive:     {len(inconclusive)}")
        seen = set()
        for parent, field, err in results:
            if parent in seen:
                continue
            seen.add(parent)
            print(f"    REJECTED {parent} via {field}")

        # Negative controls: parents the ontology did not predict
        controls = ["Material", "Appearance", "Box", "TimeSensor",
                    "Viewpoint", "Color"]
        controls = [c for c in controls
                    if c in nodes and c not in {p for p, _ in predicted}]
        false_accepts = []
        for parent in controls:
            parent_cf = nodes.get(parent, {}).get("containerField")
            doc = minimal_doc(parent, child, None, parent_cf)
            if validate_xml(doc)["valid"]:
                false_accepts.append(parent)
        print(f"  negative controls tested: {len(controls)}, "
              f"accepted: {false_accepts or 'none'}")
        totals.update(predicted=len(predicted), accepted=agree, rejected=disagree,
                      inconclusive=len(inconclusive), controls=len(controls),
                      controls_accepted=len(false_accepts))
    print(f"\nOntology {ontology_version}, {len(child_types)} child types")
    print("  " + ", ".join(f"{name}={value}" for name, value in totals.items()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ontology-version", choices=[*ONTOLOGY_PATHS, "both"], default="4.0")
    parser.add_argument("--all", action="store_true", help="Check every concrete X3DUOM node")
    parser.add_argument("types", nargs="*", help="Specific child node types to check")
    args = parser.parse_args()
    if args.all and args.types:
        parser.error("Choose --all or name specific child node types")
    types = args.types or ["Sphere", "Material", "Appearance",
                           "PointLight", "TimeSensor", "Coordinate"]
    if args.all:
        types = sorted(get_x3duom().get_concrete_nodes())
    versions = ONTOLOGY_PATHS if args.ontology_version == "both" else [args.ontology_version]
    for version in versions:
        main(types, version)
