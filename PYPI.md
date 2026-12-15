# X3D MCP

<!-- mcp-name: io.github.Web3DConsortium/x3d-mcp -->

Create, animate, convert and validate X3D scenes from a Model Context Protocol client.
Explore X3D node types, look up field constraints, query the bundled Web3D ontologies
and preview your work in a browser. Use [archive search](https://github.com/Web3DConsortium/x3d_mcp/blob/main/docs/example-archives.md) to find existing examples without downloading the model archives.

## Run locally

Use Python 3.12 or later. In an activated virtual environment, run the following commands.

```sh
python -m pip install x3d-mcp
x3d-mcp
```

The server waits for an MCP client on standard input. Set your client's command
to the installed `x3d-mcp` executable. You can also use `uvx x3d-mcp`.

To try a first scene, call `create_geometry` with `{"shape":"sphere"}`. Pass
the resulting XML to `validate_x3d` and `validate_semantic` as `content`.

## Optional features

- Install `x3d-mcp[render]` and run `python -m playwright install chromium` to render trusted local scenes as PNGs.
- Install `x3d-mcp[xslt]` and follow the local stylesheet setup for [model documentation](https://github.com/Web3DConsortium/x3d_mcp/blob/main/docs/model-documentation.md) and [Schematron validation](https://github.com/Web3DConsortium/x3d_mcp/blob/main/docs/schematron.md).
- For Streamable HTTP, follow the [self-hosting guide](https://github.com/Web3DConsortium/x3d_mcp/blob/main/DEPLOYMENT.md). The server has no built-in authentication.

See the [tool reference](https://github.com/Web3DConsortium/x3d_mcp#mcp-tools) and [client configuration](https://github.com/Web3DConsortium/x3d_mcp#client-configuration).

Distributed under the [Web3D Consortium Open-Source License](https://github.com/Web3DConsortium/x3d_mcp/blob/main/LICENSE).
