# Connect Hermes Agent to Chrome

Using Safari on a Mac? Follow the [Safari guide for Hermes](safari.md#connect-hermes) instead.
You can keep separate MCP entries for both browsers.

This guide connects [Hermes Agent](https://hermesagent.com/docs/getting-started/installation)
to Chrome through Agents Chrome Connect. You can let Hermes read existing tabs or give it a
separate window for opening and managing pages.

Use the same desktop computer, operating system, and user account for Chrome and Hermes.
For example, if Chrome runs on Windows, run these steps in Windows PowerShell with a native
Windows installation of Hermes. A remote server, container, or separate WSL environment cannot
use the host’s local connection by default.

## 1. Check your installation

Install Google Chrome 123 or later, [uv](https://docs.astral.sh/uv/), and Hermes Agent.
Open a terminal in the Agents Chrome Connect folder that contains `pyproject.toml`.
Run the following checks in the Hermes profile you intend to use.

```sh
uv --version
hermes mcp --help
hermes mcp list
```

If a command is missing, finish installing that tool and reopen the terminal.
If you already use a server called `chrome_tabs`, see [Keep an existing server name](#keep-an-existing-server-name)
before adding another entry.

## 2. Set up Chrome

If the extension already says **Connected to the local host**, skip to step 3.
Otherwise, run these commands from the project folder. The first command installs Python 3.13
if needed and creates the project’s virtual environment.

```sh
uv sync --frozen --no-dev --python 3.13
uv run --no-sync agents-chrome-setup register
```

1. Open `chrome://extensions` and enable **Developer mode**.
2. Click **Load unpacked** and select the project’s [extension](../extension) folder.
3. In the Chrome Extensions menu, open **Agents Chrome Connect** and click **Connect**.
4. Check for **Connected to the local host.** Click **Connect** again after restarting Chrome
   or reloading the extension.

Chrome launches `agents-chrome-host`. Hermes launches `agents-chrome-mcp`.
To see the absolute path for Hermes, run `uv run --no-sync agents-chrome-setup show`
and look for **MCP command**.

## 3. Add the MCP server to Hermes

Run the command for your system from the project folder. The name `agents_chrome` identifies
the server in Hermes. No additional arguments, API keys, or passwords are needed for this connection.

### Windows PowerShell

```powershell
hermes mcp add agents_chrome --command "$PWD\.venv\Scripts\agents-chrome-mcp.exe"
```

### macOS or Linux

```sh
hermes mcp add agents_chrome --command "$PWD/.venv/bin/agents-chrome-mcp"
```

### Choose the tools

At the `Enable all 6 tools? [Y/n/select]` prompt, enter `Y` for all tools or
`select` to choose individual tools.

| Access | Tools to enable |
| --- | --- |
| Read existing tabs | `list_tabs` and `read_tab` |
| Read and manage agent tabs | Both reading tools plus `open_tab`, `navigate_tab`, `reload_tab`, and `close_tab` |

To change the selection later, run `hermes mcp configure agents_chrome` in an interactive terminal.
Tool selection applies to this client. All connected clients share the extension’s approved sites.

## 4. Verify tool discovery

```sh
hermes mcp test agents_chrome
```

Look for **Connected** and six tools reported by the server.
This checks that Hermes can start the MCP server. The next step checks the full path to Chrome.

## 5. Try a real page

1. Open [Example Domain](https://example.org/) in a regular Chrome tab.
2. Open **Agents Chrome Connect**, click **Allow https://example.org**, and confirm in Chrome.
3. Reopen the extension. The site should now have a **Revoke** button.
4. Start a new Hermes session so it picks up the server and tool selection.

For read-only access, try this prompt.

> Use the agents_chrome MCP tools to list the approved tabs. Find the tab on https://example.org/
> and tell me its title and first paragraph. Leave the tab open.

With all six tools enabled, try this additional check.

> Use agents_chrome to open https://example.org/ in your own window. Read its title, navigate
> that same tab to https://example.org/?test=nav, reload it, and read it again. Close only
> the tab you created, then confirm that my original tab is still open.

The title should be **Example Domain**. When you finish, click **Revoke** next to
`https://example.org`. To use a different site, open it and approve it separately.
[Review what agents can access](../SECURITY.md) before approving private sites.

## Keep an existing server name

If you want to test both connectors first, add `agents_chrome` as shown above, verify it,
then disable the old server with `hermes mcp disable chrome_tabs`.

To keep the name `chrome_tabs` instead, skip the add command in step 3. Open the active
Hermes profile’s `config.yaml`, find `chrome_tabs` under `mcp_servers`, and replace its
`command` and `args`. Keep other servers and your existing tool filters intact.
Use the absolute path printed by `uv run --no-sync agents-chrome-setup show`.

```yaml
mcp_servers:
  chrome_tabs:
    command: "C:/Tools/agents-chrome-connect/.venv/Scripts/agents-chrome-mcp.exe"
    args: []
    enabled: true
```

Use forward slashes in a Windows YAML path like the example above. On macOS or Linux, the
executable ends in `.venv/bin/agents-chrome-mcp`. Run `hermes mcp test chrome_tabs`,
start a new session, and use `chrome_tabs` in the prompts. Approvals from a different
extension do not transfer.

## Troubleshooting

| Problem | Next step |
| --- | --- |
| Hermes cannot start the server | Compare `hermes mcp get agents_chrome` with the **MCP command** from `agents-chrome-setup show`. Check the full path and empty argument list. |
| Hermes finds tools but cannot use them | Run `hermes mcp list` in the same profile. Check the tool selection and start a fresh session. |
| The tools report a connection error | Click **Connect** in Chrome. If it stays disconnected, repeat step 2 from the current project folder. |
| The tab list is empty | Check the site appears with **Revoke** in the connected profile. Check the final address after redirects. |

For more help, see the [browser troubleshooting guide](../README.md#troubleshooting).

## Disconnect or remove

Click **Disconnect** in Chrome to stop all local clients. To pause only Hermes, run
`hermes mcp disable agents_chrome`. Resume with `hermes mcp enable agents_chrome`.
To remove the Hermes entry, run `hermes mcp remove agents_chrome`.
Substitute `chrome_tabs` if you kept that name. Follow the [uninstall steps](../README.md#uninstall-or-move-the-project)
when no other clients need the connector.
