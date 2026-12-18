"""Run the actual native executable with a temporary home and a synthetic Chrome peer."""

import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from multiprocessing import AuthenticationError
from multiprocessing.connection import Client

import pytest

from agents_chrome import channel
from agents_chrome.host import HEADER
from agents_chrome.setup import executable


def read(process):
    header = process.stdout.read(HEADER.size)
    assert header, process.stderr.read()
    size, = HEADER.unpack(header)
    return json.loads(process.stdout.read(size))


def reply(process, message):
    data = json.dumps(message).encode()
    process.stdin.write(HEADER.pack(len(data)) + data)
    process.stdin.flush()


def test_refuse_wrong_extension():
    result = subprocess.run([executable("host"), "chrome-extension://invalid/"], capture_output=True, timeout=5)
    assert result.returncode != 0 and not result.stdout


def test_ipc_auth_and_json(native):
    address = channel.address(channel.KEY.read_bytes())
    with pytest.raises(AuthenticationError):
        Client(address, authkey=b"not-the-key")
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(channel.request, operation="list")
        msg = read(native)
        assert msg["job"] == {"operation": "list"}
        reply(native, {"id": "stale", "result": {"tabs": ["ignore"]}})
        reply(native, {"id": msg["id"], "result": {"tabs": [], "extra": "ignore"}})
        assert future.result(timeout=5) == {"tabs": [], "truncated": False}
        future = pool.submit(channel.request, operation="close", tab_id=8)
        msg = read(native)
        reply(native, {"id": msg["id"], "result": {"error": {"code": "tab_not_managed"}}})
        with pytest.raises(ValueError, match="tab_not_managed"):
            future.result(timeout=5)
