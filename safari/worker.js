import {api, trackAccess} from "./tabs.js";

trackAccess();

async function control(type) {
  const {controller, readyUrl} = await api.storage.session.get(["controller", "readyUrl"]);
  if (type === "disconnect") {
    await api.storage.session.remove(["controller", "readyUrl"]);
    return {connected: false};
  }
  if (controller) {
    const tab = await api.tabs.get(controller.tab).catch(() => null);
    // The browser may omit even our own extension URL without the "tabs" permission.
    if (tab && !tab.incognito && (!tab.url || tab.url === controller.url)) {
      const connected = readyUrl === controller.url;
      return {connected, pending: !connected};
    }
    await api.storage.session.remove("controller");
  }
  if (type !== "connect") return {connected: false};
  const url = api.runtime.getURL("connection.html") + "#" + crypto.randomUUID();
  const tab = await api.tabs.create({url});
  if (tab.incognito) return {connected: false};
  await api.storage.session.set({controller: {url, tab: tab.id}});
  return {connected: false, pending: true};
}

api.runtime.onMessage.addListener((message, sender, reply) => {
  if (sender.url !== api.runtime.getURL("popup.html") ||
      (sender.id && sender.id !== api.runtime.id)) return;
  control(message.type).then(reply, () => reply({connected: false}));
  return true;
});

api.tabs.onRemoved.addListener(async id => {
  const {controller} = await api.storage.session.get("controller");
  if (controller?.tab === id) await api.storage.session.remove("controller");
});
