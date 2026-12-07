const { contextBridge, ipcRenderer } = require("electron");

// 畫面只能透過這些功能跟主程式溝通
contextBridge.exposeInMainWorld("typec", {
  invoke: async (name, arg) => {
    const r = await ipcRenderer.invoke(name, arg);
    if (!r.ok) { const e = new Error(r.error); e.status = r.status; throw e; }
    return r.data;
  },
  on: (channel, fn) => {
    if (!["state", "pet:say", "pet:mood", "pet:live", "pet:act"].includes(channel)) return;
    ipcRenderer.on(channel, (_e, data) => fn(data));
  },
});
