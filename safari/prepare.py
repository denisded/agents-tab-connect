"""Build the Safari resources and generate a local macOS Xcode project."""

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def resources(dest):
    extension = ROOT / "extension"
    dest.mkdir(parents=True, exist_ok=False)
    manifest = json.loads((extension / "manifest.json").read_text(encoding="utf-8"))
    del manifest["minimum_chrome_version"], manifest["key"]
    manifest["name"] = "Agents Chrome Connect for Safari"
    manifest["description"] = (
        "Let AI agents read approved Safari tabs and open pages in a separate window. Requires a local MCP server."
    )
    manifest["background"] = {"scripts": ["worker.js"], "type": "module", "persistent": False}
    (dest / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    shutil.copytree(extension / "icons", dest / "icons")
    for name in ("popup.js", "popup.html", "tabs.js"):
        shutil.copyfile(extension / name, dest / name)
    for name in ("worker.js", "connection.js", "connection.html"):
        shutil.copyfile(HERE / name, dest / name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--team", required=True, help="10-character Apple development team ID")
    parser.add_argument("--output", type=Path, default=ROOT / "build/safari")
    args = parser.parse_args()
    if sys.platform != "darwin" or not re.fullmatch(r"[A-Z0-9]{10}", args.team):
        parser.error("Use macOS and a 10-character Apple development team ID.")
    output = args.output.resolve()
    if output.exists():
        parser.error("Choose a new --output folder to avoid overwriting an Xcode project.")
    source = output / "WebExtension"
    resources(source)
    subprocess.run([
        "xcrun", "safari-web-extension-packager", str(source),
        "--macos-only", "--swift", "--no-open", "--no-prompt", "--copy-resources",
        "--app-name", "AgentsConnect", "--project-location", str(output),
        "--bundle-identifier", "local.agentsconnect." + args.team.lower(),
    ], check=True)
    handlers = list(output.rglob("SafariWebExtensionHandler.swift"))
    projects = list(output.rglob("*.xcodeproj"))
    if len(handlers) != 1 or len(projects) != 1:
        raise SystemExit("Unexpected Xcode layout. Check the generated project before continuing.")
    code = (HERE / "SafariWebExtensionHandler.swift").read_text(encoding="utf-8")
    handlers[0].write_text(code.replace("TEAM_ID.agentsconnect", args.team + ".agentsconnect"), encoding="utf-8")
    print("Open in Xcode:", projects[0])
    print("Add this App Group to the extension target:", args.team + ".agentsconnect")
    print("MCP command:", ROOT / ".venv/bin/agents-chrome-mcp")
    print("MCP arguments: --safari", args.team)


if __name__ == "__main__":
    main()
