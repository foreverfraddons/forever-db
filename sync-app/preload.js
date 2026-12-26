"use strict";
const { contextBridge, ipcRenderer } = require("electron");
const call = (name) => (...args) => ipcRenderer.invoke(name, ...args);
contextBridge.exposeInMainWorld("api", {
  state: call("state"), syncNow: call("sync-now"), setSettings: call("set-settings"), pickFolder: call("pick-folder"),
  online: call("online"), setNick: call("set-nick"), chatInfo: call("chat-info"),
  updateCheck: call("update-check"), addonCheck: call("addon-check"),
  devMe: call("dev-me"), devLogin: call("dev-login"), devRepos: call("dev-repos"), devCommits: call("dev-commits"),
  devInstall: call("dev-install"), devRestore: call("dev-restore"), devFollow: call("dev-follow"), shots: call("shots"), setBg: call("set-bg"), pickImage: call("pick-image"), bgImage: call("bg-image"), updateInstall: call("update-install"),
  ownerMe: call("owner-me"), ownerLogin: call("owner-login"), ownerLogout: call("owner-logout"), ownerList: call("owner-list"), ownerTicket: call("owner-ticket"),
  ownerChange: call("owner-change"), ownerSeen: call("owner-seen"), ownerShot: call("owner-shot"), ownerExport: call("owner-export"), ownerExportOpen: call("owner-export-open"),
  ownerCollectors: call("owner-collectors"), ownerCollector: call("owner-collector"),
  ownerRoutes: call("owner-routes"), ownerSend: call("owner-send"), ownerJobs: call("owner-jobs"), ownerOpenJobs: call("owner-open-jobs"),
  bugsMine: call("bugs-mine"),
  inbox: call("inbox"), inboxRead: call("inbox-read"), bugThread: call("bug-thread"), pickAttach: call("pick-attach"), bugReply: call("bug-reply"),
  bugThanks: call("bug-thanks"), bugDropFiles: call("bug-drop-files"), bugFile: call("bug-file"), dmGet: call("dm-get"), dmSend: call("dm-send"),
  ownerDms: call("owner-dms"), ownerDm: call("owner-dm"), ownerDmSend: call("owner-dm-send"), ownerMsg: call("owner-msg"), ownerBugSeen: call("owner-bug-seen"), ownerFilesDelete: call("owner-files-delete"),
  testing: call("testing"), testingAnswer: call("testing-answer"), testingClose: call("testing-close"), testingSend: call("testing-send"), testingVoid: call("testing-void"), testingApprove: call("testing-approve"), testingShot: call("testing-shot"), routesDecide: call("routes-decide"), routesShot: call("routes-shot"), testingOpenDir: call("testing-open-dir"),
  whatsNew: call("whatsnew"), whatsNewSeen: call("whatsnew-seen"),
  dbOverview: call("db-overview"), dbRows: call("db-rows"), openLink: call("open-link"),
  window: (what) => ipcRenderer.send("window", what),
  onState: (fn) => ipcRenderer.on("state", (_, s) => fn(s)),
  onGo: (fn) => ipcRenderer.on("go", (_, page, id) => fn(page, id)),
});
