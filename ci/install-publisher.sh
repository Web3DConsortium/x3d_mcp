#!/usr/bin/env bash
# Install the verified Linux x86-64 MCP Registry CLI in a private CI temp directory.
set -euo pipefail
version=v1.8.33
sha=826bc9bcb14468966d32860c3009b1f47457ada2a07315d33e7a48efebb423d2
file=mcp-publisher_linux_amd64.tar.gz
cd "${RUNNER_TEMP:?}"
curl --fail --silent --show-error --location --retry 3 \
  "https://github.com/modelcontextprotocol/registry/releases/download/$version/$file" -o "$file"
echo "$sha  $file" | sha256sum --check -
tar -xzf "$file" mcp-publisher
