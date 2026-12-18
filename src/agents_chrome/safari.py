"""One local Safari request at a time, inside the extension's macOS App Group."""

import json
import os
import re
import secrets
import socket
import stat
import time
from pathlib import Path

from .protocol import filter_result, validate

MAX_BYTES = 2_000_000


def group_path(team: str) -> Path:
    if not re.fullmatch(r"[A-Z0-9]{10}", team):
        raise ValueError("Use the 10-character Apple development team ID.")
    return Path.home() / "Library" / "Group Containers" / (team + ".agentsconnect")


def exchange(listener, job, timeout=15):
    identifier = secrets.token_hex(16)
    sent = False
    deadline = time.monotonic() + timeout
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError
        listener.settimeout(remaining)
        client, _ = listener.accept()
        with client:
            client.settimeout(min(3, remaining))
            with client.makefile("rb") as stream:
                raw = stream.readline(MAX_BYTES + 1)
            if len(raw) > MAX_BYTES or not raw.endswith(b"\n"):
                raise ValueError("Invalid Safari frame")
            message = json.loads(raw)
            if not isinstance(message, dict):
                raise ValueError("Invalid Safari message")
            if not sent and message == {"poll": True}:
                outgoing = {"id": identifier, "job": job}
                sent = True
            elif sent and message.get("id") == identifier and isinstance(message.get("result"), dict):
                client.sendall(b'{"ok":true}\n')
                return message["result"]
            else:
                outgoing = {"idle": True}
            client.sendall(json.dumps(outgoing, separators=(",", ":")).encode() + b"\n")


def request(group: Path, **payload):
    import fcntl

    job = validate(payload)
    if not group.is_dir() or group.is_symlink() or group.stat().st_uid != os.getuid():
        raise ValueError("Open the Safari connector first and check the App Group and team ID.")
    folder = group / "ipc"
    path = folder / "mcp.sock"
    if len(os.fsencode(path)) >= 104:
        raise ValueError("The Safari socket path exceeds the macOS limit.")
    try:
        folder.mkdir(mode=0o700, exist_ok=True)
        info = folder.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise ValueError("Safari requires a private IPC folder.")
        with (folder / "lock").open("a") as lock, socket.socket(socket.AF_UNIX) as listener:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise ValueError("Safari is busy. Retry when the current request finishes.") from None
            if path.exists():
                if not stat.S_ISSOCK(path.lstat().st_mode):
                    raise ValueError("Unexpected file at Safari socket path.")
                path.unlink()
            listener.bind(str(path))
            try:
                listener.listen(4)
                result = filter_result(payload, exchange(listener, job))
            finally:
                path.unlink(missing_ok=True)
    except (OSError, KeyError, TypeError, AttributeError, json.JSONDecodeError):
        raise ValueError("Check the Safari connection tab. The last action may have completed.") from None
    if "error" in result:
        raise ValueError(result["error"])
    return result
