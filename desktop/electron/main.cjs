// Electron shell. Everything runs locally; the renderer talks to the Python
// package through the narrow "lekha:run" bridge below (python -m lekha ...).
const { app, BrowserWindow, ipcMain } = require("electron");
const { execFile } = require("node:child_process");
const path = require("node:path");

const ALLOWED = new Set(["status", "check", "export", "summary", "init", "ingest", "standardise", "demo"]);

ipcMain.handle("lekha:run", (_event, args) => {
  if (!Array.isArray(args) || !ALLOWED.has(args[0]) || !args.every((a) => typeof a === "string")) {
    return Promise.resolve({ ok: false, stdout: "", stderr: "command not allowed" });
  }
  const python = process.env.LEKHA_PYTHON || "python3";
  return new Promise((resolve) => {
    execFile(python, ["-m", "lekha", ...args], { timeout: 10 * 60 * 1000 }, (err, stdout, stderr) =>
      resolve({ ok: !err, stdout, stderr })
    );
  });
});

function createWindow() {
  const win = new BrowserWindow({
    width: 1440,
    height: 920,
    minWidth: 1100,
    minHeight: 700,
    backgroundColor: "#eceaf4",
    webPreferences: { preload: path.join(__dirname, "preload.cjs"), contextIsolation: true, nodeIntegration: false },
  });
  if (process.env.VITE_DEV_SERVER_URL) win.loadURL(process.env.VITE_DEV_SERVER_URL);
  else win.loadFile(path.join(__dirname, "..", "dist", "index.html"));
}

app.whenReady().then(createWindow);
app.on("window-all-closed", () => app.quit());
