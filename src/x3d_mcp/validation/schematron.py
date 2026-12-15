"""Optional offline Web3D Schematron validation and bounded SVRL reporting."""

from lxml import etree

from x3d_mcp.x3d_utils.xslt import transform_xml


# X3dSchematronValidityChecks.xslt from Web3D, SVN revision 40058.
# See docs/schematron.md for the source and repeatable test cases.
STYLESHEET_ENV = "X3D_SCHEMATRON_XSLT"
STYLESHEET_SHA256 = "bd0a9de73c5ef0dc6d75a49d421b564cb2596548e7743daf0c6c0aa5eb816618"
_SVRL = "{http://purl.oclc.org/dsdl/svrl}"
_LIMIT = 50


def _severity(role: str, assertion: bool) -> str:
    # The pinned stylesheet includes one transposed spelling of "warning".
    if role in {"warning", "awrning"}:
        return "warning"
    if role in {"error", "fatal"}:
        return "error"
    if not role and assertion:
        return "error"
    return "info"


def _summarize_svrl(report: str) -> dict:
    """Count all findings, returning errors before warnings and advisory output."""
    try:
        root = etree.fromstring(report.encode(), etree.XMLParser(
            resolve_entities=False, load_dtd=False, no_network=True))
    except etree.XMLSyntaxError as exc:
        raise ValueError("Invalid Schematron report XML.") from exc
    if root.tag != _SVRL + "schematron-output":
        raise ValueError("Expected a Schematron Validation Report Language (SVRL) document.")

    counts = {"error": 0, "warning": 0, "info": 0}
    samples = {level: [] for level in counts}
    fired = 0
    for item in root:
        if item.tag == _SVRL + "fired-rule":
            fired += 1
            continue
        if item.tag not in (_SVRL + "failed-assert", _SVRL + "successful-report"):
            continue
        role = item.get("role", "")
        level = _severity(role.lower(), item.tag == _SVRL + "failed-assert")
        counts[level] += 1
        if len(samples[level]) >= _LIMIT:
            continue
        text = item.find(_SVRL + "text")
        message = " ".join("".join(text.itertext()).split()) if text is not None else ""
        samples[level].append({
            "level": level,
            "role": role,
            "kind": etree.QName(item).localname,
            "location": item.get("location", "")[:512],
            "message": message[:1024] + ("…" if len(message) > 1024 else ""),
        })

    if not fired:
        raise ValueError("No Schematron rules fired. Check the input document and stylesheet.")
    findings = [item for level in counts for item in samples[level]][:_LIMIT]
    return {
        "fired_rules": fired,
        "counts": counts,
        "findings": findings,
        "omitted": sum(counts.values()) - len(findings),
    }


def validate_schematron(content: str) -> dict:
    """Run the pinned full rule set only on an explicit local request."""
    report = transform_xml(
        content,
        stylesheet_env=STYLESHEET_ENV,
        sha256=STYLESHEET_SHA256,
        timeout=180,
    )
    return _summarize_svrl(report)
