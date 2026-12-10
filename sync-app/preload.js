"use strict";
const { contextBridge, ipcRenderer } = require("electron");
const call = (name) => (...args) => ipcRenderer.invoke(name, ...args);
contextBridge.exposeInMainWorld("api", {
  state: call("state"), syncNow: call("sync-now"), setSettings: call("set-settings"), pickFolder: call("pick-folder"),
  online: call("online"), setNick: call("set-nick"), chatInfo: call("chat-info"),
  updateCheck: call("update-check"), addonCheck: call("addon-check"),
  devMe: call("dev-me"), devLogin: call("dev-login"), devRepos: call("dev-repos"), devCommits: call("dev-commits"),
  devInstall: call("dev-install"), devRestore: call("dev-restore"), devFollow: call("dev-follow"), shots: call("shots"), setBg: call("set-bg"), pickImage: call("pick-image"), bgImage: call("bg-image"), updateInstall: call("update-install"),
  dbOverview: call("db-overview"), dbRows: call("db-rows"), openLink: call("open-link"),
  window: (what) => ipcRenderer.send("window", what),
  onState: (fn) => ipcRenderer.on("state", (_, s) => fn(s)),
});
