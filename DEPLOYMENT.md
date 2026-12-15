# Running X3D MCP

X3D MCP is self-hosted. The project supplies software and setup instructions. A working group demo, if available, carries no promise of uptime or long-term storage.

## Local authoring

Use [stdio](README.md#quickstart) for personal work. The client starts a server process and owns its lifetime. Save the output of `get_scene` before closing the session. A path refers to a file on the server machine.

Local tools run with the permissions of the current user. Review scene sources and referenced resources before previewing a model. A browser can retrieve textures, scripts, media and other linked models. PNG previews also load the X_ITE viewer from a CDN.

The optional [documentation](docs/model-documentation.md) and [Schematron](docs/schematron.md) tools use a separate local process and operator-supplied stylesheets with pinned SHA-256 digests. Configure only the tools you need. Plan for several GiB of memory for the full Schematron rules.

## Self-hosted Docker

From the repository root, build the server and publish its port on the host's loopback interface.

```sh
docker build -t x3d-mcp:local .
docker run --rm --name x3d-mcp -p 127.0.0.1:8000:8000 x3d-mcp:local
```

The container runs as an unprivileged user. Its listener binds to all interfaces **inside** the container. The loopback mapping limits the published port to this host. In another terminal, check readiness and exercise the server.

```sh
curl --fail http://127.0.0.1:8000/pulse
docker exec -i x3d-mcp python -I - < ci/check_http.py
```

Connect a Streamable HTTP client to `http://127.0.0.1:8000/mcp`. The health check at `/pulse` only confirms that the process can respond. The [integration test](ci/check_http.py) also verifies authoring, validation and session isolation. To stop the container, run `docker stop x3d-mcp`.

### Operating a shared instance

The HTTP server has **no built-in authentication**. Keep the listener private. To share it, put an authenticated TLS gateway in front of it. Limit request size, traffic and process resources. Treat scene contents as private and keep them out of request logs. Configure the gateway to pass MCP headers, support streaming responses and route each session to the same process. A restart clears all in-memory scenes.

HTTP clients supply inline data. Server-side file access through tool paths, PNG generation and both XSLT tools are disabled. Browser preview tools return HTML to the client. Open it only for scenes you trust. Scene queries operate on supplied Turtle data and the local ontology.

## Releases

See the [release guide](docs/releasing.md) for how maintainers stage and verify packages. Until an image version is published, build the Dockerfile from the desired repository revision.
