// Secure bridge between the UI (renderer) and the main process.
// The renderer never sees the API key or Node internals directly.
const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("api", {
  // Auth / setup
  unlock: (code) => ipcRenderer.invoke("unlock", code),
  hasKey: () => ipcRenderer.invoke("has-key"),
  saveKey: (key) => ipcRenderer.invoke("save-key", key),

  // Chat: send full message history; replies stream back via the callbacks below.
  chat: (messages) => ipcRenderer.invoke("chat", messages),
  onChunk: (cb) => ipcRenderer.on("chat-chunk", (_e, text) => cb(text)),
  onDone: (cb) => ipcRenderer.on("chat-done", () => cb()),
  onError: (cb) => ipcRenderer.on("chat-error", (_e, msg) => cb(msg)),

  // Main tells the UI to return to the lock screen (on every open).
  onLock: (cb) => ipcRenderer.on("lock", () => cb()),
});
