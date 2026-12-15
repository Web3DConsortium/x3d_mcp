# Releasing X3D MCP

The [test workflow](../.github/workflows/test.yml) builds and checks distributions. It never publishes them. The [release workflow](../.github/workflows/release.yml) is manual. Its default target, `verify`, performs read-only checks. Pushing a commit or creating a tag does not release anything.

## Prepare the candidate

1. Update the version in [pyproject.toml](../pyproject.toml) and both version fields in [server.json](../server.json). Review [the package description](../PYPI.md), [license](../LICENSE) and [changelog](../CHANGELOG.md). Keep the MCP ownership comment in the package description.
2. Run the [test suite](../README.md#testing-and-evaluation). Check that the optional features remain optional in a clean installation.
3. From a clean checkout with [uv](https://docs.astral.sh/uv/) and the [MCP publisher](https://modelcontextprotocol.io/registry/quickstart) installed, stage both distributions in a new directory.

```sh
stage=$(mktemp -d)
uv build --out-dir "$stage/dist"
uvx twine check --strict "$stage"/dist/*
uv run --no-project --python 3.12 python ci/check_release.py --dist "$stage/dist"
mcp-publisher validate server.json
uv venv --python 3.12 "$stage/venv"
uv pip install --python "$stage/venv/bin/python" "$stage"/dist/*.whl
( . "$stage/venv/bin/activate" && python -I ci/check_install.py )
```

CI builds the wheel from the source archive. It checks metadata, the license, the bundled standards files, the two Python launch commands and the registry manifest. Record the successful **push to main** run ID from [Actions](https://github.com/Web3DConsortium/x3d_mcp/actions/workflows/test.yml) and the distribution SHA-256 values. Use that run for every destination.

## Configure publishing before the first release

- Confirm that Web3D Consortium maintainers control the project name `x3d-mcp` on both indexes. Configure [trusted publishing](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/) on TestPyPI and PyPI separately. Use owner `Web3DConsortium`, repository `x3d_mcp`, workflow `release.yml` and environment `testpypi` or `pypi` respectively.
- Configure reviewers and tag restrictions on GitHub environments `testpypi`, `pypi`, `ghcr` and `registry`. Protect release tags. Confirm organization package write access and the desired container visibility. Publishing a container does not deploy a hosted service.
- The registry uses [GitHub Actions OIDC](https://modelcontextprotocol.io/registry/github-actions) for the repository owner. The [PyPI ownership marker](https://modelcontextprotocol.io/registry/package-types) must exactly match `io.github.Web3DConsortium/x3d-mcp`. There is no remote endpoint in the manifest.

## Promote a release

After approval, tag the tested commit `v<version>` and push the tag. Start **Promote a tested X3D MCP release** from that tag, supplying the main run ID. Select one target per dispatch. For example, this command only verifies a candidate.

```sh
gh workflow run release.yml --ref v0.1.0 -f run_id="$RUN_ID" -f target=verify
```

| Target | Effect and verification |
|---|---|
| `verify` | Check tag, version, CI origin and artifact contents. Compare the printed hashes with the test run. |
| `testpypi` | Upload the tested wheel and source archive to TestPyPI. Download the exact wheel, check its hash and test installation in a fresh environment with dependencies resolved from PyPI. |
| `pypi` | Compare both files with TestPyPI, then upload the same bytes to PyPI. Verify `uvx x3d-mcp@<version>` in an MCP client. |
| `ghcr` | Verify PyPI hashes, build the Linux x86-64 image from the tag, run the HTTP integration test and push `ghcr.io/web3dconsortium/x3d_mcp:<version>`. Check visibility and record its digest. |
| `registry` | Verify PyPI hashes, revalidate the manifest and publish the stdio package reference. Check the resulting listing. |

Stop if an index disagrees with the staged hashes. Fix the cause and prepare a new version if an artifact has already been published. Keep the version tag and release notes aligned with the distributed files.
