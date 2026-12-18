import {api as chrome, allowedSites, allEnabled, pattern, site, webPatterns} from "./tabs.js";

const share = document.getElementById("share");
const message = document.getElementById("message");
const list = document.getElementById("sites");
const toggle = document.getElementById("all");
const warning = document.getElementById("warning");
const confirmAll = document.getElementById("confirm");
const cancel = document.getElementById("cancel");

toggle.onchange = async () => {
  if (toggle.checked) {
    toggle.checked = false;
    warning.hidden = false;
    cancel.focus();
    return;
  }
  toggle.disabled = true;
  try {
    // Narrow the connector's policy before asking the browser to drop wildcard grants.
    await chrome.storage.local.set({allWebsites: false});
    await chrome.permissions.remove({origins: webPatterns});
    await render();
  } catch {
    await render();
    message.textContent = "Check your browser’s site permissions. The change could not be completed.";
  }
};

cancel.onclick = () => {
  warning.hidden = true;
  toggle.focus();
};

confirmAll.onclick = async () => {
  confirmAll.disabled = true;
  toggle.disabled = true;
  warning.hidden = true;
  try {
    const granted = await chrome.permissions.request({origins: webPatterns});
    if (granted && await chrome.permissions.contains({origins: webPatterns})) {
      await chrome.storage.local.set({allWebsites: true});
    } else {
      message.textContent = "The browser did not grant access to all websites.";
      return;
    }
    await render();
  } catch {
    message.textContent = "Could not enable all websites. Check the extension’s permissions.";
  } finally {
    toggle.disabled = false;
    confirmAll.disabled = false;
  }
};

async function revoke(origin) {
  const sharedSites = (await allowedSites()).filter(s => s !== origin);
  await chrome.storage.local.set({sharedSites});
  const host = pattern(origin);
  if (!sharedSites.some(s => pattern(s) === host)) {
    await chrome.permissions.remove({origins: [host]});
  }
}

async function render() {
  const all = await allEnabled();
  toggle.checked = all;
  toggle.disabled = false;
  document.getElementById("broad").hidden = !all;
  list.hidden = all;
  if (all) {
    share.hidden = true;
    message.textContent = "";
    return;
  }
  const [tab] = await chrome.tabs.query({active: true, currentWindow: true});
  const origin = site(tab);
  const sites = await allowedSites();
  message.textContent = origin ? "" : "To allow a site, open it in a regular browser tab first.";
  share.hidden = !origin || sites.includes(origin);
  share.textContent = "Allow " + origin;
  share.onclick = async () => {
    try {
      if (!await chrome.permissions.request({origins: [pattern(origin)]})) {
        message.textContent = "The browser did not grant access to this site.";
        return;
      }
      try {
        await chrome.storage.local.set({sharedSites: [...new Set([...await allowedSites(), origin])]});
      } catch (error) {
        const host = pattern(origin);
        if (!(await allowedSites()).some(s => pattern(s) === host)) {
          await chrome.permissions.remove({origins: [host]}).catch(() => {});
        }
        throw error;
      }
      await render();
    } catch {
      message.textContent = "Could not add this site. Check the extension’s permissions.";
    }
  };
  list.replaceChildren();
  for (const name of sites) {
    const row = document.createElement("li");
    const label = document.createElement("span");
    label.textContent = name;
    if (!await chrome.permissions.contains({origins: [pattern(name)]})) {
      const restore = document.createElement("button");
      restore.textContent = "Restore access";
      restore.onclick = async () => {
        try {
          if (await chrome.permissions.request({origins: [pattern(name)]})) await render();
          else message.textContent = "The browser did not restore access to this site.";
        } catch {
          message.textContent = "Could not restore access. Check the extension’s permissions.";
        }
      };
      label.append(" ", restore);
    }
    const button = document.createElement("button");
    button.textContent = "Revoke";
    button.onclick = async () => {
      try { await revoke(name); } finally { await render(); }
    };
    row.append(label, button);
    list.append(row);
  }
}
try {
  await render();
} catch {
  message.textContent = "Could not check site access. Check the extension’s permissions.";
}

const button = document.getElementById("connect");
function showStatus({connected, pending}) {
  document.getElementById("status").textContent = connected ? "Connected to the local host." :
    pending ? "Connecting…" : "Disconnected. If this is your first time, follow the setup steps in the README.";
  button.hidden = false;
  button.textContent = connected || pending ? "Disconnect" : "Connect";
  button.onclick = async () => showStatus(await chrome.runtime.sendMessage({
    type: connected || pending ? "disconnect" : "connect",
  }));
}
chrome.runtime.onMessage.addListener(message => {
  if (message.type === "status") showStatus(message);
});
showStatus(await chrome.runtime.sendMessage({type: "status"}));
