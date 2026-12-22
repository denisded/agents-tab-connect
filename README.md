# <img src="extension/icons/icon-48.png" width="36" alt=""> Agents Tab Connect

Let Hermes, OpenCode, OpenClaw, and other AI agents read Chrome tabs on sites you approve.
Agents can also open pages in a group in your current Chrome window, using your current profile.
When the agent finishes, it closes its tab group again.

**[Set up Hermes](docs/hermes.md)** · [Safari on macOS](docs/safari.md) · [OpenCode](docs/clients.md#opencode) · [OpenClaw](docs/clients.md#openclaw) · [Other clients](docs/clients.md#other-stdio-clients) · [Security](SECURITY.md)

**Safari for macOS is experimental.** The [Safari setup guide](docs/safari.md) covers the Xcode
build, a separate MCP connection, and tests to run on a Mac. The instructions below cover Chrome.

The extension connects Chrome to a local Model Context Protocol (MCP) server.
MCP lets an AI client discover and call tools. This server uses standard input and output
(`stdio`), so the client starts it directly. You need both the extension and the local software.

**You choose which sites to share.** The list starts empty. Approving a site gives all connected
clients access to existing and future tabs with the same scheme, hostname, and port.
Incognito tabs are excluded. Read the [security guide](SECURITY.md) before sharing a work profile.

## Install

Use desktop Google Chrome 123 or later, [uv](https://docs.astral.sh/uv/), and Python 3.13.
If Python 3.13 is missing, `uv` can install it during setup. Run Chrome and your MCP client
on the same computer, in the same operating system, under the same user account.

### 1. Register the local host

Download or clone this repository into a folder you plan to keep. Open a terminal in the folder
that contains `pyproject.toml`. Run these commands as your regular user on Windows, macOS, or Linux.

```sh
uv sync --frozen --no-dev --python 3.13
uv run --no-sync agents-tab-setup register
```

Registration tells Chrome how to start the local host. Copy the path printed after **MCP command**.
Your AI client will use that path. To display it again without changing the registration, run
`uv run --no-sync agents-tab-setup show`.

### 2. Load the extension

1. Open `chrome://extensions` in Chrome and turn on **Developer mode**.
2. Click **Load unpacked** and select the [extension](extension) folder inside the project.
3. Open **Agents Tab Connect** from Chrome’s Extensions menu and click **Connect**.
4. Check for **Connected to the local host.** Use one Chrome profile at a time.
   After restarting Chrome or reloading the extension, click **Connect** again.

### 3. Allow a site

Open [Example Domain](https://example.org/) in a regular Chrome tab. Open the extension,
check the address, click **Allow https://example.org**, and confirm the request in Chrome.
Reopen the extension to check that the site appears with a **Revoke** button.
Site approvals persist across restarts.

### 4. Connect your AI client

| Client | Setup |
| --- | --- |
| [Hermes Agent](docs/hermes.md) | Add the server, select tools, and test a browser session. |
| [OpenCode](docs/clients.md#opencode) | Choose the configuration for OpenCode 1.x or 2.x. |
| [OpenClaw](docs/clients.md#openclaw) | Register the command with a local Gateway that supports stdio. |
| [Other MCP clients](docs/clients.md#other-stdio-clients) | Use the executable path with no arguments. |

### 5. Try it

With all seven tools enabled, start a new conversation and ask your agent to do the following.

> Use Agents Tab Connect to open https://example.org/ in the agent tab group.
> Read the page title and first paragraph. Close the group when you finish.

Expect the title **Example Domain**. A group named **Agent** should appear in your window
while the agent works and disappear when it finishes. Your original tab should stay open.
Click **Revoke** next to the test site when you finish.

## Tools

| Tool | What it does |
| --- | --- |
| `list_tabs()` | Lists up to 500 tabs on approved sites. `active` means selected in its window. `managed` means the agent can control it. |
| `read_tab(tab_id, offset=0, limit=12000)` | Reads visible text from the main page. Pass `next_offset` as the next `offset`. Each response contains up to 20,000 characters. |
| `open_tab(url)` | Opens an approved HTTP or HTTPS address in the agent tab group in the current window and returns a tab ID. |
| `navigate_tab(tab_id, url)` | Opens an approved address in a managed tab. |
| `reload_tab(tab_id)` | Reloads a managed tab. |
| `close_tab(tab_id)` | Closes a managed tab. Unsaved changes may be lost. |
| `close_group()` | Closes all agent tabs and the agent tab group. The server also does this when the MCP session ends. |

Each read takes a fresh snapshot of up to 200,000 characters, subject to a byte limit.
If a page is still loading, retry with the same tab ID. The tools do not capture screenshots,
click buttons, fill forms, read iframe contents, or run arbitrary JavaScript.

## Control access

- **Allow all websites** is off by default. To enable it, turn on the switch, read the warning,
  click **Allow all websites**, and approve the browser request. All connected agents can then
  read existing and future HTTP and HTTPS tabs, including private accounts, and open web addresses
  using your session. Private browsing windows and browser settings pages remain excluded.
- Turn the switch off to return to your saved site list. If the browser also removed a site's
  individual permission, click **Restore access** beside that site. To exclude a single site,
  leave **Allow all websites** off and approve only the sites you want.
- **Take control of a tab** by removing it from the **Agent** group (ungroup or drag it out).
  Pinned tabs also block navigation, reloading, and closing by agents. Agents can still read tabs
  on approved sites.
- **Revoke** removes a site for all connected clients. **Disconnect** stops the local connection
  and keeps your approved sites for the next session.
- All connected agents share the same tab group and site list. Pages use your current sign-in.
  Chrome handles redirects and downloads as usual.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| The extension stays disconnected | Run `uv run --no-sync agents-tab-setup register` from the installed project, then click **Connect**. |
| The client finds the tools but cannot read tabs | Check the extension’s connection in the same Chrome profile. Tool discovery works even when Chrome is disconnected. |
| No tabs appear, or you see `site_not_allowed` | Open the site and allow its exact address in the extension. Check for redirects to a different subdomain, scheme, or port. |
| You see `tab_not_managed` | Ask the agent to open its own tab. It cannot control a tab you opened or removed from its group. |
| You see `tab_unavailable` | Wait for the page to load, then list tabs again and check the current ID and site permission. |

## Uninstall or move the project

1. Click **Disconnect** and remove the extension at `chrome://extensions`.
2. Remove the server from your client. For Hermes, run `hermes mcp remove agents_chrome`
   or substitute the name you chose.
3. Before deleting or moving the project, run `uv run --no-sync agents-tab-setup unregister`.
   This removes the current user’s registration for this installation.
4. If you move the project, repeat the installation in the new folder and update your client’s command.

## Development

Run the tests from the project root.

```sh
uv sync --frozen --python 3.13
uv run --no-sync playwright install chromium
uv run --no-sync pytest -q
```

If Chromium is already installed, you can set `TEST_CHROMIUM` to its executable path.
The browser test skips when Chromium is unavailable. It uses a temporary profile, a copy of the
extension, and local test pages. A test channel replaces `connectNative` and talks to a real host
process. Tests leave your operating system’s Chrome registration untouched.
Use the [Example Domain check](#5-try-it) to verify registration on your machine.

CI runs the tests on pushes and pull requests. To contribute, fork the repository, run the tests,
and open a pull request describing your change and how you verified it.
[Report security issues privately](SECURITY.md#report-a-vulnerability).

## License

Available under the [MIT License](LICENSE).

Agents Tab Connect is an independent project. Google Chrome is a trademark of Google LLC.
Safari and macOS are trademarks of Apple Inc. The project is not affiliated with or endorsed
by Google or Apple.

The code and documentation were developed with AI assistance. The icon was generated with ImageGen.
