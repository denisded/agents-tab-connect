import {handleTabs, trackAccess} from "./tabs.js";

let connection = null;
let ready = false;

function status() {
  return {connected: ready, pending: Boolean(connection) && !ready};
}

function publish() {
  void chrome.runtime.sendMessage({type: "status", ...status()}).catch(() => {});
}

function connect() {
  if (connection) return;
  const port = chrome.runtime.connectNative("local.agents_chrome_connect");
  connection = port;
  port.onDisconnect.addListener(() => {
    void chrome.runtime.lastError;
    if (connection !== port) return;
    connection = null;
    ready = false;
    publish();
  });
  port.onMessage.addListener(async message => {
    if (connection !== port) return;
    if (message.ready === true) {
      ready = true;
      publish();
      return;
    }
    if (!ready || typeof message.id !== "string" || !message.job) return;
    let result;
    try {
      result = await handleTabs(message.job);
    } catch {
      result = {error: {code: "tab_unavailable"}};
    }
    if (connection === port) port.postMessage({id: message.id, result});
  });
}

chrome.runtime.onMessage.addListener((message, sender, reply) => {
  if (sender.id !== chrome.runtime.id || sender.url !== chrome.runtime.getURL("popup.html")) return;
  if (message.type === "connect") connect();
  if (message.type === "disconnect") {
    connection?.disconnect();
    connection = null;
    ready = false;
  }
  reply(status());
});

trackAccess();
