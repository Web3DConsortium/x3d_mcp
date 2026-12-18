"""X3D validation pipeline.

Validates X3D content against the X3D 4.1 XSD schema using lxml,
and X3D JSON content against the Web3D Consortium X3D 4.0 JSON Schema
using jsonschema (Draft 2020-12).
"""

import json
import re
from functools import lru_cache
from pathlib import Path
from lxml import etree
from jsonschema import Draft202012Validator


SCHEMAS_DIR = Path(__file__).resolve().parent / "schemas"
XSD_PATH = SCHEMAS_DIR / "x3d-4.1.xsd"
JSON_SCHEMA_PATH = SCHEMAS_DIR / "x3d-4.0-JSONSchema.json"

# XSI namespace attribute that x3d.py adds -- must be stripped before validation
XSI_NS = "http://www.w3.org/2001/XMLSchema-instance"

# The published X3D schemas import the W3C XML Signature schema by URL. The
# bundled files are unmodified web3d.org copies, so map those URLs to the
# bundled W3C copy here instead of editing the schemas. The undated URL and
# the 2002 Recommendation differ only in a revision comment.
BUNDLED_IMPORTS = {
    f"{scheme}://www.w3.org/TR/{path}/xmldsig-core-schema.xsd": "xmldsig-core-schema.xsd"
    for scheme in ("http", "https")
    for path in ("xmldsig-core", "2002/REC-xmldsig-core-20020212")
}

_schema = None


class _BundledImports(etree.Resolver):
    def resolve(self, url, public_id, context):
        name = BUNDLED_IMPORTS.get(url)
        return self.resolve_filename(str(SCHEMAS_DIR / name), context) if name else None


def _get_schema() -> etree.XMLSchema:
    """Load and cache the X3D 4.1 XSD schema without network access."""
    global _schema
    if _schema is not None:
        return _schema
    # Relative includes resolve against the schemas directory.
    parser = etree.XMLParser(no_network=True)
    parser.resolvers.add(_BundledImports())
    schema_doc = etree.parse(str(XSD_PATH), parser)
    _schema = etree.XMLSchema(schema_doc)
    return _schema


def _strip_xsi(root: etree._Element) -> None:
    """Remove xsi namespace attributes that x3d.py injects."""
    for attr in list(root.attrib):
        # Accept older exports that used https in this namespace as well.
        if attr.startswith(("{" + XSI_NS + "}", "{https://www.w3.org/2001/XMLSchema-instance}")):
            del root.attrib[attr]


def validate_xml(xml_string: str) -> dict:
    """Validate X3D XML content against the XSD schema.

    Return valid and errors, with optional notes for diagnostic retries.
    Only a complete validation of the original document can return valid=True.
    """
    # Step 1: Parse XML (well-formedness)
    try:
        doc = etree.fromstring(xml_string.encode("utf-8"))
    except etree.XMLSyntaxError as e:
        return {"valid": False, "errors": [f"XML parse error: {e}"]}

    # Step 2: Strip xsi attributes that x3d.py adds
    _strip_xsi(doc)

    # Step 3: Validate against XSD
    schema = _get_schema()
    try:
        valid, errors = _xsd_check(schema, doc)
    except etree.XMLSchemaValidateError as exc:
        return _validate_long_lists_in_pieces(schema, doc, exc)

    return {"valid": valid, "errors": errors}


def _xsd_check(schema: etree.XMLSchema, doc: etree._Element) -> tuple[bool, list[str]]:
    valid = schema.validate(doc)
    errors = [] if valid else [f"Line {e.line}: {e.message}" for e in schema.error_log]
    return valid, errors


# Only MFColor / MFColorRGBA fields in the bundled XSD. Arbitrary numeric
# attributes can contain e.g. 9- or 16-value matrices or an image header.
_COLOR_FIELDS = {
    "Color": ("color",),
    "ColorRGBA": ("color",),
    "ColorInterpolator": ("keyValue",),
    "Background": ("groundColor", "skyColor"),
    "TextureBackground": ("groundColor", "skyColor"),
}
_LIST_PIECE = 12  # Whole RGB triples and RGBA quadruples.
_MAX_PROBES = 1024  # Bound the extra XSD calls across the entire document.
_LONG_LIST = 3 * _LIST_PIECE
_NUMBER_TOKEN = re.compile(r"[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?,?")


def _validate_long_lists_in_pieces(schema, doc, exc) -> dict:
    """Retry XSD validation after libxml2 raises an internal error.

    libxml2's regex engine can raise "Internal error in XML Schema validation"
    instead of reporting a pattern mismatch deep inside a long list value. The
    X3D 4.1 SFColor pattern rejects in-range values in scientific notation with
    a mantissa above 1, such as 7.89723e-005; when one follows about 15 colors
    in an MFColor list, libxml2 fails (NIST ColorInterpolator/keys1000.x3d).

    Check long color fields in pieces, then check the original structure with
    those fields shortened. This can recover useful diagnostics, but only a
    successful check of the original document can certify it as valid.
    """
    could_not_run = {"valid": False, "errors": [
        f"Schema validation could not run: libxml2 raised '{exc}'. "
        "The document was not checked against the XSD."]}
    long_values = []
    for el in doc.iter():
        for name in _COLOR_FIELDS.get(el.tag, ()):
            value = el.get(name, "")
            tokens = value.split()
            if len(tokens) > _LONG_LIST and all(_NUMBER_TOKEN.fullmatch(t) for t in tokens):
                long_values.append((el, name, value, tokens))
    if not long_values:
        return could_not_run

    errors: list[str] = []
    remaining = _MAX_PROBES
    limited = False
    try:
        for el, name, _, tokens in long_values:
            if limited:
                break
            # These are global XSD elements. Probing Color directly under Scene
            # would skip its attributes because the parent is illegal there.
            probe = etree.Element(el.tag)
            for start in range(0, len(tokens), _LIST_PIECE):
                if not remaining:
                    limited = True
                    break
                remaining -= 1
                probe.set(name, " ".join(tokens[start:start + _LIST_PIECE]))
                schema.validate(probe)
                for entry in schema.error_log:
                    if f"attribute '{name}'" in entry.message:
                        errors.append(f"Line {el.sourceline}: {entry.message}")
        for el, name, _, tokens in long_values:
            el.set(name, " ".join(tokens[:_LIST_PIECE]))
        _, rest = _xsd_check(schema, doc)
        errors.extend(e for e in rest if e not in errors)
    except etree.XMLSchemaValidateError:
        return {"valid": False, "errors": could_not_run["errors"] + errors}
    finally:
        for el, name, value, _ in long_values:
            el.set(name, value)

    names = sorted({f"{el.tag}.{name}" for el, name, _, _ in long_values})
    notes = [
        f"libxml2 failed on the full document. Retried {', '.join(names)} "
        f"in pieces of {_LIST_PIECE} numbers for diagnostics only. Comma "
        "placement across piece boundaries was not checked."]
    if limited:
        notes.append(f"Stopped after {_MAX_PROBES} pieces. Remaining pieces were not checked.")
    return {"valid": False, "errors": errors or could_not_run["errors"], "notes": notes}


def validate_scene(scene_manager) -> dict:
    """Validate the current scene by serializing to XML and running XSD checks.

    See validate_xml for the result format.
    """
    xml_string = scene_manager.to_xml()
    return validate_xml(xml_string)


@lru_cache(maxsize=2)
def _get_json_validator(strict=False) -> Draft202012Validator:
    """Keep the bundled schema immutable and cache both validation modes."""
    with JSON_SCHEMA_PATH.open() as f:
        schema = json.load(f)
    if not strict:
        definitions = schema["$defs"]
        definitions["X3D"]["properties"]["@version"]["enum"].append("4.1")
        # X3DUOM defines an MFString. The Web3D LODExample.json uses an
        # array, while the experimental schema only permits a scalar string.
        for branch in definitions["NavigationInfo"]["oneOf"]:
            props = branch["properties"]
            if "@type" in props and props["@type"].get("type") == "string":
                props["@type"] = {"anyOf": [
                    props["@type"], {"type": "array", "items": {"type": "string"}},
                ]}
    return Draft202012Validator(schema)


def _uses_navigation_array(data):
    if isinstance(data, list):
        return any(_uses_navigation_array(item) for item in data)
    if isinstance(data, dict):
        nav = data.get("NavigationInfo")
        if isinstance(nav, dict) and isinstance(nav.get("@type"), list):
            return True
        return any(_uses_navigation_array(value) for value in data.values())
    return False


def _format_json_path(path) -> str:
    """Format a jsonschema absolute_path deque as 'X3D/head/meta/0' or '(root)'."""
    parts = [str(p) for p in path]
    return "/".join(parts) if parts else "(root)"


def validate_json(json_string: str, *, strict: bool = False) -> dict:
    """Validate X3D JSON content against the Web3D X3D 4.0 JSON Schema.

    Catches misspelled keys (head/meta/etc.), unknown nodes inside Scene,
    missing required fields, and wrong-type values via Draft 2020-12
    schema validation. Returns {"valid": bool, "errors": list[str]}.
    """
    try:
        data = json.loads(json_string)
    except json.JSONDecodeError as e:
        return {"valid": False, "errors": [f"JSON parse error: {e}"]}

    validator = _get_json_validator(strict)
    errors = [
        f"{_format_json_path(err.absolute_path)}: {err.message}"
        for err in validator.iter_errors(data)
    ]
    result = {"valid": not errors, "errors": errors}
    if not strict:
        warnings = []
        root = data.get("X3D") if isinstance(data, dict) else None
        if isinstance(root, dict) and root.get("@version") == "4.1":
            warnings.append("X3D 4.1 checked for 4.0 JSON Schema compatibility. "
                            "Use XML validation for 4.1-only features.")
        if _uses_navigation_array(data):
            warnings.append("NavigationInfo.type checked as an MFString array per X3DUOM.")
        if warnings:
            result["warning"] = " ".join(warnings)
    return result
