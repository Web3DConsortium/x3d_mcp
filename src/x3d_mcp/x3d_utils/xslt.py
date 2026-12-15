"""Run a pinned Web3D stylesheet in a bounded, local SaxonC subprocess.

The optional native engine can consume several GiB compiling Schematron.
A short-lived worker isolates it from the MCP stdio stream and releases
the compiled stylesheet after each request.
"""

import hashlib
import json
import os
import subprocess
import sys
from collections.abc import Callable
from importlib.util import find_spec
from pathlib import Path
from threading import Lock

from lxml import etree


class XsltError(ValueError):
    """An actionable configuration or transformation error for the caller."""


_worker_lock = Lock()


def _scene_xml(content: str) -> bytes:
    """Accept ordinary X3D DOCTYPE declarations, but pass only the root to Saxon."""
    parser = etree.XMLParser(load_dtd=False, resolve_entities=False, no_network=True)
    try:
        root = etree.fromstring(content.encode("utf-8"), parser)
    except etree.XMLSyntaxError as exc:
        raise XsltError(f"Invalid X3D XML: {exc}") from exc
    dtd = root.getroottree().docinfo.internalDTD
    if (dtd is not None and dtd.entities()) or next(root.iter(etree.Entity), None) is not None:
        raise XsltError("Entity declarations and references are unsupported in X3D models.")
    if root.tag != "X3D" or root.find("Scene") is None:
        raise XsltError("Expected an X3D root containing a Scene element.")
    return etree.tostring(root, encoding="utf-8")


def transform_xml(
    content: str,
    *,
    stylesheet_env: str,
    sha256: str,
    parameters: dict[str, str] | None = None,
    stylesheet_filter: Callable[[bytes], bytes] | None = None,
    timeout: int = 120,
) -> str:
    """Use only a server-configured file matching the tool's built-in digest."""
    if os.environ.get("MCP_TRANSPORT", "stdio").lower() != "stdio":
        raise XsltError("XSLT tools are available only over local stdio.")
    scene = _scene_xml(content)
    configured = os.environ.get(stylesheet_env)
    if not configured:
        raise XsltError(f"Set {stylesheet_env} to the pinned local stylesheet path.")
    path = Path(configured).expanduser()
    if not path.is_file():
        raise XsltError(f"{stylesheet_env} must point to a local stylesheet file.")
    if not _worker_lock.acquire(blocking=False):
        raise XsltError("An XSLT transformation is already running. Retry when it finishes.")
    try:
        # Verify the exact bytes passed to the worker. Never reopen the path in Saxon.
        try:
            stylesheet = path.read_bytes()
        except OSError as exc:
            raise XsltError(f"Cannot read the stylesheet specified by {stylesheet_env}.") from exc
        if hashlib.sha256(stylesheet).hexdigest() != sha256:
            raise XsltError(f"Unexpected SHA-256 for {stylesheet_env}. Expected {sha256}.")
        if find_spec("saxonche") is None:
            raise XsltError("Install the optional xslt extra to enable SaxonC.")
        if stylesheet_filter:
            stylesheet = stylesheet_filter(stylesheet)
        # Use binary pipes to keep models in memory. The byte count separates
        # stylesheet from scene without escaping or base64-encoding either one.
        try:
            proc = subprocess.run(
                [sys.executable, "-I", str(Path(__file__).resolve()),
                 str(len(stylesheet)), json.dumps(parameters or {})],
                input=stylesheet + scene,
                capture_output=True,
                check=False,
                timeout=timeout,
            )
        except subprocess.TimeoutExpired as exc:
            raise XsltError(f"XSLT transformation exceeded {timeout} seconds.") from exc
        except OSError as exc:
            raise XsltError("Unable to launch the local XSLT worker.") from exc
        if proc.returncode or not proc.stdout.strip():
            raise XsltError("SaxonC failed to produce a document. Check the model, "
                            "the xslt extra and available memory.")
        return proc.stdout.decode("utf-8")
    finally:
        _worker_lock.release()


def _worker() -> None:
    from saxonche import PySaxonProcessor

    with PySaxonProcessor(license=False) as processor:
        # SaxonC 12 ignores an empty allowedProtocols value. Restrict it to
        # non-retrievable URNs so file, HTTP and other input URLs are disabled.
        processor.set_configuration_property("http://saxon.sf.net/feature/allowedProtocols", "urn")
        processor.set_configuration_property(
            "http://saxon.sf.net/feature/allow-external-functions", "false"
        )
        compiler = processor.new_xslt30_processor()
        executable = compiler.compile_stylesheet(
            stylesheet_text=sys.stdin.buffer.read(int(sys.argv[1])).decode("utf-8")
        )
        for name, value in json.loads(sys.argv[2]).items():
            executable.set_parameter(name, processor.make_string_value(value))
        scene = processor.parse_xml(xml_text=sys.stdin.buffer.read().decode("utf-8"))
        result = executable.transform_to_string(xdm_node=scene)
        sys.stdout.buffer.write(result.encode("utf-8"))


if __name__ == "__main__":
    _worker()
