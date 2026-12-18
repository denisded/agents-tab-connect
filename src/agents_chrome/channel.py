"""Local IPC only. Never unpickle messages, even after mutual authentication."""

import hashlib
import json
import os
from multiprocessing import AuthenticationError
from multiprocessing.connection import Client
from pathlib import Path

from .protocol import validate

HOST_NAME = "local.agents_chrome_connect"
ORIGIN = "chrome-extension://cboocncaihdompoidinjgnndjdbecije/"
STATE = Path.home() / ".agents-chrome-connect"
KEY = STATE / "channel.key"
MAX_REPLY = 2_000_000


def address(key: bytes) -> str:
    name = "acc-" + hashlib.sha256(key).hexdigest()[:20]
    if os.name == "nt":
        return "\\\\.\\pipe\\" + name
    return str(STATE / name)


def request(**payload) -> dict:
    validate(payload)
    try:
        key = KEY.read_bytes()
        if len(key) != 32:
            raise OSError
        with Client(address(key), authkey=key) as client:
            client.send_bytes(json.dumps(payload, ensure_ascii=False).encode())
            if not client.poll(20):
                raise TimeoutError
            result = json.loads(client.recv_bytes(MAX_REPLY))
            if not isinstance(result, dict):
                raise ValueError
    except (OSError, EOFError, AuthenticationError, ValueError):
        raise ValueError("Check Agents Chrome Connect in Chrome. The last action may have completed.") from None
    if "error" in result:
        raise ValueError(result["error"])
    return result
