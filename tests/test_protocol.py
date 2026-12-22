"""Public interface, permissions and data handling checks."""

import base64
import hashlib
import json
from pathlib import Path

import pytest

from agents_chrome import setup
from agents_chrome.channel import ORIGIN
from agents_chrome.protocol import filter_result, redact, validate


def test_extension_identity_and_permissions():
    path = Path(__file__).parents[1] / "extension/manifest.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    digest = hashlib.sha256(base64.b64decode(manifest["key"])).hexdigest()[:32]
    identifier = "".join(chr(97 + int(char, 16)) for char in digest)
    assert ORIGIN == f"chrome-extension://{identifier}/"
    assert setup.registration()["allowed_origins"] == [ORIGIN]
    assert set(manifest["permissions"]) == {"storage", "activeTab", "scripting", "tabGroups", "nativeMessaging"}
    assert not manifest.get("host_permissions")
    assert manifest["incognito"] == "not_allowed"
    assert not manifest.get("externally_connectable")
    assert not manifest.get("content_scripts")


@pytest.mark.parametrize("payload", [
    {"operation": "javascript"},
    {"operation": "list", "script": "no"},
    {"operation": "open", "url": "https://example.org", "windowId": 2},
    {"operation": "close", "tab_id": True},
    {"operation": "reload", "tab_id": -1},
    {"operation": "navigate", "tab_id": 1},
    {"operation": "closegroup", "tab_id": 1},
    {"operation": "read", "tab_id": 1, "offset": 1, "limit": 20001},
    {"operation": "read", "tab_id": 1, "offset": -1, "limit": 1},
    {"operation": "read", "tab_id": 1, "offset": 0, "limit": False},
])
def test_bad_calls(payload):
    with pytest.raises(ValueError):
        validate(payload)


@pytest.mark.parametrize("url", [
    "javascript:void(0)", "https://user:pass@example.org", "data:text/html,test",
    "file:///demo", "chrome://extensions", "//example.org", "https://", "https://example.org\n",
    "https://example.org:70000", "https://example.org\\" + "test", "https://example.org/" + "x" * 8192,
])
def test_bad_destinations(url):
    with pytest.raises(ValueError):
        validate({"operation": "open", "url": url})


def test_redaction_before_pagination_and_output_filter():
    page = {
        "tab_id": 8, "managed": True, "active": True, "origin": "https://example.org",
        "title": "Authorization: private", "text": "token=private\nnext", "extra": "private",
    }
    request = {"operation": "read", "tab_id": 8, "offset": 6, "limit": 10}
    assert validate(request) == {"operation": "read", "tab_id": 8}
    result = filter_result(request, page)
    assert result["text"] == "[REDACTED]"
    assert result["next_offset"] == 16
    assert "private" not in json.dumps(result)
    with pytest.raises(ValueError):
        filter_result(request, {**page, "origin": "https://example.org/?private"})
    with pytest.raises(ValueError):
        filter_result(request, {**page, "tab_id": 9})


def test_redaction_common_secrets():
    secrets = [
        "SECRET_KEY=private", "AWS_SECRET_ACCESS_KEY=private", "AWS_ACCESS_KEY_ID=private",
        "PRIVATE_KEY=private", "passphrase=private", "SESSION_ID=private", "credentials=private",
        "jwt=private", "X-API-Key: private", "Authorization: private",
    ]
    for line in secrets:
        masked = redact(line)
        assert masked.endswith("[REDACTED]") and "private" not in masked
    assert redact("The key: value") == "The key: value"
    assert redact("my password is hidden") == "my password is hidden"


def test_close_group_result():
    assert filter_result({"operation": "closegroup"}, {"closed": 2}) == {
        "operation": "closegroup", "ok": True, "closed": 2,
    }
    for bad in (-1, True, 10_001, "2", None):
        with pytest.raises(ValueError):
            filter_result({"operation": "closegroup"}, {"closed": bad})
    assert validate({"operation": "closegroup"}) == {"operation": "closegroup"}


def test_read_output_stays_under_native_message_limit():
    page = {
        "tab_id": 8, "managed": True, "active": True, "origin": "https://example.org",
        "title": "title", "text": "😀" * 200_000,
    }
    result = filter_result({"operation": "read", "tab_id": 8, "offset": 0, "limit": 20_000}, page)
    assert result["truncated"] is True
    assert len(json.dumps(result, ensure_ascii=False).encode()) < 1_000_000


def test_registration_in_isolation(tmp_path, monkeypatch):
    manifest = tmp_path / "host.json"
    monkeypatch.setattr(setup, "manifest_path", lambda: manifest)
    monkeypatch.setattr(setup, "windows_registration", lambda *args: None)
    monkeypatch.setattr(setup.sys, "argv", ["setup", "register"])
    setup.main()
    setup.main()
    assert json.loads(manifest.read_text(encoding="utf-8")) == setup.registration()
    previous = {**setup.registration(), "description": "Agents Chrome Connect"}
    manifest.write_text(json.dumps({**previous, "path": "another-host"}), encoding="utf-8")
    with pytest.raises(SystemExit):
        setup.main()
    manifest.write_text(json.dumps(previous), encoding="utf-8")
    setup.main()
    monkeypatch.setattr(setup.sys, "argv", ["setup", "unregister"])
    setup.main()
    assert not manifest.exists()
    manifest.write_text("{}", encoding="utf-8")
    with pytest.raises(SystemExit):
        setup.main()
    assert manifest.exists()
    manifest.write_text("not json", encoding="utf-8")
    with pytest.raises(SystemExit):
        setup.main()
    assert manifest.exists()
