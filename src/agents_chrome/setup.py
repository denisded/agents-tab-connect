"""Register the native messaging host for Google Chrome under the current user."""

import argparse
import json
import os
import sys
import sysconfig
from pathlib import Path

from .channel import HOST_NAME, ORIGIN, STATE

REG_PATH = "Software\\Google\\Chrome\\NativeMessagingHosts\\" + HOST_NAME


def manifest_path():
    if os.name == "nt":
        folder = STATE
    elif sys.platform == "darwin":
        folder = Path.home() / "Library/Application Support/Google/Chrome/NativeMessagingHosts"
    elif sys.platform.startswith("linux"):
        folder = Path.home() / ".config/google-chrome/NativeMessagingHosts"
    else:
        raise SystemExit("Unsupported platform")
    return folder / (HOST_NAME + ".json")


def executable(name):
    suffix = ".exe" if os.name == "nt" else ""
    scripts = Path(sysconfig.get_path("scripts"))
    command = scripts / ("agents-tab-" + name + suffix)
    if name != "host" and command.is_file():
        return command
    return scripts / ("agents-chrome-" + name + suffix)


def registration():
    return {
        "name": HOST_NAME,
        "description": "Agents Tab Connect",
        "path": str(executable("host")),
        "type": "stdio",
        "allowed_origins": [ORIGIN],
    }


def windows_registration(path, install):
    import winreg

    try:
        current = winreg.QueryValue(winreg.HKEY_CURRENT_USER, REG_PATH)
    except FileNotFoundError:
        current = None
    if current is not None and current != str(path):
        raise SystemExit("Another native host registration already exists.")
    if install:
        winreg.SetValue(winreg.HKEY_CURRENT_USER, REG_PATH, winreg.REG_SZ, str(path))
    elif current:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, REG_PATH)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["register", "unregister", "show"])
    action = parser.parse_args().action
    path = manifest_path()
    if action == "show":
        print("Native host manifest:", path)
        print("MCP command:", executable("mcp"))
        return
    current = None
    if path.exists():
        try:
            current = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
    expected = registration()
    # Existing registrations use the previous display name. All other fields
    # must still match, including the executable and allowed extension ID.
    previous = {**expected, "description": "Agents Chrome Connect"}
    if path.is_symlink() or (path.exists() and current not in (expected, previous)):
        raise SystemExit("Refusing to overwrite or remove another installation.")
    if action == "register":
        if not executable("host").is_file():
            raise SystemExit("Install the package in a virtual environment first.")
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if not path.exists():
            with path.open("x", encoding="utf-8") as file:
                json.dump(registration(), file, indent=2)
        if os.name == "nt":
            windows_registration(path, True)
        print("Registered:", path)
        print("MCP command:", executable("mcp"))
    else:
        if os.name == "nt":
            windows_registration(path, False)
        path.unlink(missing_ok=True)
        print("Unregistered:", path)
