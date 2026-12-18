# Safari on macOS

**Experimental developer build.** This implementation targets desktop Safari 18 or later.
It still needs a signed build and an end-to-end check on a Mac. The JavaScript and Unix socket
tests use simulated peers. They cannot verify Safari's permissions, App Group access, signing,
or window focus. There is no prebuilt app or iOS build.

Safari uses the same [six MCP tools](../README.md#tools) as Chrome. The browsers have separate
connections, permissions, and agent windows. A Safari Web Extension uses a native app extension
for [messaging](https://developer.apple.com/documentation/safariservices/messaging-between-the-app-and-javascript-in-a-safari-web-extension).
The Chrome registration command is unnecessary for Safari.

## Build the app

Use a Mac with Safari, a recent full installation of Xcode with the macOS SDK, an Apple development team for
signing, [uv](https://docs.astral.sh/uv/), and Python 3.13. Open a terminal in the project root.
Replace `AB12345678` throughout this guide with your 10-character Apple team ID.

```sh
uv sync --frozen --no-dev --python 3.13
uv run --no-sync python safari/prepare.py --team AB12345678
```

The script copies the shared interface and tab logic into `build/safari`, prepares the Safari
manifest, runs [Apple's web extension packager](https://developer.apple.com/documentation/safariservices/packaging-a-web-extension-for-safari),
and installs the Swift handler in the generated project. It prints the Xcode project path.
Use a fresh output folder such as `--output build/safari-next` for a new build.

1. Open the printed `.xcodeproj`. In **Signing & Capabilities**, select the same development team
   for the macOS app and the Safari extension target. Use automatic signing and unique bundle IDs.
2. On the **extension target**, add the **App Groups** capability. Enable the exact group
   `AB12345678.agentsconnect` printed by the script. Keep App Sandbox enabled.
   See [Apple's macOS App Group naming rules](https://developer.apple.com/documentation/bundleresources/entitlements/com.apple.security.application-groups).
3. Select the app scheme and **My Mac**, then choose **Product → Run**. Follow
   [Apple's instructions for running a Safari web extension](https://developer.apple.com/documentation/safariservices/running-your-safari-web-extension).
4. In **Safari → Settings → Extensions**, enable **Agents Chrome Connect for Safari** in a
   regular profile. Leave private browsing access off.
5. Click the extension's toolbar button and choose **Connect**. Leave the connection tab open
   while you work. It should say **Connected to the Safari extension. Waiting for local agents.**
   Close it or click **Disconnect** to stop. After a restart, connect again.
6. Open [Example Domain](https://example.org/) in a normal Safari tab. Use the extension menu
   to allow just `https://example.org`. Confirm any [website access requests in Safari](https://developer.apple.com/documentation/safariservices/managing-safari-web-extension-permissions).

## Connect Hermes

Run Hermes locally as the same macOS user. From the project root, add Safari under its own name.
Keep `--args` last. The double dash before `safari` belongs to the MCP executable.

```sh
hermes mcp add agents_safari --command "$PWD/.venv/bin/agents-chrome-mcp" --args --safari AB12345678
hermes mcp test agents_safari
```

Choose all six tools for the full check, or only `list_tabs` and `read_tab` for read-only access.
Tool discovery alone does not check the Safari connection. In a new Hermes session, try this prompt.

> Use only agents_safari. Find my example.org tab and read its title. Open https://example.org/
> in your own window, navigate your tab to https://example.org/?test=nav, reload it, and read
> it again. Close only your new tab. Confirm my original tab is still open.

## Other clients

Use local stdio. Replace the sample path and team ID below. For OpenCode, put the command
and both arguments in its `command` array. For OpenClaw, use the same executable with
`args` under `mcp.servers.agents_safari`. See the [client configuration guide](clients.md).

```json
{
  "mcpServers": {
    "agents_safari": {
      "command": "/Users/alex/agents-chrome-connect/.venv/bin/agents-chrome-mcp",
      "args": ["--safari", "AB12345678"]
    }
  }
}
```

## Verify the build on a Mac

- Check that the original tab is readable and the agent's new tab is marked `managed`.
  Verify that moving the new tab out of the agent window ends agent control.
- Click **Revoke** for the test site. Check that the page disappears from `list_tabs`.
- In a disposable profile, check that cancelling **Allow all websites** leaves access unchanged.
  If you enable it, Safari may still require website-specific approval. Turn it off after testing.
  Use **Restore access** if Safari removed an individual grant. See [security details](../SECURITY.md).
- Close the connection tab. A new Safari request should time out without falling back to Chrome.

## Troubleshooting

If the connection tab reports an error, check the signing team and App Group on the extension
target. The group should appear under `~/Library/Group Containers/AB12345678.agentsconnect`.
macOS may ask whether the local process can access app data. If access is blocked, the connector
cannot exchange requests. Do not make the group world-readable or disable App Sandbox.

If a request times out, bring the connection tab to the foreground, check that Safari has
not suspended it, and confirm the team ID in the MCP arguments. Check existing tabs before
retrying an action. The socket supports one request at a time. If Safari reports that it is
busy, wait for the other client to finish. Use one connected Safari profile at a time.

## Remove Safari support

Click **Disconnect**, disable the Safari extension, and run `hermes mcp remove agents_safari`
if you added it to Hermes. Remove the local Safari app when you no longer need it.
Keep the Python project if you still use Chrome.
