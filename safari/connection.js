import {api, handleTabs} from "./tabs.js";

const status = document.getElementById("status");
const stop = document.getElementById("stop");
const pause = ms => new Promise(resolve => setTimeout(resolve, ms));
const url = location.href;
const tab = await api.tabs.getCurrent();
let stopped = false;

async function current() {
  const {controller} = await api.storage.session.get("controller");
  return !stopped && tab && !tab.incognito && controller?.tab === tab.id && controller.url === url;
}

async function disconnect(text) {
  const {controller} = await api.storage.session.get("controller");
  stopped = true;
  if (controller?.url === url) await api.storage.session.remove("controller");
  status.textContent = text;
  stop.hidden = true;
}

stop.onclick = () => disconnect("Disconnected. You can close this tab.");
window.addEventListener("pagehide", () => {
  stopped = true;
  void disconnect("Disconnected.");
});

async function native(message) {
  const response = await api.runtime.sendNativeMessage("local.agentsconnect", message);
  if (!response || response.error) throw new Error("Host unavailable");
  return response;
}

async function run() {
  // The new tab can load before tabs.create returns its ID to the background script.
  for (let i = 0; i < 30 && !await current() && !stopped; i++) await pause(100);
  if (!await current()) return;
  const hello = await native({hello: true});
  if (!hello.ok || !await current()) return;
  await api.storage.session.set({readyUrl: url});
  status.textContent = "Connected to the Safari extension. Waiting for local agents.";
  while (await current()) {
    const message = await native({poll: true});
    if (message.id && message.job && await current()) {
      let result;
      try {
        result = await handleTabs(message.job);
      } catch {
        result = {error: {code: "tab_unavailable"}};
      }
      if (!await current()) return;
      await native({id: message.id, result});
    }
    await pause(700);
  }
}

try {
  await run();
  await disconnect("Disconnected. You can close this tab.");
} catch {
  await disconnect("Connection failed. Check the Safari app, signing team and App Group, then reconnect.");
}
