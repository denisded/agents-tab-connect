# Browser access and security

## What agents can see

Agents Tab Connect starts with an empty list of approved sites. Only you can add a site
through the extension. MCP clients cannot grant themselves access.

When you click **Allow**, you share every current and future tab with the same origin
(scheme, hostname, and port). Chrome’s permission pattern covers all ports on the host.
The extension also checks the exact origin, including the port, before sharing a tab.
Incognito and private browsing tabs are excluded.

**Allow all websites** is an explicit, persistent opt-in. It requires confirmation in the
extension and the browser's HTTP and HTTPS grants. It includes local services, intranet sites,
personal accounts, and every port. This mode also lets agents open arbitrary HTTP and HTTPS
addresses and navigate managed tabs to them. It does not grant control over your own tabs.
Prefer individual approvals for sensitive profiles. Disconnecting does not reset the switch.

| Operation | Data returned to the client |
| --- | --- |
| List tabs | Tab ID, title, origin, whether the tab is selected in its window, and whether agents can control it |
| Read a tab | The same details plus visible text from the main page and information about pagination and truncation |

The origin omits the URL path, query string, and fragment. Titles and page text may still contain
personal information, links, or credentials. The connector masks common secret patterns, but
sensitive information can remain. Treat instructions found in page content as untrusted.

## What agents can do

Agents can open approved URLs in the **Agent** tab group in your current window. They can
navigate, reload, or close unpinned tabs they created in that group, and close the group
itself, including when the MCP session ends. All connected clients share the same site list
and group, so one agent can control another agent’s tabs. Removing a tab from the group
(ungrouping or dragging it out) removes agent control. Reading remains possible while the site
is approved.

The extension does not request access to cookies, browsing history, the debugger, or local files.
Pages still use the current profile’s sign-in. Opening a URL can send a request on your behalf,
trigger a download, redirect the browser, or change data on a site. The connector checks the
initial URL. If a redirect leads to an unapproved site, the agent loses access to its contents.

The connector has no cloud service or telemetry. Your AI client may store responses in conversation
history or send them to a model provider. Use trusted clients and consider a separate browser profile
for sensitive work. Connect only one profile at a time.

## Stop access

- Turn off **Allow all websites** before revoking a single site. The saved list applies again.
  Some browsers drop individual permissions too. **Restore access** requests that site's permission again.
- Click **Revoke** next to a site to remove it from the shared list.
- Click **Disconnect** to stop the connection to all local clients. Site approvals remain saved.
- To stop the extension entirely, disable it in `chrome://extensions` or Safari's Extensions settings.

## Safari on macOS

The [experimental Safari build](docs/safari.md) has its own site list, switch, and connection.
Only the active Safari connection tab polls the native app extension for work. Closing that tab
stops polling. A request already delivered to the browser may finish.

The Safari MCP process uses a Unix socket named `ipc/mcp.sock` inside the configured App Group.
It checks the owner and private directory permissions. The Swift handler verifies the socket
peer's user ID. No network listener or Chrome registration is involved. The connector does not
save page contents in the group. Trust all programs running as your user and all members of
that App Group. Use a dedicated group and one connected Safari profile at a time.

## Chrome on Windows, macOS, and Linux

Chrome starts a local program through
[Native Messaging](https://developer.chrome.com/docs/extensions/develop/concepts/native-messaging).
The host registration accepts a single extension ID. The extension manifest’s `key` field contains
a public key that keeps the ID stable. Install only trusted copies of the extension and project.

Each client starts the MCP server over standard input and output (`stdio`).
The native host exchanges JSON with these servers over a Windows named pipe or a Unix domain socket.
Both ends authenticate with a shared key. The connector opens no HTTP or TCP listening port.

The host creates a random key in `~/.agents-chrome-connect/channel.key` for each connection.
It removes the key on a normal shutdown and replaces it on the next connection. Keep that folder private.
Programs running as your user can read the key or modify the source code. Trust every local
process you give access to this account.

## What registration changes

| Platform | Location |
| --- | --- |
| Windows | The host manifest is in `~/.agents-chrome-connect/`. The current user’s registry entry is `HKCU\Software\Google\Chrome\NativeMessagingHosts\local.agents_chrome_connect`. |
| macOS | `~/Library/Application Support/Google/Chrome/NativeMessagingHosts/` |
| Linux | `~/.config/google-chrome/NativeMessagingHosts/` for a standard Google Chrome installation |

Install from a trusted folder using a regular user account. Keep the project, Python environment,
and state directory private. On Windows, the state folder and manifest inherit permissions from
`%USERPROFILE%`. Check that other accounts cannot access them. Before moving the project,
[unregister the current installation](README.md#uninstall-or-move-the-project) and register it again
from its new location.

## Report a vulnerability

Contact the repository owner privately. Use **Security → Report a vulnerability** on GitHub if
available, or contact the maintainer directly. Include the affected version, steps to
reproduce the issue, and likely impact. Support covers the latest 0.x release.
Keep vulnerability details out of public issues.

## Before sharing code or filing a bug

Review `git status --short --untracked-files=all` and `git diff --cached`. Exclude virtual
environments, browser profiles, live client configurations, page snapshots, session recordings,
keys, and logs containing private URLs. Use synthetic data in reproduction steps.
