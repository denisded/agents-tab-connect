"""Give the native process a temporary home. No real Chrome registration."""

import os
import subprocess

import pytest

from agents_chrome import channel
from agents_chrome.setup import executable
from test_host import read


@pytest.fixture
def native(tmp_path, monkeypatch):
    state = tmp_path / ".agents-chrome-connect"
    monkeypatch.setattr(channel, "STATE", state)
    monkeypatch.setattr(channel, "KEY", state / "channel.key")
    env = dict(os.environ, HOME=str(tmp_path), USERPROFILE=str(tmp_path))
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
