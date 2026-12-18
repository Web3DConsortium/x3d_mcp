"""Compare the bundled Web3D files with the copies published at web3d.org.

web3d.org is authoritative for the schemas, DTDs, X3DUOM, tooltip profile,
JSON schema and ontologies that the package bundles. ci/web3d_sources.json
records the upstream URL and the SHA-256 of the reviewed bytes of each copy.
Builds and tests never download these files; this script is the only path
that does, and it changes nothing unless --update is given.

    python -I ci/check_web3d_sources.py                      # report only
    python -I ci/check_web3d_sources.py --update             # refresh copies
    python -I ci/check_web3d_sources.py --update --summary changes.md

With --update, each changed file is replaced byte for byte, and the manifest
entry and any SHA-256 constants listed under the entry's "pins" are
rewritten. Nothing is written unless every change can be applied. When
$GITHUB_OUTPUT is set, "changed=true" or "changed=false" is appended to it.
Uses the standard library only.
"""

import argparse
from dataclasses import dataclass
from datetime import timezone
import difflib
from email.utils import parsedate_to_datetime
from hashlib import sha256
from http.client import HTTPException
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "ci" / "web3d_sources.json"
USER_AGENT = "x3d_mcp-web3d-sources-check (+https://github.com/Web3DConsortium/x3d_mcp)"
SHA256_RE = re.compile(r"[0-9a-f]{64}")
HTML_START = re.compile(rb"\A(?:\xef\xbb\xbf)?\s*(?:<\?xml[^>]*\?>\s*)?(?:<!--.*?-->\s*)*"
                        rb"<(?:!doctype\s+html|html)[\s>]", re.IGNORECASE | re.DOTALL)


class ManifestError(ValueError):
    """The manifest or a pinned constant is inconsistent."""


class FetchError(Exception):
    """A download that must not be used."""


@dataclass
class Fetched:
    data: bytes
    last_modified: str | None


@dataclass
class Result:
    entry: dict
    status: str  # "same", "changed" or "failed"
    old: bytes | None = None
    fetched: Fetched | None = None
    error: str = ""

    @property
    def sha256(self):
        return sha256(self.fetched.data).hexdigest() if self.fetched else None


# --- Manifest -----------------------------------------------------------------

def load_manifest(path=MANIFEST):
    manifest = json.loads(Path(path).read_text(encoding="utf-8"))
    validate_manifest(manifest)
    return manifest


def validate_manifest(manifest):
    files = manifest.get("files")
    if not isinstance(files, list) or not files:
        raise ManifestError("manifest needs a non-empty 'files' list")
    seen = set()
    for entry in files:
        for key in ("path", "url", "sha256", "last_modified"):
            if key not in entry:
                raise ManifestError(f"{entry.get('path', entry)}: missing '{key}'")
        path = entry["path"]
        if Path(path).is_absolute() or ".." in Path(path).parts:
            raise ManifestError(f"{path}: path must be relative to the repository")
        if path in seen:
            raise ManifestError(f"{path}: listed twice")
        seen.add(path)
        if not entry["url"].startswith("https://"):
            raise ManifestError(f"{path}: URL must use https")
        if not SHA256_RE.fullmatch(entry["sha256"]):
            raise ManifestError(f"{path}: sha256 must be 64 lowercase hex digits")
        for pin in entry.get("pins", []):
            if set(pin) != {"file", "name"} or not pin["name"].isidentifier():
                raise ManifestError(f"{path}: each pin needs 'file' and an identifier 'name'")
    for item in manifest.get("local_only", []):
        if item.get("path") in seen or not item.get("reason"):
            raise ManifestError(f"local_only {item}: needs a reason and no manifest entry")


def dump_manifest(manifest):
    return json.dumps(manifest, indent=2, ensure_ascii=False) + "\n"


def apply_update(manifest, results):
    """Return a copy of the manifest with the changed entries' hash and date."""
    updated = json.loads(json.dumps(manifest))
    changed = {r.entry["path"]: r for r in results if r.status == "changed"}
    for entry in updated["files"]:
        result = changed.get(entry["path"])
        if result:
            entry["sha256"] = result.sha256
            entry["last_modified"] = result.fetched.last_modified
    return updated


# --- Pinned constants -----------------------------------------------------------

def pin_pattern(name):
    """Match a module-level NAME = "<sha256>" assignment, optionally annotated."""
    return re.compile(rf"^(?P<lead>{re.escape(name)}\s*(?::[^=\n]*)?=\s*)(?P<q>[\"'])"
                      rf"(?P<value>[0-9a-fA-F]{{64}})(?P=q)", re.MULTILINE)


def read_pin(text, name):
    matches = list(pin_pattern(name).finditer(text))
    if len(matches) != 1:
        raise ManifestError(f"expected one {name} = \"<sha256>\" assignment, found {len(matches)}")
    return matches[0]["value"].lower()


def rewrite_pin(text, name, digest):
    """Replace the hash assigned to NAME. Exactly one assignment must exist."""
    if not SHA256_RE.fullmatch(digest):
        raise ManifestError(f"{name}: not a SHA-256 digest: {digest!r}")
    read_pin(text, name)
    return pin_pattern(name).sub(lambda m: f"{m['lead']}{m['q']}{digest}{m['q']}", text)


# --- Fetching -------------------------------------------------------------------

def parse_last_modified(value):
    """Convert an HTTP Last-Modified header to ISO 8601 UTC, or None."""
    if not value:
        return None
    try:
        stamp = parsedate_to_datetime(value)
    except (TypeError, ValueError, IndexError):
        return None
    if stamp.tzinfo is None:  # HTTP dates are always GMT
        stamp = stamp.replace(tzinfo=timezone.utc)
    return stamp.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def looks_like_html(data):
    return bool(HTML_START.match(data[:4096]))


def check_response(url, status, headers, data):
    """Reject anything other than a complete, non-HTML 200 response."""
    if status != 200:
        raise FetchError(f"HTTP {status}")
    content_type = (headers.get("Content-Type") or "").split(";")[0].strip().lower()
    if content_type in ("text/html", "application/xhtml+xml") or looks_like_html(data):
        raise FetchError(f"received an HTML page ({content_type or 'no content type'}), "
                         "probably an error page")
    if not data:
        raise FetchError("empty response")
    length = headers.get("Content-Length")
    if length and not headers.get("Content-Encoding") and length.isdigit() and int(length) != len(data):
        raise FetchError(f"truncated: received {len(data)} of {length} bytes")
    check_well_formed(url, data)


def check_well_formed(url, data):
    """Parse JSON and XML downloads so a damaged file is never written."""
    suffix = Path(url.split("?")[0]).suffix.lower()
    try:
        if suffix == ".json":
            json.loads(data)
        elif suffix in (".xml", ".xsd"):
            ElementTree.fromstring(data)
    except (ValueError, ElementTree.ParseError) as exc:
        raise FetchError(f"not well-formed {suffix[1:].upper()}: {exc}") from None


def fetch_url(url, timeout=60, attempts=3):
    """Download a URL, retrying network errors and server errors."""
    last = None
    for attempt in range(attempts):
        if attempt:
            time.sleep(2 ** attempt)
        try:
            request = Request(url, headers={"User-Agent": USER_AGENT, "Accept-Encoding": "identity"})
            with urlopen(request, timeout=timeout) as response:
                data = response.read()
                check_response(url, response.status, response.headers, data)
                return Fetched(data, parse_last_modified(response.headers.get("Last-Modified")))
        except HTTPError as exc:
            last = FetchError(f"HTTP {exc.code} {exc.reason}")
            if exc.code < 500 and exc.code != 429:
                break
        except (URLError, HTTPException, OSError) as exc:
            reason = getattr(exc, "reason", exc)
            last = FetchError(f"network error: {reason}")
        except FetchError as exc:
            last = exc
            break
    raise last


def compare(manifest, root, fetch):
    results = []
    for entry in manifest["files"]:
        path = root / entry["path"]
        old = path.read_bytes() if path.is_file() else None
        try:
            fetched = fetch(entry["url"])
        except FetchError as exc:
            results.append(Result(entry, "failed", old, error=str(exc)))
            continue
        digest = sha256(fetched.data).hexdigest()
        status = "same" if digest == entry["sha256"] and old is not None \
            and sha256(old).hexdigest() == digest else "changed"
        results.append(Result(entry, status, old, fetched))
    return results


# --- Writing --------------------------------------------------------------------

def write_atomic(path, data):
    """Replace a file only after the new bytes are complete on disk."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        if path.exists():
            os.chmod(temp, path.stat().st_mode & 0o777)
        else:
            os.chmod(temp, 0o644)
        os.replace(temp, path)
    except BaseException:
        Path(temp).unlink(missing_ok=True)
        raise


def planned_writes(manifest, results, root, manifest_path):
    """Compute every file to write, raising before anything is written."""
    writes = {}
    for result in results:
        if result.status != "changed":
            continue
        writes[root / result.entry["path"]] = result.fetched.data
        for pin in result.entry.get("pins", []):
            target = root / pin["file"]
            text = writes.get(target) or target.read_bytes()
            writes[target] = rewrite_pin(text.decode("utf-8"), pin["name"], result.sha256).encode("utf-8")
    if writes:
        writes[manifest_path] = dump_manifest(apply_update(manifest, results)).encode("utf-8")
    return writes


# --- Reporting ------------------------------------------------------------------

def line_changes(old, new, strip=False):
    def lines(data):
        text = data.decode("utf-8", errors="replace").splitlines()
        return [line.strip() for line in text] if strip else text
    added = removed = 0
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, lines(old), lines(new)).get_opcodes():
        if tag in ("replace", "delete"):
            removed += i2 - i1
        if tag in ("replace", "insert"):
            added += j2 - j1
    return added, removed


def describe_lines(old, new):
    if old is None:
        return "new file"
    added, removed = line_changes(old, new)
    text = f"+{added} −{removed}"
    plain = line_changes(old, new, strip=True)
    if plain != (added, removed):
        text += f" (+{plain[0]} −{plain[1]} ignoring leading and trailing whitespace)"
    return text


def table(results):
    rows = [("File", "Result", "Detail")]
    for r in results:
        name = Path(r.entry["path"]).name
        if r.status == "same":
            detail = r.sha256[:12]
        elif r.status == "changed":
            detail = f"{r.entry['sha256'][:12]} -> {r.sha256[:12]}"
        else:
            detail = r.error
        rows.append((name, {"same": "same", "changed": "changed",
                            "failed": "fetch failed"}[r.status], detail))
    widths = [max(len(row[i]) for row in rows) for i in range(2)]
    return "\n".join(f"{a:<{widths[0]}}  {b:<{widths[1]}}  {c}".rstrip() for a, b, c in rows)


def summary_markdown(results):
    changed = [r for r in results if r.status == "changed"]
    failed = [r for r in results if r.status == "failed"]
    out = ["## Bundled Web3D files compared with web3d.org", ""]
    if changed:
        out += [f"{len(changed)} of {len(results)} files differ from the bundled copies.", "",
                "| File | Size (bytes) | Last-Modified | Changed lines |",
                "|---|---|---|---|"]
        for r in changed:
            old_size = "—" if r.old is None else f"{len(r.old):,}"
            out.append(f"| [`{Path(r.entry['path']).name}`]({r.entry['url']}) "
                       f"| {old_size} → {len(r.fetched.data):,} "
                       f"| {r.fetched.last_modified or 'unknown'} "
                       f"| {describe_lines(r.old, r.fetched.data)} |")
        pins = [f"`{pin['name']}` in `{pin['file']}`" for r in changed for pin in r.entry.get("pins", [])]
        if pins:
            out += ["", "Updated pinned SHA-256 constants: " + ", ".join(pins) + "."]
    else:
        out.append("No bundled file differs from web3d.org.")
    if failed:
        out += ["", "Could not check:", ""]
        out += [f"- `{Path(r.entry['path']).name}` ({r.entry['url']}): {r.error}" for r in failed]
    same = sum(r.status == "same" for r in results)
    out += ["", f"Unchanged: {same}. Manifest: `ci/web3d_sources.json`."]
    return "\n".join(out) + "\n"


def set_output(changed):
    target = os.environ.get("GITHUB_OUTPUT")
    if target:
        with open(target, "a", encoding="utf-8") as handle:
            handle.write(f"changed={'true' if changed else 'false'}\n")


def main(argv=None, fetch=None, root=ROOT):
    cli = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    cli.add_argument("--update", action="store_true",
                     help="write changed files, the manifest and pinned constants")
    cli.add_argument("--summary", type=Path, help="write a Markdown summary to this path")
    cli.add_argument("--manifest", type=Path, default=root / "ci" / "web3d_sources.json")
    cli.add_argument("--timeout", type=float, default=60, help="seconds per request")
    args = cli.parse_args(argv)
    if fetch is None:
        def fetch(url):
            return fetch_url(url, timeout=args.timeout)

    manifest = load_manifest(args.manifest)
    results = compare(manifest, Path(root), fetch)
    print(table(results))
    changed = any(r.status == "changed" for r in results)
    failed = [r for r in results if r.status == "failed"]
    for r in failed:
        print(f"Could not fetch {r.entry['url']}: {r.error}", file=sys.stderr)
        if os.environ.get("GITHUB_ACTIONS") == "true":
            print(f"::warning title=Web3D source not checked::{r.entry['url']}: {r.error}")
    if args.update and changed:
        writes = planned_writes(manifest, results, Path(root), args.manifest)
        for path, data in writes.items():
            write_atomic(path, data)
        print(f"Updated {len(writes) - 1} files and {args.manifest.name}.")
    if args.summary:
        write_atomic(args.summary, summary_markdown(results).encode("utf-8"))
    set_output(changed)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ManifestError, json.JSONDecodeError, OSError) as exc:
        sys.exit(f"error: {exc}")
