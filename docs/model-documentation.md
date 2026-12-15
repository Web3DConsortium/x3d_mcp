# Generate X3D model documentation

Use `document_x3d` to turn a trusted X3D XML scene into a searchable HTML source listing. It includes line bookmarks, node and field tooltips, DEF/USE links and an event routing table for scenes with animation chains. Save the returned text as a UTF-8 `.html` file. Use `x3dom_page` separately to view the model in 3D.

## One-time setup

The tool runs in a local stdio session with the optional `xslt` extra. The operator selects a [specific revision of the Web3D stylesheet](https://sourceforge.net/p/x3d/code/40576/tree/www.web3d.org/x3d/stylesheets/X3dToXhtml.xslt). The server checks the SHA-256 of that file before each transformation. It never downloads a stylesheet during a tool call.

From a checkout, use these commands in a POSIX shell. They download the pinned file into a separate directory and start the server.

```bash
mkdir -p "${XDG_DATA_HOME:-$HOME/.local/share}/x3d-mcp"
export X3D_DOCUMENTATION_XSLT="${XDG_DATA_HOME:-$HOME/.local/share}/x3d-mcp/X3dToXhtml-40576.xslt"
curl -fLsS 'https://svn.code.sf.net/p/x3d/code/!svn/bc/40576/www.web3d.org/x3d/stylesheets/X3dToXhtml.xslt' \
  -o "$X3D_DOCUMENTATION_XSLT"
uv run --extra xslt x3d-mcp
```

The expected SHA-256 is `089fdf18828eff0e7ebdfe6f2441fcd058e394fb2dae5dde5bb230b846f170d8`. Keep the original bytes, including line endings. A different revision will fail verification.

For a desktop client, add `"--extra", "xslt"` before `"x3d-mcp"` in the [stdio configuration](../README.md#client-configuration). Set `X3D_DOCUMENTATION_XSLT` in the server's environment to the absolute path of the downloaded file. Restart the client after changing the configuration.

## Try the animation chain

Download [Hello X3D Authors Animation Chain](https://www.web3d.org/x3d/content/examples/X3dForWebAuthors/Chapter07EventAnimationInterpolation/HelloX3dAuthorsAnimationChain.x3d) from the Example Archives. Call `document_x3d` with one of the following arguments.

- Set `path` to the absolute local path of the saved file.
- Set `content` to the entire XML document, including the X3D and Scene elements.

For example, a small inline request looks like this.

```json
{
  "content": "<X3D profile='Interchange' version='4.0'><Scene><Shape DEF='Globe'><Sphere/></Shape></Scene></X3D>"
}
```

For the animation-chain model, open the saved page at `#EventGraph`. Follow the link from `OrbitalTimeInterval.fraction_changed` to `SpinThoseThings.set_fraction`, then inspect the rotation delivered to `EarthCoordinateSystem`. Compare the result with the [Web3D event graph](https://www.web3d.org/x3d/content/examples/X3dForWebAuthors/Chapter07EventAnimationInterpolation/HelloX3dAuthorsAnimationChain.html#EventGraph).

## Local operation and limits

The shared worker runs SaxonC-HE 12.10.1 in a separate process. The input must have an unqualified X3D root and a Scene. An ordinary external X3D DOCTYPE is removed before Saxon receives the XML. Entity declarations are rejected. The worker disables external functions and retrieval of files and network documents.

The tool removes the stylesheet's optional SVG file writer from the verified in-memory copy. It returns a single HTML document, omits automatic image and media previews, and preserves links for the reader to open. Relative links depend on where the page is saved. Only open documents generated from models you trust.

Only one stylesheet job runs per server at a time. A documentation job times out after 120 seconds. The tool is disabled over HTTP, including for inline input. To check the integration with the configured stylesheet, run the following command from the checkout.

```bash
uv run --extra dev --extra xslt python -m pytest -q tests/test_documentation.py tests/test_xslt.py
```
