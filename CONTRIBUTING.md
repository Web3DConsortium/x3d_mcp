# Contributing to x3d_mcp

## Issue lifecycle

Each issue follows the same three-step pattern:

1. **Plan comment** — post the implementation plan as a comment on the issue before writing code: problem, approach, files to be changed, tests to be added.
2. **Implement** — code on the host, tests in Docker.
3. **Test evidence comment** — after `docker compose up --build` passes, post a comment with the relevant test names and the final `N passed` line. Save the full container log to `output/logs/<issue-number>.log` and commit it.

The closing commit references the issue with `Closes #N` so it auto-closes on push to `main`.

## Testing

Docker Compose uses [Dockerfile.test](Dockerfile.test) to run pytest in a clean container. The separate [Dockerfile](Dockerfile) builds the [HTTP server](README.md#docker).

```bash
docker compose up --build --exit-code-from app
```

Commit the per-issue log in `output/logs/<issue-number>.log`. The [CI workflow](.github/workflows/test.yml) also runs Docker Compose and checks the production HTTP image.

For local development, see [testing and evaluation](README.md#testing-and-evaluation). Run `uv run --extra dev python -m pytest -q` for the default suite. Install Chromium and the render extra for the PNG tests. Keep [ci/minimum.txt](ci/minimum.txt) in sync with the lower bounds in `pyproject.toml`. Test the installed wheel with [ci/check_install.py](ci/check_install.py) to catch missing data and import errors.

For semantic checks, include both valid and invalid scenes. Document the coverage gap in the [ablation matrix](evaluation/ablation_matrix.py) and review affected [archive examples](docs/roadmap.md#archive-results) before promoting a warning to an error.

## Updating bundled Web3D files

The files in [`src/x3d_mcp/validation/schemas/`](src/x3d_mcp/validation/schemas) are copies of files published at web3d.org, plus the W3C XML Signature schema. The published files are authoritative, so do not edit the copies. [`ci/web3d_sources.json`](ci/web3d_sources.json) records each file's URL, SHA-256 and upstream Last-Modified date. The default suite fails if a bundled file differs from its recorded digest or a new file has no entry. List a file without an upstream copy under `local_only` with a reason.

Compare the copies with the published files, then replace the changed ones and their manifest entries:

```bash
python -I ci/check_web3d_sources.py
python -I ci/check_web3d_sources.py --update
uv run --extra dev python -m pytest -q
```

`--summary PATH` also writes a Markdown summary for the pull request. An entry's optional `pins` list names SHA-256 string constants to rewrite with the file, for example `[{"file": "src/x3d_mcp/validation/tidy.py", "name": "STYLESHEET_SHA256"}]`. Fix tests that change because of new specification content. Report suspected upstream errors to the Web3D Consortium rather than patching the copies.

The [Web3D sources workflow](.github/workflows/web3d-sources.yml) runs these steps every Monday and opens or updates a pull request from `update/web3d-sources` with the summary and test results. It needs **Allow GitHub Actions to create and approve pull requests** under Settings > Actions > General. A pull request opened with `GITHUB_TOKEN` does not trigger the Test workflow, so run that workflow on the branch or push a commit before merging.

## Commit messages

- Sentence-case subject, no conventional-commit prefix (`feat:`, `fix:` etc.). Match the existing log style.
- Body explains *why*, not what.
- Reference the originating mailing-list discussion or contributor when the work came from outside the repo.
- Do **not** add `Co-Authored-By:` trailers for AI assistants. This project ships under the Web3D Consortium Open-Source License; commits should attribute only the human authors.

## Labels — what not to use

Do **not** apply `help wanted` or `good first issue` to issues on this repo. Both labels are aggressively scraped by bounty-farming accounts that drop LLM-generated "I can have a PR ready in N days" comments without producing any code (see the hidden-as-spam comment thread on #13 for an example pattern).

If an issue is genuinely waiting on community input from the X3D AI WG / Web3D Consortium, use `question` and explain in the issue body who you're waiting on. The deferral comment carries the meaning; the label does not need to.

## Docs

When changing behaviour that's described in `README.md` or `docs/`, update the prose in the same commit. The README "Validation Pipeline", "Architecture", and Dependencies sections are load-bearing — they're how the WG reviews this work.

## Secrets

`.env` is in `.gitignore`. Never stage it. When adding new env vars, document them in the README and reference them in `docker-compose.yml` if the test runner needs them.
