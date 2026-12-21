# Changelog

## 0.1.0 (unreleased)

- Added semantic hints for MultiTexture and TextureCoordinateGenerator values that X3D 4.1 renamed with underscores. Each hint names the spelling for the scene's declared version.
### Authoring

- Added offline search of the Web3D Example Archives, per-scene MCP resources and a versioned research dataset with metadata, encoding links, validation checks and grouped splits.
- Added a scene-level SPARQL tool for inline Turtle and optional draft X3D 4.1 ontology queries. X3D 4.0 remains the default. Both ontologies are available as MCP resources.
- Added static HTML model documentation and Schematron validation through optional local Web3D stylesheets.
- Added checks for malformed URL fallbacks, out-of-range mesh indices, degenerate faces and repeated vertices. Runtime bindings are taken into account when testing mesh bounds.
- Fixed JSON generation, XML conversion, repeated animations, scene reparenting and cleanup of DEF, USE and ROUTE references. Invalid edits and cycles now produce errors.

### Validation

- Resolve ROUTEs in prototype scope and distinguish free-text names from XML tokens. Refreshed the Example Archives validation results for 2026.12.18.
- Report color-list diagnostics when libxml2 cannot complete schema validation. Partial checks never return a passing result.
- Pinned the bundled schemas, DTDs, X3DUOM, tooltip profile, JSON schema and ontologies to SHA-256 digests of the web3d.org copies. A weekly workflow proposes updates with test results.
- Updated the bundled X3D 4.0 and 4.1 schemas, DTDs, X3DUOM, tooltip profile and ontologies to the web3d.org copies of 21 December 2026. The 4.1 XSD renames MultiTexture and TextureCoordinateGenerator mode values with underscores, lets HAnimJoint contain any child node and treats InlineGeometry as geometry. Cube map textures are now single texture nodes. The 21 December copies also fix the problems reported in #49. The 4.0 ontology names node-valued fields `hasGeometry` and so on, as the 4.1 draft does. The bundled files are now unmodified, so XSD validation maps the XML Signature import to the bundled W3C copy.

### Installation and deployment

- Added an end-user [quickstart guide](QUICKSTART.md) that installs the server without a source checkout or connects to the hosted demo server.
- Added the `x3d-mcp` command, `python -m x3d_mcp`, an installable wheel with standards data and a self-hosted HTTP container. The checkout launcher remains available.
- Requires Python 3.12+, MCP SDK 1.27.1 through 1.x and x3d.py 4.0.65.8 through 4.x.
- Isolated in-memory scenes by session. Disabled filesystem paths, PNG rendering and local stylesheet processing over HTTP. Restricted SPARQL to local graphs.
- Added tests for the minimum dependency versions, current compatible releases, headless rendering, packaged installations and the production Docker image.

The [deployment guide](DEPLOYMENT.md) explains self-hosting and the [tool reference](README.md#mcp-tools) describes optional dependencies.
