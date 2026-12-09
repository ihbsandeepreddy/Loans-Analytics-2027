const { contextBridge, ipcRenderer } = require("electron");
contextBridge.exposeInMainWorld("lekha", { run: (args) => ipcRenderer.invoke("lekha:run", args) });
