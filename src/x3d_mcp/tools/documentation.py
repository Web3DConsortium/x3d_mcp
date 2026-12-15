"""Web3D model documentation for a trusted local X3D document."""

import asyncio
from urllib.parse import urlsplit

from lxml import etree, html
from mcp.server.fastmcp import FastMCP

from x3d_mcp.x3d_utils.source import _http_transport_active, load_x3d_source
from x3d_mcp.x3d_utils.xslt import XsltError, transform_xml

# Web3D X3dToXhtml.xslt at SVN revision 40576. See docs/model-documentation.md.
STYLESHEET_ENV = "X3D_DOCUMENTATION_XSLT"
STYLESHEET_SHA256 = "089fdf18828eff0e7ebdfe6f2441fcd058e394fb2dae5dde5bb230b846f170d8"


def _single_document(stylesheet: bytes) -> bytes:
    # The upstream stylesheet has one secondary SVG file writer. Saxon rejects
    # it at compile time even when produceSVGfigures is false. Remove it only
    # from the verified in-memory copy to keep external functions disabled.
    root = etree.fromstring(stylesheet, etree.XMLParser(resolve_entities=False, no_network=True))
    for node in root.iter("{http://www.w3.org/1999/XSL/Transform}result-document"):
        node.getparent().remove(node)
    return etree.tostring(root, encoding="utf-8")


def _static_page(result: str) -> str:
    """Preserve the source listing and links without loading previews on open."""
    # The upstream HTML contains self-closing anchors and optional table end
    # tags. Read it as HTML, then serialize with explicit anchor end tags.
    parser = html.HTMLParser(encoding="utf-8", no_network=True)
    root = html.document_fromstring(result.encode("utf-8"), parser=parser)
    if root.find("head/title") is None:
        raise XsltError("No model documentation page was generated.")
    etree.strip_elements(root, "base", "script", "link", "iframe", "object", "embed",
                         "audio", "video", "img", "source", "meta", with_tail=False)
    head = root.find("head")
    head.insert(0, html.Element("meta", charset="utf-8"))
    head.insert(1, html.Element("meta", **{
        "http-equiv": "Content-Security-Policy",
        "content": "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'",
    }))
    anchors = set()
    for node in root.iter():
        for attribute in tuple(node.attrib):
            if attribute.startswith("on"):
                del node.attrib[attribute]
        # The Web3D event graph emits the same bookmark twice.
        if node.get("id"):
            if node.get("id") in anchors:
                del node.attrib["id"]
            else:
                anchors.add(node.get("id"))
        href = node.get("href")
        if href:
            try:
                scheme = urlsplit(href).scheme
            except ValueError:
                scheme = None
            if node.tag != "a" or scheme not in {"", "https", "http"} or href.startswith("//"):
                del node.attrib["href"]
            elif node.get("target"):
                node.set("rel", "noopener noreferrer")
    for link in root.iter("a"):
        fragment = link.get("href", "")
        if fragment == "#" and not link.text_content().strip():
            link.text = "Back to top"
        elif fragment.startswith("#") and fragment[1:].isdigit():
            # Some upstream line links say #15 while the target is #line15.
            target = "line" + fragment[1:]
            if target in anchors and fragment[1:] not in anchors:
                link.set("href", "#" + target)
    return html.tostring(root, encoding="unicode", doctype="<!DOCTYPE html>")


def _document(content: str, path: str) -> str:
    if _http_transport_active():
        raise XsltError("Model documentation is disabled over HTTP. Use local stdio.")
    xml = load_x3d_source(content, path)
    result = transform_xml(
        xml, stylesheet_env=STYLESHEET_ENV, sha256=STYLESHEET_SHA256,
        stylesheet_filter=_single_document,
        parameters={"linkImages": "false", "baseUrlAvailable": "false", "produceSVGfigures": "false"},
    )
    return _static_page(result)


def register(mcp: FastMCP):
    @mcp.tool()
    async def document_x3d(content: str = "", path: str = "") -> str:
        """Return a standalone HTML source listing for a trusted X3D model.

        Supply XML content or a local file path. The Web3D documentation includes
        node tooltips, DEF/USE links and an event routing table for applicable
        scenes. Save the returned HTML as a UTF-8 .html file. Local stdio only.
        Requires the xslt extra and a pinned X3D_DOCUMENTATION_XSLT stylesheet.
        """
        return await asyncio.to_thread(_document, content, path)
