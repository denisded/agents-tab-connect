"""Optional end-to-end check in an isolated Chromium profile with synthetic pages and keys."""

import json
import runpy
import os
import shutil
import threading
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from agents_chrome import channel
from test_host import read as read_message, reply


@pytest.fixture
def local_site():
    class Page(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            if self.path == "/other":
                self.wfile.write(b"<title>Other</title><p>other</p>")
                return
            self.wfile.write(b"""<title>Demo</title><p>Visible <b>page</b></p>
            <input value="private"><textarea>private</textarea><div hidden>private</div>
            <div contenteditable>private</div><div style="opacity:0">private</div>
            <iframe srcdoc="<p>private</p>"></iframe><p>token=private</p>""")

    with ThreadingHTTPServer(("127.0.0.1", 0), Page) as first, ThreadingHTTPServer(("127.0.0.1", 0), Page) as second:
        servers = [first, second]
        threads = [threading.Thread(target=server.serve_forever, daemon=True) for server in servers]
        for thread in threads:
            thread.start()
        try:
            yield [f"http://127.0.0.1:{server.server_port}" for server in servers]
        finally:
            for server, thread in zip(servers, threads):
                server.shutdown()
                thread.join(timeout=2)


def test_shared_sites_in_chromium(tmp_path, native, local_site):
    playwright = pytest.importorskip("playwright.sync_api")
    extension = tmp_path / "extension"
    shutil.copytree(Path(__file__).parents[1] / "extension", extension)
    # Grant only the synthetic fixture in this disposable copy. The popup must still opt in.
    manifest = extension / "manifest.json"
    cfg = json.loads(manifest.read_text(encoding="utf-8"))
    cfg["host_permissions"] = ["http://127.0.0.1/*"]
    manifest.write_text(json.dumps(cfg), encoding="utf-8")
    with playwright.sync_playwright() as pw, ThreadPoolExecutor(max_workers=1) as pool:
        executable = os.getenv("TEST_CHROMIUM", pw.chromium.executable_path)
        if not Path(executable).exists():
            pytest.skip("Playwright Chromium is not installed")
        context = pw.chromium.launch_persistent_context(
            tmp_path / "profile",
            channel="chromium",
            executable_path=executable,
            headless=True,
            args=[f"--disable-extensions-except={extension}", f"--load-extension={extension}"],
        )
        worker = context.service_workers[0] if context.service_workers else context.wait_for_event("serviceworker")
        assert worker.url == channel.ORIGIN + "worker.js"
        # Replace just the OS registration boundary, forwarding the actual framed messages.
        worker.evaluate("""() => {
            chrome.runtime.connectNative = name => {
                if (name !== 'local.agents_chrome_connect') throw Error('Unexpected host');
                return {
                    onDisconnect: {addListener() {}},
                    onMessage: {addListener(fn) {self.deliver = fn;}},
                    postMessage(message) {self.answer = message;},
                    disconnect() {}
                };
            };
        }""")
        origin, second_origin = local_site
        page = context.pages[0]
        page.goto(origin + "/first?secret=private#private")
        second = context.new_page()
        second.goto(origin + "/second")
        other = context.new_page()
        other.goto(second_origin + "/other")
        popup = context.new_page()
        popup.goto(channel.ORIGIN + "popup.html")
        assert popup.locator("html").get_attribute("lang") == "en"
        popup.get_by_role("button", name="Connect", exact=True).wait_for(timeout=3000)
        popup.locator("#connect").click(timeout=3000)
        worker.evaluate("self.deliver({ready: true})")
        popup.get_by_text("Disconnect", exact=True).wait_for(timeout=3000)

        def call(**payload):
            channel.validate(payload)
            future = pool.submit(channel.request, **payload)
            message = read_message(native)
            result = worker.evaluate("async msg => {await self.deliver(msg); return self.answer;}", message)
            reply(native, result)
            return future.result(timeout=5)

        assert call(operation="list")["tabs"] == []
        page.bring_to_front()
        popup.reload()
        assert popup.locator("#share").inner_text() == "Allow " + origin
        popup.locator("#share").click(timeout=3000)
        popup.get_by_text("Revoke").wait_for(timeout=3000)
        other.bring_to_front()
        tabs = call(operation="list")["tabs"]
        assert len(tabs) == 2 and all(tab["origin"] == origin for tab in tabs)
        assert "private" not in json.dumps(tabs)
        read = dict(operation="read", tab_id=tabs[0]["tab_id"], offset=0, limit=500)
        result = call(**read)
        assert result["text"] == "Visible page\ntoken=[REDACTED]"
        assert "private" not in json.dumps(result)
        assert "token=[REDACTED]" in call(**{**read, "tab_id": tabs[1]["tab_id"]})["text"]

        def denied(code, **payload):
            with pytest.raises(ValueError) as error:
                call(**payload)
            assert str(error.value) == code

        def focused():
            return worker.evaluate("chrome.windows.getLastFocused().then(w => w.id)")

        user_window = focused()
        denied("site_not_allowed", operation="open", url=second_origin + "/other")
        # Simulate the browser's permission dialog only in this temporary profile.
        popup.locator("#all").click(timeout=3000)
        assert popup.locator("#warning").is_visible()
        assert not popup.locator("#all").is_checked()
        popup.locator("#cancel").click()
        assert len(call(operation="list")["tabs"]) == 2
        popup.evaluate("""() => {
            window.originalRequest = chrome.permissions.request.bind(chrome.permissions);
            window.originalContains = chrome.permissions.contains.bind(chrome.permissions);
            chrome.permissions.request = async () => false;
        }""")
        popup.locator("#all").click()
        popup.locator("#confirm").click()
        popup.get_by_text("The browser did not grant access to all websites.").wait_for(timeout=3000)
        assert len(call(operation="list")["tabs"]) == 2
        popup.evaluate("""() => {
            chrome.permissions.request = async () => true;
            chrome.permissions.contains = async () => true;
        }""")
        worker.evaluate("""() => {
            self.originalContains = chrome.permissions.contains.bind(chrome.permissions);
            chrome.permissions.contains = async () => true;
        }""")
        popup.locator("#all").click()
        popup.locator("#confirm").click()
        popup.locator("#broad").wait_for(timeout=3000)
        all_tabs = call(operation="list")["tabs"]
        assert len(all_tabs) == 3
        assert popup.evaluate("""async () => {
            const {site} = await import("./tabs.js");
            return [
                site({url: "https://example.org/", incognito: true}),
                site({url: "file:///test"}),
                site({url: "chrome://extensions"}),
                site({url: "safari-web-extension://app/page.html"}),
            ];
        }""") == [None] * 4
        extra_tab = next(tab for tab in all_tabs if tab["origin"] != origin)
        assert "other" in call(**{**read, "tab_id": extra_tab["tab_id"]})["text"]
        denied("tab_not_managed", operation="close", tab_id=extra_tab["tab_id"])
        opened_all = call(operation="open", url=second_origin + "/other")
        assert call(**{**read, "tab_id": opened_all["tab_id"]})["managed"]
        assert call(operation="close", tab_id=opened_all["tab_id"])["ok"]
        worker.evaluate("() => { chrome.permissions.contains = self.originalContains; }")
        popup.evaluate("""() => {
            chrome.permissions.request = window.originalRequest;
            chrome.permissions.contains = window.originalContains;
            window.originalRemove = chrome.permissions.remove.bind(chrome.permissions);
            chrome.permissions.remove = async ({origins}) => {
                window.removed = origins;
                return true;
            };
        }""")
        assert len(call(operation="list")["tabs"]) == 2
        popup.locator("#all").click()
        popup.locator("#broad").wait_for(state="hidden", timeout=3000)
        assert popup.evaluate("window.removed") == ["http://*/*", "https://*/*"]
        popup.evaluate("() => { chrome.permissions.remove = window.originalRemove; }")
        assert len(call(operation="list")["tabs"]) == 2
        denied("tab_unavailable", **{**read, "tab_id": extra_tab["tab_id"]})
        denied("site_not_allowed", operation="open", url=second_origin + "/other")
        for operation in ("close", "reload", "navigate"):
            extra = {"url": origin} if operation == "navigate" else {}
            denied("tab_not_managed", operation=operation, tab_id=tabs[0]["tab_id"], **extra)
        opened = call(operation="open", url=origin + "/agent")
        assert opened["ok"]
        agent_id = opened["tab_id"]
        assert focused() == user_window
        agent_window = worker.evaluate("id => chrome.tabs.get(id).then(t => t.windowId)", agent_id)
        assert agent_window == user_window
        group_id = worker.evaluate("id => chrome.tabs.get(id).then(t => t.groupId)", agent_id)
        assert group_id != -1
        assert worker.evaluate("id => chrome.tabGroups.get(id).then(g => g.title)", group_id) == "Agent"
        assert not worker.evaluate("id => chrome.tabs.get(id).then(t => t.active)", agent_id)
        assert call(**{**read, "tab_id": agent_id})["managed"]
        assert focused() == user_window
        next_id = call(operation="open", url=origin + "/next")["tab_id"]
        assert worker.evaluate("id => chrome.tabs.get(id).then(t => t.windowId)", next_id) == user_window
        assert worker.evaluate("id => chrome.tabs.get(id).then(t => t.groupId)", next_id) == group_id
        assert not worker.evaluate("id => chrome.tabs.get(id).then(t => t.active)", next_id)
        assert focused() == user_window
        denied("site_not_allowed", operation="navigate", tab_id=agent_id, url=second_origin + "/other")
        assert call(operation="navigate", tab_id=agent_id, url=origin + "/moved")["ok"]
        assert call(**{**read, "tab_id": agent_id})["managed"]
        assert worker.evaluate("id => chrome.tabs.get(id).then(t => t.url)", agent_id) == origin + "/moved"
        assert not worker.evaluate("id => chrome.tabs.get(id).then(t => t.active)", agent_id)
        assert focused() == user_window
        assert call(operation="reload", tab_id=agent_id)["ok"]
        assert call(**{**read, "tab_id": agent_id})["managed"]
        assert focused() == user_window
        assert call(operation="close", tab_id=next_id)["ok"]
        worker.evaluate("id => chrome.tabs.ungroup(id)", agent_id)
        denied("tab_not_managed", operation="close", tab_id=agent_id)
        new_id = call(operation="open", url=origin + "/new-group")["tab_id"]
        new_group = worker.evaluate("id => chrome.tabs.get(id).then(t => t.groupId)", new_id)
        assert new_group != -1
        assert call(**{**read, "tab_id": new_id})["managed"]
        assert call(operation="closegroup") == {"operation": "closegroup", "ok": True, "closed": 1}
        assert worker.evaluate("id => chrome.tabs.get(id).then(() => false, () => true)", new_id)
        assert worker.evaluate("() => chrome.tabGroups.query({}).then(gs => gs.length)") == 0
        worker.evaluate("id => chrome.tabs.remove(id)", agent_id)
        page.goto(second_origin + "/moved")
        remaining = call(operation="list")["tabs"]
        assert len(remaining) == 1
        # If Chrome drops individual grants too, keep the list but deny access until restored.
        worker.evaluate("() => { chrome.permissions.contains = async () => false; }")
        popup.add_init_script("""if (location.pathname === "/popup.html") {
          chrome.permissions.contains = async () => false;
          chrome.permissions.remove = async () => true;
        }""")
        popup.reload()
        popup.get_by_text("Restore access", exact=True).wait_for(timeout=3000)
        assert not call(operation="list")["tabs"]
        popup.get_by_text("Revoke").click(timeout=3000)
        popup.get_by_text("Revoke").wait_for(state="detached", timeout=3000)
        denied("site_not_allowed", operation="open", url=origin)
        read["tab_id"] = remaining[0]["tab_id"]
        with pytest.raises(ValueError) as error:
            call(**read)
        assert str(error.value) == "tab_unavailable"
        context.close()


def test_safari_controller_in_chromium(tmp_path):
    """Run Safari's JS with a synthetic native handler, never the user's browser."""
    playwright = pytest.importorskip("playwright.sync_api")
    extension = tmp_path / "safari"
    prepare = runpy.run_path(str(Path(__file__).parents[1] / "safari/prepare.py"))
    prepare["resources"](extension)
    manifest = extension / "manifest.json"
    cfg = json.loads(manifest.read_text())
    cfg["background"] = {"service_worker": "worker.js", "type": "module"}
    manifest.write_text(json.dumps(cfg))
    with playwright.sync_playwright() as pw:
        executable = os.getenv("TEST_CHROMIUM", pw.chromium.executable_path)
        if not Path(executable).exists():
            pytest.skip("Playwright Chromium is not installed")
        context = pw.chromium.launch_persistent_context(
            tmp_path / "profile", executable_path=executable, headless=True, channel="chromium",
            args=[f"--disable-extensions-except={extension}", f"--load-extension={extension}"],
        )
        worker = context.service_workers[0] if context.service_workers else context.wait_for_event("serviceworker")
        popup = context.new_page()
        popup.set_default_timeout(6000)
        popup.goto(worker.url.replace("worker.js", "popup.html"))
        context.add_init_script("""if (location.pathname === "/connection.html") {
          window.sent = [];
          chrome.runtime.sendNativeMessage = async (_, message) => {
            sent.push(message);
            if (sent.length === 5) document.body.dataset.received = "true";
            if (message.hello || message.result) return {ok: true};
            if (sent.length === 2) return {id: "a", job: {operation: "list"}};
            if (sent.length === 4) return {id: "b", job: {operation: "open", url: "https://example.org/"}};
            return {idle: true};
          };
        }""")
        with context.expect_page(timeout=6000) as opened:
            popup.locator("#connect").click()
        controller = opened.value
        controller.locator('body[data-received="true"]').wait_for(timeout=7000)
        assert controller.evaluate("sent[2]") == {"id": "a", "result": {"tabs": []}}
        assert controller.evaluate("sent[4].result.error.code") == "site_not_allowed"
        popup.reload()
        popup.get_by_text("Disconnect", exact=True).click()
        controller.get_by_text("Disconnected. You can close this tab.").wait_for(timeout=5000)
        context.close()
