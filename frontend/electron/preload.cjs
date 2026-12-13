const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("budget3d", {
  distribution: process.argv.includes("--studio-storage")
    ? (action) => ipcRenderer.invoke("studio:distribution", action) : null,
  preferAMD: process.argv.includes("--studio-storage")
    ? (enabled) => ipcRenderer.invoke("gpu:prefer-amd", enabled) : null,
  chooseModels: process.argv.includes("--studio-storage")
    ? (reset = false) => ipcRenderer.invoke("models:choose", reset) : null,
  platform: process.platform,
  apiUrl: process.argv.includes("--budget3d-portable") ? "http://127.0.0.1:8643" : "http://127.0.0.1:8642",
  versions: process.versions,
});
