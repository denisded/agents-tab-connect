"""Exercise the packaged resources and the Unix transport without a live Safari profile."""

import importlib.util
import json
import os
import socket
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from agents_chrome import safari

ROOT = Path(__file__).resolve().parents[1]


class SafariBuild(unittest.TestCase):
    def test_group_identifier(self):
        for bad in ("../outside", "not a team", "ABC"):
            with self.assertRaises(ValueError):
                safari.group_path(bad)
        self.assertEqual(safari.group_path("AB12345678").name, "AB12345678.agentsconnect")

    def test_resources(self):
        spec = importlib.util.spec_from_file_location("prepare", ROOT / "safari/prepare.py")
        prepare = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(prepare)
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "extension"
            prepare.resources(dest)
            manifest = json.loads((dest / "manifest.json").read_text())
            self.assertNotIn("key", manifest)
            self.assertNotIn("minimum_chrome_version", manifest)
            self.assertNotIn("host_permissions", manifest)
            self.assertIn("nativeMessaging", manifest["permissions"])
            self.assertEqual(manifest["incognito"], "not_allowed")
            self.assertEqual(manifest["background"]["scripts"], ["worker.js"])
            for name in ("tabs.js", "popup.html", "popup.js"):
                self.assertEqual((dest / name).read_bytes(), (ROOT / "extension" / name).read_bytes())
            for name in ("worker.js", "connection.js", "connection.html", *manifest["icons"].values()):
                self.assertTrue((dest / name).is_file())
            with self.assertRaises(FileExistsError):
                prepare.resources(dest)


@unittest.skipUnless(os.name == "posix", "macOS and Linux have POSIX socket locking")
class SafariTransport(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir="/tmp")
        self.addCleanup(tmp.cleanup)
        self.group = Path(tmp.name)
        self.path = self.group / "ipc/mcp.sock"

    def send(self, payload):
        with socket.socket(socket.AF_UNIX) as sock:
            sock.settimeout(3)
            for _ in range(200):
                try:
                    sock.connect(str(self.path))
                    break
                except (FileNotFoundError, ConnectionRefusedError):
                    time.sleep(0.01)
            else:
                self.fail("Safari socket was not ready")
            sock.sendall(json.dumps(payload).encode() + b"\n")
            with sock.makefile("rb") as stream:
                return json.loads(stream.readline())

    def test_exchange(self):
        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(safari.request, self.group, operation="read", tab_id=8, offset=0, limit=200)
            message = self.send({"poll": True})
            self.assertEqual(message["job"], {"operation": "read", "tab_id": 8})
            self.assertEqual(self.send({"poll": True}), {"idle": True})
            self.assertEqual(self.send({"id": "stale", "result": {}}), {"idle": True})
            with self.assertRaisesRegex(ValueError, "busy"):
                safari.request(self.group, operation="list")
            result = dict(tab_id=8, origin="https://example.org", title="Example", active=True,
                          managed=False, text="Hello\npassword=private")
            self.assertEqual(self.send({"id": message["id"], "result": result}), {"ok": True})
            self.assertEqual(future.result(timeout=3)["text"], "Hello\npassword=[REDACTED]")
            self.assertFalse(self.path.exists())
            future = pool.submit(safari.request, self.group, operation="close", tab_id=8)
            message = self.send({"poll": True})
            self.send({"id": message["id"], "result": {"error": {"code": "tab_not_managed"}}})
            with self.assertRaisesRegex(ValueError, "tab_not_managed"):
                future.result(timeout=3)

    def test_invalid_operation_and_unsafe_paths(self):
        with self.assertRaises(ValueError):
            safari.request(self.group, operation="open", url="file:///test")
        self.assertFalse(self.path.parent.exists())
        self.path.parent.mkdir(mode=0o700)
        self.path.write_text("keep")
        with self.assertRaisesRegex(ValueError, "Unexpected file"):
            safari.request(self.group, operation="list")
        self.assertEqual(self.path.read_text(), "keep")
        self.path.parent.chmod(0o755)
        with self.assertRaisesRegex(ValueError, "private"):
            safari.request(self.group, operation="list")


if __name__ == "__main__":
    unittest.main()
