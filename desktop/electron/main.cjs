// Electron shell. It starts the local engine (python -m lekha desktop) and shows the page
// the engine serves; everything stays on this computer. LEKHA_PYTHON picks the interpreter
// (default: the repository's .venv, else python / python3 on PATH).
const { app, BrowserWindow, dialog, shell } = require("electron");
const { spawn } = require("node:child_process");
const fs = require("node:fs");
const path = require("node:path");

const repo = path.join(__dirname, "..", "..");
let engine = null;

function pythonPath() {
  if (process.env.LEKHA_PYTHON) return process.env.LEKHA_PYTHON;
  const venv = process.platform === "win32" ? path.join(repo, ".venv", "Scripts", "python.exe") : path.join(repo, ".venv", "bin", "python");
  if (fs.existsSync(venv)) return venv;
  return process.platform === "win32" ? "python" : "python3";
}

function startEngine() {
  return new Promise((resolve, reject) => {
    engine = spawn(pythonPath(), ["-m", "lekha", "desktop", "--port", "0", "--no-browser"], { cwd: repo, windowsHide: true });
    let out = "";
    const timer = setTimeout(() => reject(new Error("The engine did not start within 60 seconds.\n" + out)), 60000);
    const onData = (buf) => {
      out += buf.toString();
      const m = out.match(/http:\/\/127\.0\.0\.1:\d+\//);
      if (m) { clearTimeout(timer); resolve(m[0]); }
    };
    engine.stdout.on("data", onData);
    engine.stderr.on("data", onData);
    engine.on("error", (err) => { clearTimeout(timer); reject(err); });
    engine.on("exit", (code) => { clearTimeout(timer); reject(new Error(`The engine stopped (exit ${code}).\n${out}`)); });
  });
}

async function createWindow() {
  const win = new BrowserWindow({
    width: 1440, height: 920, minWidth: 1100, minHeight: 700, backgroundColor: "#eceaf4",
    webPreferences: { contextIsolation: true, nodeIntegration: false, sandbox: true },
  });
  // Links that leave the app open in the default browser, never inside the app window.
  win.webContents.setWindowOpenHandler(({ url }) => { shell.openExternal(url); return { action: "deny" }; });
  win.webContents.on("will-navigate", (e, url) => { if (!url.startsWith("http://127.0.0.1:")) e.preventDefault(); });
  try {
    win.loadURL(await startEngine());
  } catch (err) {
    dialog.showErrorBox("Lekhāparīkṣā could not start", String(err.message || err) + "\n\nCheck that the Python package is installed: pip install -e \".[all]\"");
    app.quit();
  }
}

if (!app.requestSingleInstanceLock()) app.quit();
else {
  app.whenReady().then(createWindow);
  app.on("window-all-closed", () => app.quit());
  app.on("quit", () => { if (engine) engine.kill(); });
}
