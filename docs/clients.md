# Connect other MCP clients

For Safari, follow the [macOS build and client setup](safari.md) first. Use the Safari arguments
for that server. The examples below use Chrome.

[Install the extension and register the host](../README.md#install) once per user account.
For Hermes, follow the [Hermes guide](hermes.md). For other clients, open a terminal
in the project folder and run the following command.

```sh
uv run --no-sync agents-chrome-setup show
```

Copy the absolute path after **MCP command**. Replace the sample path in the relevant
configuration below. Merge the entry into your existing configuration to preserve other servers.

| Platform | Example executable path |
| --- | --- |
| Windows | `C:/Tools/agents-chrome-connect/.venv/Scripts/agents-chrome-mcp.exe` |
| macOS | `/Users/alex/agents-chrome-connect/.venv/bin/agents-chrome-mcp` |
| Linux | `/home/alex/agents-chrome-connect/.venv/bin/agents-chrome-mcp` |

The process that starts the server must run on the same computer, in the same operating system,
and under the same user account as Chrome. A cloud agent or remote Gateway cannot reach the local
connection directly. All connected clients share one agent window and one list of approved sites.

## OpenCode

Run `opencode --version` first. Choose the matching configuration format.
For a project-specific setup, open the project where you use OpenCode and edit its configuration.
Keep machine-specific paths out of shared repositories.

### OpenCode 1.x

In `opencode.json`, place the server directly under `mcp`. This format was tested with OpenCode 1.2.27.

```json
{
  "mcp": {
    "agents_chrome": {
      "type": "local",
      "command": ["C:/Tools/agents-chrome-connect/.venv/Scripts/agents-chrome-mcp.exe"],
      "enabled": true,
      "timeout": 15000
    }
  }
}
```

### OpenCode 2.x

Use `mcp.servers` in `opencode.jsonc`. The [OpenCode MCP guide](https://opencode.ai/docs/mcp-servers/)
also covers the command-line setup and project overrides.

```json
{
  "mcp": {
    "servers": {
      "agents_chrome": {
        "type": "local",
        "command": ["/home/alex/agents-chrome-connect/.venv/bin/agents-chrome-mcp"]
      }
    }
  }
}
```

Run `opencode mcp list` from the configured project. Look for `agents_chrome` with the status
`connected`. Start a new session and [test a browser request](#test-a-browser-request).

## OpenClaw

Use a local OpenClaw Gateway and a runtime that supports configured stdio tools.
Check `openclaw mcp --help` for the `add` and `doctor` commands.
Run the appropriate commands from the Agents Chrome Connect folder.

### Windows PowerShell

```powershell
openclaw mcp add agents_chrome --command "$PWD\.venv\Scripts\agents-chrome-mcp.exe"
openclaw mcp doctor agents_chrome --probe
```

### macOS or Linux

```sh
openclaw mcp add agents_chrome --command "$PWD/.venv/bin/agents-chrome-mcp"
openclaw mcp doctor agents_chrome --probe
```

The Gateway must be able to launch the executable. If the probe succeeds but tools are missing,
check the agent’s tool policy and runtime. See the [OpenClaw MCP guide](https://docs.openclaw.ai/tools/mcp)
and [CLI reference](https://docs.openclaw.ai/cli/mcp/registry) for configuration and diagnostics.

## Other stdio clients

Choose a local MCP server with `stdio` transport. Set the command to the absolute executable
path and leave the arguments empty. Clients that use `mcpServers` can use this JSON layout.

```json
{
  "mcpServers": {
    "agents_chrome": {
      "command": "/Users/alex/agents-chrome-connect/.venv/bin/agents-chrome-mcp",
      "args": []
    }
  }
}
```

On Windows, use forward slashes or escape each backslash in JSON. No server URL or API key
is required. If the client only supports remote HTTP servers, this connector cannot be used directly.

## Test a browser request

1. Open [Example Domain](https://example.org/) in a regular Chrome tab.
2. Open **Agents Chrome Connect**. Click **Connect** if disconnected, then **Allow https://example.org**
   if the site is missing from the list. Confirm the request in Chrome.
3. Start a new agent session and ask it to use the connector.

> Use the agents_chrome MCP tools to find the open example.org tab. Read the title and first
> paragraph without changing the tab.

Expect the title **Example Domain**. Click **Revoke** for the test site when you finish.
If the client connects but cannot see the page, check the [troubleshooting guide](../README.md#troubleshooting).
