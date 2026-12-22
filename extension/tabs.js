export const api = globalThis.browser ?? globalThis.chrome;
const chrome = api;
export const webPatterns = ["http://*/*", "https://*/*"];

// Host permissions cover every port. Individual approvals always use exact origins.
export function site(tab) {
  if (!tab?.url || tab.incognito || tab.id < 0 || tab.url.length > 65536) return null;
  if (!URL.canParse(tab.url)) return null;
  const url = new URL(tab.url);
  if (url.username || url.password || !["https:", "http:"].includes(url.protocol)) return null;
  return url.origin;
}

export function pattern(origin) {
  const url = new URL(origin);
  return url.protocol + "//" + url.hostname + "/*";
}

export async function allowedSites() {
  const {sharedSites = []} = await chrome.storage.local.get("sharedSites");
  return sharedSites;
}

export async function allEnabled() {
  const {allWebsites} = await chrome.storage.local.get("allWebsites");
  return allWebsites === true && await chrome.permissions.contains({origins: webPatterns});
}

async function access() {
  if (await allEnabled()) {
    return {patterns: webPatterns, allows: origin => Boolean(origin)};
  }
  const saved = await allowedSites();
  const grants = await Promise.all(saved.map(origin => chrome.permissions.contains({origins: [pattern(origin)]})));
  const sites = new Set(saved.filter((_, i) => grants[i]));
  return {patterns: [...new Set([...sites].map(pattern))], allows: origin => sites.has(origin)};
}

function summary(tab, session) {
  return {
    tab_id: tab.id, origin: site(tab), title: (tab.title || "").slice(0, 300), active: tab.active,
    managed: canManage(tab, session),
  };
}

const agentKey = id => "agentTab:" + id;

export function forgetTab(id) {
  void chrome.storage.session.remove(agentKey(id));
}

export function trackAccess() {
  chrome.tabs.onRemoved.addListener(forgetTab);
  chrome.tabs.onDetached?.addListener(forgetTab);
  chrome.permissions.onRemoved.addListener(async ({origins}) => {
    if (!origins?.length) return;
    if (origins.some(p => webPatterns.includes(p) || p === "<all_urls>" || p === "*://*/*")) {
      await chrome.storage.local.set({allWebsites: false});
    }
    // Keep saved origins when removing wildcard permissions also revokes hosts.
    // access() checks the browser's current grants on every call.
  });
}

// Chrome groups agent tabs in the user's current window. Browsers without tab groups
// (for example Safari) keep using a separate window, tracked by agentWindow.
const grouped = Boolean(chrome.tabGroups && chrome.tabs.group);

function canManage(tab, session) {
  if (tab.pinned || session[agentKey(tab.id)] !== true) return false;
  if (grouped) {
    return Boolean(session.agentGroup) && tab.windowId === session.agentGroup.windowId &&
      tab.groupId === session.agentGroup.groupId;
  }
  return tab.windowId === session.agentWindow;
}

function destination(value, allows) {
  if (typeof value !== "string" || value.length > 8192 || !/^https?:\/\//i.test(value)) return null;
  try {
    const url = new URL(value);
    if (url.username || url.password || !allows(site({url: url.href}))) return null;
    return url.href;
  } catch {
    return null;
  }
}

async function targetWindow() {
  const focused = await chrome.windows.getLastFocused({windowTypes: ["normal"]}).catch(() => null);
  if (focused && focused.type === "normal" && !focused.incognito) return focused.id;
  const normal = (await chrome.windows.getAll({windowTypes: ["normal"]})).find(w => !w.incognito);
  if (normal) return normal.id;
  const created = await chrome.windows.create({type: "normal", focused: false, incognito: false});
  return created.id;
}

async function openGroupedTab(url, session) {
  // Open a background tab in the user's current window and attach it to the agent group.
  const windowId = await targetWindow();
  let groupId = null;
  const saved = session.agentGroup;
  if (saved && saved.windowId === windowId) {
    const group = await chrome.tabGroups.get(saved.groupId).catch(() => null);
    if (group && group.windowId === windowId) groupId = group.id;
  }
  const tab = await chrome.tabs.create({windowId, url, active: false});
  try {
    if (groupId === null) {
      groupId = await chrome.tabs.group({tabIds: tab.id, createProperties: {windowId}});
      await chrome.tabGroups.update(groupId, {title: "Agent", color: "blue"}).catch(() => {});
    } else {
      await chrome.tabs.group({groupId, tabIds: tab.id});
    }
  } catch (error) {
    await chrome.tabs.remove(tab.id).catch(() => {});
    throw error;
  }
  await chrome.storage.session.set({agentGroup: {groupId, windowId}, [agentKey(tab.id)]: true});
  return {tab_id: tab.id};
}

async function openWindowTab(url, windowId) {
  // Browsers without tab groups: keep the selected tab visible in a separate window.
  const existing = Number.isInteger(windowId) && await chrome.windows.get(windowId).catch(() => null);
  let tab;
  if (existing && !existing.incognito && existing.type === "normal") {
    tab = await chrome.tabs.create({windowId, url, active: false});
    await chrome.tabs.update(tab.id, {active: true});
  } else {
    const created = await chrome.windows.create({url, type: "normal", focused: false, incognito: false});
    tab = created.tabs?.[0] ?? (await chrome.tabs.query({windowId: created.id, active: true}))[0];
    if (!tab) {
      await chrome.windows.remove(created.id).catch(() => {});
      throw new Error("No tab");
    }
    windowId = created.id;
  }
  await chrome.storage.session.set({agentWindow: windowId, [agentKey(tab.id)]: true});
  return {tab_id: tab.id};
}

async function openAgentTab(url, session) {
  return grouped ? openGroupedTab(url, session) : openWindowTab(url, session.agentWindow);
}

async function closeAgentTabs(session) {
  // Close only tabs this extension opened; tabs the user dragged in stay where they are.
  const scope = grouped ? {groupId: session.agentGroup?.groupId} : {windowId: session.agentWindow};
  if (scope.groupId === undefined && scope.windowId === undefined) return 0;
  const tabs = await chrome.tabs.query(scope).catch(() => []);
  if (!tabs.length) return 0;
  const marks = await chrome.storage.session.get(tabs.map(tab => agentKey(tab.id)));
  let closed = 0;
  for (const tab of tabs) {
    if (!tab.pinned && marks[agentKey(tab.id)] === true) {
      try {
        await chrome.tabs.remove(tab.id);
        closed += 1;
      } catch {
        // The tab or its window may already be gone.
      }
    }
  }
  await chrome.storage.session.remove(["agentGroup", "agentWindow", ...tabs.map(tab => agentKey(tab.id))]);
  return closed;
}

// Runs in the isolated world of the top frame. Never read input values, attributes or HTML.
export function visibleText(origin) {
  if (location.origin !== origin || !document.body) return null;
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT, {
    acceptNode(node) {
      if (node.nodeType === Node.TEXT_NODE) return NodeFilter.FILTER_ACCEPT;
      if (node.isContentEditable || node.matches("input,textarea,select,script,style,noscript,iframe,[hidden],[role=textbox]")) {
        return NodeFilter.FILTER_REJECT;
      }
      const style = getComputedStyle(node);
      if (style.display === "none" || style.visibility !== "visible" || style.opacity === "0") {
        return NodeFilter.FILTER_REJECT;
      }
      return NodeFilter.FILTER_SKIP;
    },
  });
  if (document.body.isContentEditable || !document.body.checkVisibility({opacityProperty: true, visibilityProperty: true})) {
    return {text: "", truncated: false};
  }
  const range = document.createRange();
  let text = "", previous;
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    const value = node.data.slice(0, 200001).trim();
    if (!value) continue;
    range.selectNodeContents(node);
    if (!range.getClientRects().length) continue;
    const block = node.parentElement.closest("p,div,li,td,th,tr,pre,h1,h2,h3,h4,h5,h6,article,section");
    if (text) text += block === previous ? " " : "\n";
    text += value;
    previous = block;
    if (text.length > 200000 || node.data.length > 200000) {
      return {text: text.slice(0, 200000), truncated: true};
    }
  }
  return {text, truncated: false};
}

export async function handleTabs(job) {
  const denied = {error: {code: "tab_unavailable"}};
  if (job.operation === "list") {
    const {patterns, allows} = await access();
    if (!patterns.length) return {tabs: []};
    const tabs = await chrome.tabs.query({url: patterns});
    const session = await chrome.storage.session.get(["agentGroup", "agentWindow", ...tabs.map(tab => agentKey(tab.id))]);
    const current = await access();
    const visible = tabs.filter(tab => {
      const origin = site(tab);
      return allows(origin) && current.allows(origin) && !tab.pendingUrl;
    });
    return {tabs: visible.slice(0, 500).map(tab => summary(tab, session)), truncated: visible.length > 500};
  }
  try {
    const {allows} = await access();
    const session = await chrome.storage.session.get(["agentGroup", "agentWindow", agentKey(job.tab_id)]);
    if (job.operation === "closegroup") return {closed: await closeAgentTabs(session)};
    const url = destination(job.url, allows);
    if (["open", "navigate"].includes(job.operation) && !url) return {error: {code: "site_not_allowed"}};
    if (job.operation === "open") return await openAgentTab(url, session);
    if (!Number.isInteger(job.tab_id)) return denied;
    let tab = await chrome.tabs.get(job.tab_id);
    // A follow-up read can arrive before Chrome commits the requested navigation.
    if (job.operation === "read" && canManage(tab, session)) {
      for (let i = 0; i < 30 && (tab.pendingUrl || tab.status === "loading"); i++) {
        await new Promise(resolve => setTimeout(resolve, 100));
        tab = await chrome.tabs.get(job.tab_id);
      }
    }
    const origin = site(tab);
    if (!allows(origin) || tab.pendingUrl) return denied;
    if (job.operation !== "read") {
      if (!canManage(tab, session)) return {error: {code: "tab_not_managed"}};
      if (job.operation === "navigate") {
        await chrome.tabs.update(tab.id, {url});
      } else if (job.operation === "reload") {
        await chrome.tabs.reload(tab.id);
      } else if (job.operation === "close") {
        await chrome.tabs.remove(tab.id);
      } else {
        return denied;
      }
      return {tab_id: tab.id};
    }
    if (tab.discarded) return denied;
    const [frame] = await chrome.scripting.executeScript({
      target: {tabId: tab.id}, world: "ISOLATED", func: visibleText, args: [origin],
    });
    const current = await chrome.tabs.get(tab.id);
    if (!frame?.result || current.url !== tab.url || current.pendingUrl ||
        !(await access()).allows(site(current))) return denied;
    return {...summary(current, session), ...frame.result};
  } catch {
    return denied;
  }
}
