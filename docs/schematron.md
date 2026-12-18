# Web3D Schematron and native URL checks

Use `validate_x3d` for schema validation and `validate_semantic` for everyday authoring checks. The optional `validate_schematron` tool runs [Web3D’s compiled Schematron rules](https://www.web3d.org/x3d/tools/schematron/X3dSchematron.html) for a second opinion. Review its findings alongside the other two reports.

## Local setup

**Plan for several GiB of free memory and a client timeout above three minutes.** The 95,342,698-byte stylesheet is a separate download. The server starts a fresh worker for each request, limits execution to 180 seconds and allows one XSLT worker at a time. The usual validators never launch SaxonC.

From the checkout, download the [pinned Web3D stylesheet at SVN revision 40058](https://svn.code.sf.net/p/x3d/code/!svn/bc/40058/www.web3d.org/x3d/tools/schematron/X3dSchematronValidityChecks.xslt) and start a local stdio server with the `xslt` extra.

```bash
mkdir -p "${XDG_DATA_HOME:-$HOME/.local/share}/x3d-mcp"
export X3D_SCHEMATRON_XSLT="${XDG_DATA_HOME:-$HOME/.local/share}/x3d-mcp/X3dSchematronValidityChecks-40058.xslt"
curl -fLsS 'https://svn.code.sf.net/p/x3d/code/!svn/bc/40058/www.web3d.org/x3d/tools/schematron/X3dSchematronValidityChecks.xslt' \
  -o "$X3D_SCHEMATRON_XSLT"
uv run --extra xslt x3d-mcp
```

If a client launches the process, add `--extra xslt` before `x3d-mcp` in its uv arguments and supply the **absolute path** in the server environment. Only the server operator selects the stylesheet. The tool checks SHA-256 `bd0a9de73c5ef0dc6d75a49d421b564cb2596548e7743daf0c6c0aa5eb816618` before compilation. That revision matched the [copy hosted by Web3D](https://www.web3d.org/x3d/tools/schematron/X3dSchematronValidityChecks.xslt) on 15 December 2026.

The server disables XSLT over HTTP. Local transforms require XML with an unqualified `X3D` root and a direct `Scene` child. The parser discards the DOCTYPE and rejects entity declarations and unresolved references. The SaxonC worker disallows external functions and retrieval over HTTP or file URLs.

## Try a check

Call `validate_schematron` with either inline `content` or a local `path`. This example contains an incomplete HTTPS address and an undescribed viewpoint.

```json
{
  "content": "<X3D profile='Immersive' version='4.0'><Scene><Viewpoint/><Shape><Appearance><ImageTexture url='&quot;https:/example.invalid/a.png&quot;'/></Appearance><Sphere/></Shape></Scene></X3D>"
}
```

The pinned rules fire seven times on this example and return three warnings and five informational findings. Two warnings concern the same malformed address. The check runs without fetching the image.

- `fired_rules` counts rule executions. `counts` groups every finding by severity.
- `findings` includes up to 50 entries, with errors first. `omitted` gives the count beyond that limit. Messages and locations are capped at 1,024 and 512 characters respectively.
- Each finding includes the original SVRL event `kind` and `role`, the normalized `level`, the scene `location` and the `message`. Both failed assertions and successful reports can carry warnings or errors. An assertion without a role counts as an error. Informational findings include Web3D diagnostics and hints.
- An `error` response indicates that the check could not complete, for example because the stylesheet is missing, the worker timed out or no rules fired.

## What the checks found

We ran Web3D revision 40058 again on 18 December 2026 using the same 274 XML files from [X3D for Web Authors](https://www.web3d.org/x3d/content/examples/X3dExamplesX3dForWebAuthors.zip). The table compares the native validator before and after the [ROUTE and naming changes](archive-build.md#validation-comparison-for-20261218) against the same Schematron output. A file counted once per validator if it had at least one warning or error.

| Files with a warning or error | Before | After |
|---|---:|---:|
| Both validators | 35 | 27 |
| Schematron only | 62 | 70 |
| Native semantic checks only | 17 | 16 |
| Neither | 160 | 161 |

Schematron flagged 97 files in each comparison. The number of files with a native warning or error fell from 52 to 43. Counting only errors, the native checks flagged 9 files, down from 18.

Schematron found a repeated `modified` metadata entry in `CircleLinesExample60.x3d`. It also produced 66 apparent false positives in 23 files by reporting fractional array sizes for absent `Extrusion` attributes (`orientation`, `scale` and `crossSection`). These cases warrant review before treating Schematron results as release criteria.

In the original 15 December run on macOS arm64, SaxonC-HE 12.10.1 took 54 seconds to compile the pinned stylesheet and peaked at roughly 5 GiB of resident memory. The evaluation reused that compilation for all 274 transformations, which together took another 10 seconds. A separate single-scene run through the server’s isolated worker took 56 seconds.

## Native URL diagnostics

The [Scene Authoring Hints](https://www.web3d.org/x3d/content/examples/X3dSceneAuthoringHints.html#urls) describe how fallback order affects portability. The native validator inspects individual MFString entries in URL fields declared by X3DUOM. It never resolves their addresses.

- Warnings flag an HTTP(S) address with missing slashes or an empty host, and `file:` links that depend on the local filesystem. The [ablation matrix](../evaluation/ablation_matrix.py) includes a malformed fallback that passes the XML schema.
- An online-first list with a later relative path produces an informational suggestion. Putting the online version first can be intentional. Lists starting locally can alternate online and local links for different formats.
- If the same target appears under HTTP and HTTPS, the validator suggests putting HTTPS first when HTTP comes first.

Across the [seven archives](roadmap.md#archive-results), 16,630 files contained a parseable scene. Three failed XML parsing and five lacked a Scene. Four URL warnings came from the intentional `TestSchematronDiagnostics.x3d` example. Two other files received online-first suggestions.
