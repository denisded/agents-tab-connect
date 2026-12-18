"""Give the native process a temporary home. No real Chrome registration."""

import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from agents_chrome import channel
from agents_chrome.setup import executable
from test_host import read


@pytest.fixture
def native_home(tmp_path):
    if os.name == "nt":
        yield tmp_path
        return
    # The pytest directory includes the test name and can exceed sun_path once
    # the host adds its private state directory and socket name.
    with TemporaryDirectory(prefix="acc-", dir="/tmp") as home:
        yield Path(home)


@pytest.fixture
def native(native_home, monkeypatch):
    state = native_home / ".agents-chrome-connect"
    monkeypatch.setattr(channel, "STATE", state)
    monkeypatch.setattr(channel, "KEY", state / "channel.key")
    env = dict(os.environ, HOME=str(native_home), USERPROFILE=str(native_home))
    with subprocess.Popen(
        [executable("host"), channel.ORIGIN], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, env=env,
    ) as process:
        try:
            assert read(process) == {"ready": True}
            yield process
        finally:
            process.stdin.close()
            assert process.wait(timeout=10) == 0, process.stderr.read()
            assert not channel.KEY.exists()
