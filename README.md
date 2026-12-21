# x3d_mcp

Build, check, animate and preview [X3D scenes](https://www.web3d.org/x3d/what-x3d) from a [Model Context Protocol (MCP)](https://en.wikipedia.org/wiki/Model_Context_Protocol) client. The server exposes **38 tools**, **four guided prompts**, **two ontologies** and a **searchable Example Archives index**. It runs locally over stdio or serves clients over Streamable HTTP.

[Quickstart](#quickstart) · [Detailed start](#detailed-start) · [Client configuration](#client-configuration) · [Validation](#validation-pipeline) · [Tools](#mcp-tools) · [Tests](#testing-and-evaluation) · [Self-hosting](DEPLOYMENT.md) · [Roadmap](docs/roadmap.md) · [Changelog](CHANGELOG.md)

## Overview

An MCP client translates a request such as “make a red sphere” into structured tool arguments. The Python server builds X3D, checks documents against bundled standards data and returns XML, JSON or ClassicVRML. You can work with a complete document or edit a scene node by node in one client session.

[Extensible 3D (X3D) Graphics](https://www.web3d.org/x3d/what-x3d) is an open, royalty-free international standard for publishing, viewing, printing and archiving interactive 3D models. It also supports Humanoid Animation (HAnim) for articulated skeletons and skin.

Our paper 
*[x3d_mcp: A Model Context Protocol Server for AI-Assisted X3D Authoring](docs/Model_Context_Protocol__MCP__for_Machine_Aided_X3D_Authoring.3822516.3834882.pdf)* 
by Nikhil Narra, Rick Lentz, Nicholas Polys, and Don Brutzman
describes project motivation and details, presented at the [Web3D 2026 Conference](https://web3d.siggraph.org/2026) (13-15 October 2026, Doha Qatar).

- This paper is available in the [ACM Digital Library](https://dl.acm.org/doi/10.1145/3822516.3834882)
- Also available: [presentation slideset](docs/Presentation_x3d_mcp_Web3D2026.pdf)
- This paper was presented with
[Web3D 2026 Conference Award for Scientific Excellence](docs/BestPaperAwardWeb3d2026.pdf)
as noted in the [Web3D 22026 Awards Presentation](docs/Web3D2026AwardsCeremony.pdf).
- TODO, when released: presentation video
- [Demonstration video](docs/X3D_MCP_DemoWeb3D2026.mp4) - TODO put on Web3D Consortium YouTube

Comments are always welcome!

This project supports the [AI with X3D Special Interest Group](https://www.web3d.org/working-groups/ai-x3d) of the [Web3D Consortium](https://www.web3d.org). 
It integrates prior work from [ricklentz/x3d_mcp](https://github.com/ricklentz/x3d_mcp) and [niknarra/x3d-mcp](https://github.com/niknarra/x3d-mcp). 

For mcp protocol background, see the 
[MCP introduction](https://modelcontextprotocol.io/docs/2026-07-28/getting-started/intro) and 
[Linux Foundation Projects](https://lfprojects.org).

## Quickstart

With [Git](https://git-scm.com/downloads) and [uv](https://docs.astral.sh/uv/getting-started/installation/) installed, two commands set up the server for Claude Code.

```bash
uv tool install --python 3.12 git+https://github.com/Web3DConsortium/x3d_mcp
claude mcp add --scope user x3d -- x3d-mcp
```

Then ask for a scene, for example "Using the x3d tools, put a red sphere on a gray box, validate it and save an HTML preview."

**[The quickstart guide](QUICKSTART.md) has the full steps**, including Claude Desktop, Cursor and other clients, a hosted demo server that needs no install, a first scene and help with common problems.

## Detailed start
Use Python 3.12 or later, Git and [uv](https://docs.astral.sh/uv). From a terminal, clone the repository and run the server.

```bash
git clone https://github.com/Web3DConsortium/x3d_mcp.git
cd x3d_mcp
uv sync
uv run x3d-mcp
```

**The default stdio server waits for an MCP client.** A quiet terminal is expected. Press Ctrl+C to stop the manual launch, then [configure your client](#client-configuration) to start its own process.

### Try a scene

In the client, call `create_geometry` with these arguments.

```json
{
  "shape": "sphere",
  "size": [1.5],
  "color": [0.9, 0.1, 0.1],
  "encoding": "xml"
}
```

1. Pass the returned XML as `content` to `validate_x3d` and `validate_semantic`. The first checks the XML schema. The second reports authoring issues, such as the absence of a viewpoint.
2. Pass the same XML to `x3dom_page` and save the returned HTML to preview it in a browser. For a PNG, [enable local rendering](#optional-png-rendering).
3. Try [a table with several objects](examples/02_composed_table.md) or explore the [solar system example](examples/solar_system_x3dom.html).

### Install a local wheel

From the checkout, build the wheel and install it into a separate Python environment. The commands below use a POSIX shell.

```bash
uv build --wheel
uv venv --python 3.12 .venv-wheel
uv pip install --python .venv-wheel/bin/python dist/x3d_mcp-*.whl
.venv-wheel/bin/x3d-mcp
```

In the activated environment, `x3d-mcp` and `python -m x3d_mcp` both start the server. Point a client at the absolute path to the installed executable to use it outside the checkout. Existing configurations that launch `uv run python src/server.py` from the repository still work.

### Optional PNG rendering

For trusted scenes in a local stdio session, install the `render` extra and the browser used by [Playwright](https://playwright.dev/python/docs/browsers).

```bash
uv run --extra render python -m playwright install chromium
uv run --extra render x3d-mcp
```

For clients using `uv run`, include `"--extra", "render"` before `"x3d-mcp"` in the argument list. PNG rendering loads X_ITE 16.9.1 from a CDN. The HTML preview loads X3DOM 1.8.2 from a CDN. Both viewers may load resources referenced by the scene.

### Optional model documentation and Schematron

For trusted scenes over local stdio, install the `xslt` extra and configure a pinned Web3D stylesheet for each tool you need. Both tools check the file digest before running a local SaxonC worker. Neither stylesheet is bundled.

- [Model documentation](docs/model-documentation.md) uses `X3D_DOCUMENTATION_XSLT`. Save the HTML returned by `document_x3d` to browse the source and event routing table.
- [Schematron validation](docs/schematron.md) uses `X3D_SCHEMATRON_XSLT`. Call `validate_schematron` explicitly for additional diagnostics. Allow several GiB of memory and roughly a minute for compilation, depending on the machine.

### Streamable HTTP transport

This repository provides a self-hosted server. A shared [demo server](QUICKSTART.md#try-the-hosted-demo-server) is available for trying the tools, with no sign-in and no promise of uptime. To start a private endpoint on this machine, bind to the loopback address.

```bash
MCP_TRANSPORT=streamable-http HOST=127.0.0.1 PORT=8000 uv run x3d-mcp
```

Connect a Streamable HTTP client to `http://127.0.0.1:8000/mcp`. In another terminal, `curl http://127.0.0.1:8000/pulse` should return `{"status":"ok"}`. The root path `/` returns server information. The same endpoints are available in the [Docker image](#docker).

**Keep HTTP private or use an authenticated gateway.** The server has no built-in authentication. When `MCP_TRANSPORT` is `streamable-http` or `http`, the default `HOST` is `0.0.0.0` and the default `PORT` is `8000`.

| Capability | Local stdio | Streamable HTTP |
|---|---|---|
| Granular scene | In memory for the session | Separate in-memory scene per session |
| Document input | Inline text or a local file for tools that support paths | Inline text only |
| Interactive HTML | `x3dom_page` and `x3dom_starter` | Same, rendered in the client’s browser |
| PNG rendering | `render_image` and `render_current_scene` with the `render` extra | Disabled, including `save_path` |
| Model documentation and Schematron | Optional `xslt` extra and local stylesheets | Disabled |

On disconnect, MCP SDK 1.30.0 can log `ClosedResourceError` from the standalone SSE writer after a successful `DELETE /mcp`. In the [HTTP check](ci/check_http.py), the other client retains its scene and a new session starts empty. Investigate errors during active requests separately.

### MCP Inspector

With Node.js and `npx` available, launch the [MCP Inspector](https://modelcontextprotocol.io/docs/tools/inspector) from the checkout.

```bash
npx @modelcontextprotocol/inspector uv run x3d-mcp
```

Connect over stdio and try `list_profiles` or the [sphere example](#try-a-scene). To inspect a running HTTP server, launch `npx @modelcontextprotocol/inspector` and select Streamable HTTP with the `/mcp` URL above.

## Client Configuration

Replace `/absolute/path/to/x3d_mcp` with the checkout path. If your client cannot find `uv`, use its absolute path as the command. Keep each argument separate even when the path contains spaces.

### Claude Desktop

Merge the `x3d` entry into `mcpServers` in [Claude Desktop’s configuration](https://modelcontextprotocol.io/docs/develop/connect-local-servers) and restart the app.

- **macOS** — `~/Library/Application Support/Claude/claude_desktop_config.json`
- **Windows** — `%APPDATA%\Claude\claude_desktop_config.json`

```json
{
  "mcpServers": {
    "x3d": {
      "command": "uv",
      "args": ["run", "--directory", "/absolute/path/to/x3d_mcp", "x3d-mcp"]
    }
  }
}
```

### Claude Code

Register a [user-scoped server](https://code.claude.com/docs/en/mcp) across projects.

```bash
claude mcp add --scope user --transport stdio x3d -- uv run --directory "/absolute/path/to/x3d_mcp" x3d-mcp
```

### Cursor

Use the [same JSON configuration](#claude-desktop) in [`.cursor/mcp.json`](https://cursor.com/docs/context/mcp) at your project root.

### Other MCP Clients

Clients that accept a single stdio command can launch the server directly.

```bash
uv run --directory "/absolute/path/to/x3d_mcp" x3d-mcp
```

## Design Decisions

### Two Operating Modes

| Goal | Tool sequence | Where the scene lives |
|---|---|---|
| Generate a document | `create_geometry` for one primitive or `compose_scene` for several | The returned document. Pass it to document tools as `content`. |
| Build a scene incrementally | `reset_scene`, `create_node`, `set_field`, `add_child`, `get_scene` | The current MCP session. Save the result of `get_scene` before disconnecting. |

Workflow tools and XML editing tools return documents independently of the granular session. For an existing file, start with the `audit_scene` prompt. For a new scene, use `build_scene`.

### Validation Pipeline

The checks depend on the path into the server. The four levels below match the [evaluation harness](evaluation/ablation_matrix.py).

| Level | What it checks | Example |
|---|---|---|
| 1. X3D object construction | `x3d.py` checks constructor arguments and typed fields. | An invalid material color |
| 2. MCP input | FastMCP checks tool arguments against the tool’s input schema. | A missing `shape` argument |
| 3. XML schema | `validate_x3d` checks an XML document with `lxml` and the bundled 4.1 XSD. | A misspelled element or malformed radius |
| 4. Semantic checks | `validate_semantic` checks relationships and authoring conventions in XML. | A missing DEF, incompatible ROUTE or out-of-range face index |

Call both XML validators on a document, or `validate_current_scene` to run both on a granular scene. Supplying XML directly bypasses the X3D constructors. The semantic report separates errors, warnings and information. Check the preview too, since a valid scene can be poorly lit or out of frame.

Semantic checks also cover Shape completeness, empty groups, DEF/USE order, `containerField` placement, Script and prototype interfaces, interpolator keys, naming, malformed HTTP URLs, URL fallback order, enumeration values renamed in X3D 4.1 and viewpoints. They build on [niknarra/x3d-mcp](https://github.com/niknarra/x3d-mcp) by Nikhil Narra and Nicholas Polys of Virginia Tech and the Web3D Consortium.

### JSON Conversion

The shared JSON encoder uses X3DUOM field types to preserve numbers, booleans, vectors, arrays, explicit container fields, comments, statements and DEF/USE references. `convert_x3d` accepts XML input only. ClassicVRML output uses `x3d.py`.

For a JSON document, call `validate_x3d` with `encoding="json"`. The bundled experimental X3D 4.0 JSON Schema provides a separate validation path.

- **Compatibility mode** (default) accepts the 4.1 version label and MFString arrays for `NavigationInfo.type`, as in the [Web3D LOD example](https://www.web3d.org/x3d/content/examples/X3dForWebAuthors/Chapter03Grouping/LODExample.json). The report adds a `warning` when either exception applies.
- **Strict mode** applies the original 4.0 schema unchanged. Set `strict_json` to `true` in the tool arguments.

Use the XML validator for 4.1-specific features. Semantic validation requires XML.

### X3DUOM as Foundation

The bundled X3D Unified Object Model (X3DUOM) 4.1 describes 267 concrete nodes across 37 components. The server loads it at runtime for field types, defaults, ranges, access, inheritance and child placement. `describe_node` supplements these definitions with hints and warnings from the 4.0 tooltip profile. The [ontology tools](#semantic-query-tools) use a separate RDF graph.

## Architecture

The wheel installs the server under `x3d_mcp`. The dataset, evaluation and test commands run from a source checkout.

| Location | Responsibility |
|---|---|
| [`src/x3d_mcp/server.py`](src/x3d_mcp/server.py) | FastMCP registration, transport selection and health routes. [`__main__.py`](src/x3d_mcp/__main__.py) and the [checkout launcher](src/server.py) call the same entry point. |
| [`tools/`](src/x3d_mcp/tools) | Workflow and granular authoring, XML editing, animation, validation, queries, rendering and prompts |
| [`x3d_utils/`](src/x3d_mcp/x3d_utils) | Scene graph, typed encoding, input handling, X3DUOM, tooltips and ontology loading |
| [`validation/`](src/x3d_mcp/validation) | XML and JSON validation, semantic diagnostics and `containerField` repair |
| [`validation/schemas/`](src/x3d_mcp/validation/schemas) | Bundled schemas, DTDs, object models, tooltip profile, JSON schema and Turtle ontologies |
| [`data/`](src/x3d_mcp/data) | Compressed archive metadata, source fingerprints and exclusions |
| [`tests/`](tests) and [`ci/`](ci) | Regression tests, dependency constraints, installed-wheel checks and Web3D source pins |
| [`evaluation/`](evaluation) | Validation coverage, ontology comparisons and mesh scans |
| [`dataset/`](dataset) | Command-line utilities for preparing training data |

The bundled schemas, DTDs, X3DUOM, tooltip profile, JSON schema and ontologies are copies of the files published at [web3d.org](https://www.web3d.org/specifications/), which are authoritative. The XML Signature schema that the X3D schemas import comes from the W3C. [`ci/web3d_sources.json`](ci/web3d_sources.json) records each file's source and SHA-256, and the test suite checks the bundled bytes against it. Builds and tests never download these files. A [weekly workflow](.github/workflows/web3d-sources.yml) compares the copies with web3d.org and opens a pull request with test results when anything changes. See [updating bundled Web3D files](CONTRIBUTING.md#updating-bundled-web3d-files).

## MCP Tools

### Workflow Tools

Each call returns a new X3D document. Set `encoding` to `xml` (default), `json` or `vrml`.

| Tool | Description |
|---|---|
| `create_scene` | Create an empty scene using `description` as the title. Accepts an optional `profile`. |
| `create_geometry` | Generate one box, sphere, cone or cylinder with a material and optional transform. |
| `compose_scene` | Combine a list of primitives with optional lights, a viewpoint and a background. |

### Granular Tools

Use the returned node IDs for subsequent operations in the same session. An X3D `DEF` is the name written to the document. It is distinct from the session’s node ID.

| Tool | Description |
|---|---|
| `create_node` | Create a node by type, optionally setting its initial fields. |
| `set_field` | Set a named field. Pass vectors as lists. |
| `add_child` | Attach or reparent a node. Use `container_field` for placements such as `baseTexture`. The server rejects cycles, incompatible placements and occupied single-node fields before detaching the child. |
| `add_route` | Connect two nodes using their tracking IDs. Each must have a DEF name. Run `validate_current_scene` to check field compatibility. |
| `def_node` | Assign or rename a DEF and update its USE and ROUTE references. |
| `use_node` | Create a USE reference to a named node. |
| `remove_node` | Remove a subtree and its dependent USE references and ROUTEs. |
| `get_scene` | Serialize the session’s scene as XML, JSON or ClassicVRML. |
| `reset_scene` | Clear the session’s scene and invalidate its node IDs. |

### Validation Tools

For document checks, supply either inline `content` or a local `path` over stdio. HTTP clients must send inline content.

| Tool | Description |
|---|---|
| `validate_x3d` | Check XML against XSD or JSON against JSON Schema. Returns a JSON report with `valid` and `errors`. See [JSON modes](#json-conversion). |
| `validate_current_scene` | Run both XSD and semantic checks on the granular scene. |
| `validate_semantic` | Return a Markdown report of XML authoring issues, including [mesh diagnostics](#checking-mesh-diagnostics-against-the-example-archives). |
| `validate_schematron` | Run the [Web3D rules](docs/schematron.md) on local XML. Returns severity counts and up to 50 findings. |
| `autofix_x3d` | Return corrected XML, changes and unresolved placements. Review ambiguous choices before using the result. |

### Conversion Tools

| Tool | Description |
|---|---|
| `convert_x3d` | Pass XML in `content` with `from_encoding="xml"`. Set `to_encoding` to `json`, `vrml` or `xml`. XML output preserves the input document. |

### Query Tools

| Tool | Description |
|---|---|
| `list_nodes` | List node types, optionally filtered by component. |
| `describe_node` | Look up fields, defaults, access types, supported children, container fields and authoring hints. |
| `list_components` | Return each component’s node names and count. |
| `list_profiles` | List profile names, descriptions and documentation links. |

### Example Archives

Search **4,038 catalogued examples** or include auxiliary scene files for a total of 16,630 records across seven Web3D collections. The index works offline. The models remain at their original source.

| Tool | Description |
|---|---|
| `search_examples` | Find examples by text, collection, component, node, encoding, pattern, split, schema result and license metadata. |

Try `search_examples` with these arguments.

```json
{
  "collection": "X3dForWebAuthors",
  "node": "TimeSensor",
  "pattern": "animation-chain",
  "encoding": "turtle",
  "catalogued": true,
  "limit": 5
}
```

Read the returned `uri` as an MCP resource to see the source and encoding links, component list, license declarations and QA results. Read `x3d://examples/index` for the snapshot version and totals. See [search and export](docs/example-archives.md) and the [dataset card](docs/archive-build.md).

### Semantic Query Tools

The query tools use X3D 4.0 by default. Pass `ontology_version="4.1"` for the draft ontology. Both are available as Turtle resources at `x3d://ontology/4.0` and `x3d://ontology/4.1`. See [scene queries and examples](docs/scene-queries.md) for questions about a model's triples and the ontology comparison. For example, `node_parents("Sphere")` identifies Shape's `hasGeometry` property, the ontology name for the `geometry` field, as a possible placement. Confirm candidate placements with the XML and semantic validators.

| Tool | Description |
|---|---|
| `query_ontology` | Run SPARQL SELECT or ASK queries over the local ontology. The server provides `x3d`, `owl`, `rdf`, `rdfs` and `dcterms` prefixes. It rejects `SERVICE`, `FROM` and `FROM NAMED` clauses. |
| `query_scene_semantics` | Query supplied `scene_ttl` and the selected ontology together with SELECT or ASK. Use `scene:` for the scene's default namespace and `x3do:` for the ontology. Each call uses its own graph. |
| `node_parents` | List candidate parent classes and the fields that accept a node type. |
| `describe_ontology_term` | Inspect a class or property, including its hierarchy, domains, ranges and inverse properties. |

### Render Tools

| Tool | Description |
|---|---|
| `document_x3d` | Generate a [static HTML listing](docs/model-documentation.md) with tooltips, DEF/USE navigation and event routing for a trusted model. |
| `x3dom_page` | Wrap a full document or scene fragment in HTML for interactive browser viewing. Adapted from [niknarra/x3d-mcp](https://github.com/niknarra/x3d-mcp). |
| `x3dom_starter` | Return a starter HTML page with an example scene. |
| `render_image` | Render a PNG in local stdio mode. Supply `content` or `path`. A file path lets relative textures and inline scenes resolve from the source directory. |
| `render_current_scene` | Render the current session’s granular scene to PNG in local stdio mode. |

Both PNG tools require [Playwright and Chromium](#optional-png-rendering). Pass `save_path` to also write a local copy.

### Scene Manipulation Tools

These tools return a modified XML document. Pass that result to the next tool and save the final XML yourself. On stdio, `content` can also be the path to an existing `.x3d` file.

| Tool | Description |
|---|---|
| `modify_x3d_node` | Update a node by DEF. Pass `field_changes` as a JSON object encoded as a string, such as `{"translation":[1,2,3]}`. The tool rejects unknown fields, node-valued fields, nulls and nested objects. Adapted from [niknarra/x3d-mcp](https://github.com/niknarra/x3d-mcp). |
| `remove_x3d_node` | Remove a node and its children by DEF name or by node type and index. |
| `move_x3d_node` | Reparent a named node. An empty `new_parent_def` moves it to the scene root. The tool rejects cycles. |

### Animation Tools

Animation tools operate on XML documents. They build on [niknarra/x3d-mcp](https://github.com/niknarra/x3d-mcp).

| Tool | Description |
|---|---|
| `animate_x3d_node` | Add a TimeSensor, a field-appropriate interpolator and two ROUTEs. Repeating the call adds a new chain with unique DEF names and leaves the previous chain in place. |
| `add_x3d_route` | Check DEF names, field existence, access types and matching field types before inserting a ROUTE. |
| `x3d_animation_info` | Read an overview or request `interpolators`, `timesensor`, `routes` or `examples`. |

## MCP Prompts

These four prompts guide a client through a sequence of calls. They are adapted from [niknarra/x3d-mcp](https://github.com/niknarra/x3d-mcp).

| Prompt | Argument | Goal |
|---|---|---|
| `build_scene` | `description` | Choose an authoring mode, build a scene, validate and preview it. |
| `audit_scene` | `content` | Inspect an existing document, apply corrections and validate again. |
| `animate_scene` | `target_description` | Select a target field, build an animation and inspect the result. |
| `convert_to_x3dom` | None | Turn a scene into an interactive HTML page. |

## Dataset Pipeline

To export the [Example Archives metadata](docs/example-archives.md) and check split integrity, run the following command from the repository root.

```sh
python -m dataset.export_archives --output-dir build/example-archives
```

The three JSONL partitions, `qa.json` and `manifest.json` support retrieval and dataset research. Review each source license before training or redistributing models.

### Instruction examples

Run these commands from the checkout. They prepare JSONL training examples independently of the MCP server.

### Schema Normalization

Normalize mixed-type metadata fields and check the resulting records.

```bash
uv run python -m dataset.normalize input.jsonl output.jsonl --report
uv run python -m dataset.validate_schema output.jsonl
```

### Augmentation

Control instruction diversity, X3D mutation and the token budget.

```bash
uv run python -m dataset.augment base.jsonl augmented.jsonl \
    --ratio 5 --seed 42 \
    --instruction-diversity 0.5 \
    --x3d-mutation 0.3 \
    --max-tokens 8192
```

### Filtering

Filter by source and token budget.

```bash
uv run python -m dataset.filter input.jsonl output.jsonl --source original --max-tokens 8192
```

### Numeric Sequence Generation

Generate and validate examples with long numerical sequences for IndexedFaceSet, Extrusion and Interpolator nodes.

```bash
uv run python -m dataset.generate output.jsonl \
    --type all --count 50 --complexity mixed \
    --validate --seed 42
```

## X3D Standard Reference

This server targets **X3D version 4.1** (candidate draft, building on ISO/IEC 19775-1:2023 v4.0).

### Supported Encodings

| Encoding | Extension | Spec |
|----------|-----------|------|
| XML | `.x3d` | ISO/IEC 19776-1 |
| JSON | `.x3dj` | ISO/IEC 19776-5 |
| ClassicVRML | `.x3dv` | ISO/IEC 19776-2 |

### Profiles

`create_geometry`, `compose_scene` and the granular scene use `Interchange`. `create_scene` accepts an explicit profile. When adding animation, scripting or other components to an existing document, check the declared profile yourself. The tools leave it unchanged.

Use `list_profiles` to explore Core, Interchange, CADInterchange, Interactive, Immersive, MedicalInterchange, MPEG4Interactive and Full.

### Components

Use `list_components` for the complete inventory or `list_nodes(component="Geometry3D")` for a single component. See the [node reference](docs/x3d-node-reference.md) for descriptions.

## Dependencies

[`pyproject.toml`](pyproject.toml) defines the installation requirements. [`ci/minimum.txt`](ci/minimum.txt) records the minimum direct runtime versions used for testing.

| Package | Version | Purpose |
|---|---|---|
| `mcp` | `>=1.27.1,<2` | FastMCP server, sessions and transports |
| `x3d` | `>=4.0.65.8,<5` | X3D objects, type checking, XML and ClassicVRML serialization |
| `lxml` | `>=6.0` | XML parsing, editing and XSD validation |
| `xmlschema` | `>=4.3` | Additional Python XML Schema library |
| `jsonschema` | `>=4.26` | JSON Schema validation |
| `rdflib` | `>=7.0` | RDF graph and SPARQL queries |
| `playwright` | `>=1.40`, optional `render` extra | Headless Chromium for local PNG rendering |
| `saxonche` | `==12.10.1`, optional `xslt` extra | Local XSLT processing for model documentation and Schematron |
| `pytest` and `packaging` | `>=8.0` and `>=24`, optional `dev` extra | Test runner and dependency checks |

## Docker

Build the HTTP server with [`Dockerfile`](Dockerfile) and publish its port only on the local machine.

```bash
docker build -t x3d-mcp .
docker run --rm -p 127.0.0.1:8000:8000 x3d-mcp
```

Use the [HTTP endpoint and health check](#streamable-http-transport) above. See [self-hosting](DEPLOYMENT.md) for the Docker integration check and shared deployment considerations. Docker Compose uses the separate [test image](Dockerfile.test).

## Testing and Evaluation

Run the standard suite from the checkout with either uv or [Docker Compose](https://docs.docker.com/reference/cli/docker/compose/up).

```bash
uv run --extra dev python -m pytest -q
```

```bash
docker compose up --build --exit-code-from app
```

Both configurations omit browser and SaxonC dependencies by default. Tests requiring a real stylesheet run only when the corresponding local file is configured. To include the headless rendering tests, install Chromium and run with both extras.

```bash
uv run --extra render python -m playwright install chromium
uv run --extra dev --extra render python -m pytest -q
```

[GitHub Actions](.github/workflows/test.yml) tests Python 3.12 with the [minimum runtime dependencies](ci/minimum.txt) and Python 3.14 with the latest compatible runtime releases, Chromium and the pinned SaxonC version. It also runs the Docker test suite and checks the production image with [two HTTP clients](ci/check_http.py).

After [installing the wheel](#install-a-local-wheel), run [`ci/check_install.py`](ci/check_install.py) from outside the checkout. It checks the package namespace and exercises both entry points over stdio.

```bash
(
  repo="$PWD"
  . .venv-wheel/bin/activate
  cd .. && python -I "$repo/ci/check_install.py"
)
```

The evaluation commands measure which checks detect example faults and compare ontology predictions with XSD validation.

```bash
uv run python -m evaluation.ablation_matrix
uv run python -m evaluation.cross_validate_ontology --ontology-version both
```

### Checking mesh diagnostics against the Example Archives

Start with the repository examples, or point the scanner at locally downloaded [Web3D Example Archives](https://www.web3d.org/x3d/content/examples/X3dResources.html#Examples).

```bash
uv run python -m evaluation.coordindex_archives examples/scenes
uv run python -m evaluation.coordindex_archives --verbose path/to/X3dExamples*.zip
```

See the [results for seven archives](docs/roadmap.md#archive-results). The scanner reads individual XML scenes, directories and ZIP files in place without rendering or following external references. It reports parse failures separately from mesh diagnostics. Use `--verbose` for individual findings. If a trusted archive exceeds the XML parser’s attribute size limit, rerun it with `--large-files`.

`IndexedFaceSet` checks cover known index bounds and malformed faces. The checker skips bounds it cannot determine because a prototype, IS binding or ROUTE supplies the data. A face with fewer than three distinct indices is an error. Other repeated indices within a face trigger a warning. Reports for degenerate faces and repeated vertices give the count and up to three zero-based face numbers per mesh. Distinct indices at coincident positions require a separate geometry check.

## Reference Documentation

| Document | Description |
|----------|-------------|
| [docs/roadmap.md](docs/roadmap.md) | Planned work and issue tracking |
| [docs/releasing.md](docs/releasing.md) | Build and verify a release candidate, then promote tested distributions manually |
| [docs/x3d-standard-overview.md](docs/x3d-standard-overview.md) | ISO standards, scene graph architecture, profiles, components, field types, execution model |
| [docs/x3d-file-structure.md](docs/x3d-file-structure.md) | Minimal valid files (XML/JSON/VRML), DOCTYPE declarations, encoding rules, 4-layer validation |
| [docs/x3d-node-reference.md](docs/x3d-node-reference.md) | All ~260 nodes organized by component with descriptions |
| [docs/x3d-examples.md](docs/x3d-examples.md) | Code patterns from hello world through PBR and animation. Links to 4,142+ Web3D example scenes |
| [docs/x3d-tools-and-references.md](docs/x3d-tools-and-references.md) | URLs for schemas, DTDs, X3DUOM, validators, viewers, converters, libraries |
| [docs/x3d-validation-strategy.md](docs/x3d-validation-strategy.md) | Design notes covering XSD, container fields and optional Schematron integration |
| [docs/ecosystem-research.md](docs/ecosystem-research.md) | Survey of existing tools, Python vs TypeScript analysis, community resources |

## External References

- [X3D Specification (v4.1 draft)](https://www.web3d.org/specifications/X3Dv4Draft/ISO-IEC19775-1v4.1-CD/Part01/Architecture.html)
- [X3D Specification (v4.0)](https://www.web3d.org/specifications/X3Dv4Draft/ISO-IEC19775-1v4-WD2/Part01/Architecture.html)
- [X3D Tooltips (HTML)](https://www.web3d.org/x3d/tooltips/X3dTooltips.html)
- [X3D Tooltips Profile (XML)](https://www.web3d.org/x3d/tooltips/x3d-4.0.profile.xml)
- [X3D Examples Archive](https://www.web3d.org/x3d/content/examples/X3dForAdvancedModeling)
- [X3D Resources](https://www.web3d.org/x3d/content/examples/X3dResources.html)
- [X3D Schemas and DTDs](https://www.web3d.org/specifications)
- [X3D Unified Object Model](https://www.web3d.org/specifications/X3DUOM.html)
- [X3D Schematron QA](https://www.web3d.org/x3d/tools/schematron/X3dSchematron.html)
- [X3D JSON Encoding (19776-5)](https://www.web3d.org/documents/specifications/19776-5/V3.3/Part05/concepts.html)
- [x3d.py Python Package](https://www.web3d.org/x3d/stylesheets/python/python.html)
- [MCP Specification](https://modelcontextprotocol.io/specification/2025-11-25)
- [FastMCP Documentation](https://gofastmcp.com/servers/tools)
- [Web3D Consortium](https://www.web3d.org)

## Acknowledgments

These features draw on guidance from **Nikhil Narra** ([@niknarra](https://github.com/niknarra)), **Nicholas Polys** ([@npolys](https://github.com/npolys)), and **Don Brutzman** ([@brutzman](https://github.com/brutzman)) of the Web3D Consortium and X3D AI Working Group.

- **Semantic validation** (Validation Tools, Layer 4 of the pipeline) — DEF/USE consistency, ROUTE validity, Shape completeness, empty-group detection, missing-Viewpoint advisory
- **Animation tools** — TimeSensor + Interpolator + ROUTE chain auto-generation, single ROUTE insertion with type checking, animation reference docs
- **X3DOM rendering** — standalone HTML page wrapper for browser preview
- **Scene CRUD** — modify/remove/move operations on serialized X3D content with cycle detection
- **MCP guided prompts** — `build_scene`, `audit_scene`, `animate_scene`, `convert_to_x3dom`

The reference implementation is [niknarra/x3d-mcp](https://github.com/niknarra/x3d-mcp). Two related publications explore performance testing and spatial reasoning.

- Nikhil Narra, Anuj Marisetty, Nicholas Polys, and Ben Sandbrook. **X3Test: A Headless Browser-Based Framework for Automated Performance Benchmarking of X3D/X3DOM Scenes.** *Proceedings of the 30th International Conference on 3D Web Technology (Web3D '25)*, Siena, Italy, September 9–10, 2025. ACM, ISBN 979-8-4007-2038-3. [doi:10.1145/3746237.3746315](https://doi.org/10.1145/3746237.3746315) — 3rd place, Web3D 2025 Tools Competition. See the [VT-Visionarium/X3Test](https://github.com/VT-Visionarium/X3Test) repository and the [VTechworks copy](https://vtechworks.lib.vt.edu/items/471dddd8-7665-4e6f-a8f5-7f9276213835).
- Earlier work on visual and spatial knowledge in LLMs appeared under [doi:10.1145/3665318.3677159](https://doi.org/10.1145/3665318.3677159), with the [LLM-generated X3D Model Browser](https://metagrid1.sv.vt.edu/~bsandbro/x3dgen/all_models) as an empirical artifact.

Coordination continues via the X3D AI Working Group ([ai@web3d.org](https://web3d.org/mailman/listinfo/ai_web3d.org)) and the Web3D Consortium.

## License

[Web3D Consortium Open-Source License](https://www.web3d.org/license) — see [LICENSE](LICENSE).
