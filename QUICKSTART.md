# Quickstart

Make your first X3D scene by asking an AI assistant for it. x3d_mcp gives the assistant tools to build, check, animate and preview X3D. You do not need to know X3D or Python, or to download this repository by hand.

This project is in active development. Check important results before you rely on them.

There are two ways to connect:

- **Install it on your computer** (steps 1 and 2). It works offline and can save files for you. Use this for real work.
- **[Try the hosted demo server](#try-the-hosted-demo-server)**. Nothing to install, but it is shared and has no sign-in.

## 1. Install

You need [Git](https://git-scm.com/downloads) and [uv](https://docs.astral.sh/uv/getting-started/installation/). uv downloads Python if you do not have a suitable version.

In a terminal, run this command.

```bash
uv tool install --python 3.12 git+https://github.com/Web3DConsortium/x3d_mcp
```

Then find the folder that holds the installed `x3d-mcp` program. You may need it in the next step.

```bash
uv tool dir --bin
```

## 2. Connect your assistant

Choose the one you use. The assistant starts and stops the server for you.

### Claude Code

```bash
claude mcp add --scope user x3d -- x3d-mcp
```

Run `claude mcp list`. The `x3d` line should say `Connected`.

### Claude Desktop

1. Open **Settings**, then **Developer**, then **Edit Config**. This shows the file `claude_desktop_config.json`.
2. Add the `x3d` entry below. If the file already has an `mcpServers` section, add only the `x3d` entry to it.
3. Replace `/path/from/step/1` with the folder from step 1.
4. Quit Claude Desktop fully and open it again.

```json
{
  "mcpServers": {
    "x3d": {
      "command": "/path/from/step/1/x3d-mcp"
    }
  }
}
```

On Windows, the program is `x3d-mcp.exe`. Write each backslash twice, for example `"C:\\Users\\you\\.local\\bin\\x3d-mcp.exe"`.

### Cursor

Put the same JSON in `.cursor/mcp.json` in your project folder.

### Other assistants

Any client that supports local (stdio) MCP servers can run `x3d-mcp`. It needs no arguments.

### Try the hosted demo server

A demo server runs at `https://x3d-mcp.onrender.com/mcp`. Your assistant connects to it over the internet, so you can skip step 1.

**Read this first:**

- The server is shared and has no sign-in. Do not send scenes that you want to keep private.
- It is a demo, with no promise that it is up or current. A restart clears every scene that is in progress.
- The first request after a quiet period can take up to a minute while the server starts.
- It cannot read or write files on your computer, and it cannot make PNG images. Ask the assistant to show the X3D or HTML, then save it yourself.

**Claude Code**

```bash
claude mcp add --scope user --transport http x3d https://x3d-mcp.onrender.com/mcp
```

Run `claude mcp list`. The `x3d` line should say `Connected`.

**Claude Desktop or claude.ai**

Open **Settings**, then **Connectors**, then **Add custom connector**. Enter the name `x3d` and the URL `https://x3d-mcp.onrender.com/mcp`.

**Cursor**

Put this in `.cursor/mcp.json` in your project folder.

```json
{
  "mcpServers": {
    "x3d": {
      "url": "https://x3d-mcp.onrender.com/mcp"
    }
  }
}
```

**Other assistants**

Use a client that supports remote MCP servers over Streamable HTTP, and give it the URL above.

To stop using the demo server, remove the `x3d` entry from your assistant. In Claude Code, run `claude mcp remove --scope user x3d`.

## 3. Make a scene

Paste this request into a new chat.

> Using the x3d tools, put a red sphere on top of a gray box, with a light, a viewpoint and a pale blue background. Validate the scene. Then save it as scene.x3d and save an HTML preview as scene.html.

Open `scene.html` in a web browser. You should see the sphere resting on the box. Drag to look around it. The preview needs an internet connection because it loads the X3DOM viewer.

If your assistant cannot save files, or you use the hosted demo server, the assistant may only show the HTML. Copy the text into a new file named `scene.html`.

## 4. Try more

- "Animate the sphere so that it rises for three seconds, and repeat the movement."
- "Check my scene for problems and explain each one." Paste your X3D file with the request.
- "Which X3D nodes can I put inside a Transform?"
- "Find Web3D example scenes that use a TimeSensor."

## If something goes wrong

| Problem | What to do |
|---|---|
| `uv` or `git` is not found | Install it from the links in step 1, then open a new terminal. |
| `x3d-mcp` is not found, or the server does not connect | Use the full path to the program, as in the Claude Desktop example. You can also run `uv tool update-shell`, then open a new terminal. |
| `x3d-mcp` prints little and seems to hang in a terminal | This is normal. It is waiting for an assistant. Press Ctrl+C to stop it. |
| The assistant writes X3D without the tools | Start the request with "Using the x3d tools". Start a new chat if you connected the server during this one. |
| The hosted demo server does not connect, or a request times out | Wait a minute and try again, because the server may be starting. If it still fails, install the server on your computer (steps 1 and 2). |
| The preview is blank | Check your internet connection. Then ask the assistant to add a light and a viewpoint that faces the objects. |

Still stuck? [Open an issue](https://github.com/Web3DConsortium/x3d_mcp/issues) with your operating system, your assistant and the error message.

## Update or remove

```bash
uv tool upgrade x3d-mcp
```

```bash
uv tool uninstall x3d-mcp
```

After you uninstall it, also remove the `x3d` entry from your assistant. In Claude Code, run `claude mcp remove --scope user x3d`.

## Learn more

- [All tools](README.md#mcp-tools)
- [PNG rendering and other options](README.md#optional-png-rendering)
- [Worked example: a table with several objects](examples/02_composed_table.md)
- [Run from a source checkout](README.md#detailed-start)
- [Host a server for other people](DEPLOYMENT.md)
- [Contribute to x3d_mcp](CONTRIBUTING.md)
