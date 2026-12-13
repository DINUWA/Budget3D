const { app, BrowserWindow, shell, ipcMain, dialog } = require("electron");
const path = require("path");
const { spawn } = require("child_process");
const fs = require("fs");
const { pathToFileURL } = require("node:url");
const { licenseStatus, updateStatus } = require("./distribution.cjs");
// Only ship publisher public keys and an approved HTTPS feed in release builds.
const distribution = Object.freeze({ licenseKey: null, updateKey: null, feed: null });
const { waitForBackend } = require("./readiness.cjs");
const instance = require("node:crypto").randomUUID();

// ─── Environment detection ────────────────────────────────────────────────────
const isDev = !app.isPackaged;
const portableRoot = path.join(process.resourcesPath, "studio");
const portablePython = path.join(portableRoot, "python", "python.exe");
const portable = !isDev && fs.existsSync(portablePython);
const standalone = portable && fs.existsSync(path.join(portableRoot, "standalone.flag"));
const dataDir = standalone ? require("./storage.cjs")(portableRoot, process.env) : "";
const preferences = path.join(app.getPath("userData"), "model-folder.txt");
function selectedModels() {
  if (!standalone || !fs.existsSync(preferences)) return "";
  const folder = fs.readFileSync(preferences, "utf8").trim();
  return path.isAbsolute(folder) ? folder : "";
}
const modelFolder = selectedModels();
const amdPreference = path.join(app.getPath("userData"), "prefer-rocm");
const preferAMD = standalone && fs.existsSync(amdPreference);
const API_URL = "http://127.0.0.1:" + (portable ? 8643 : 8642);
const DEV_URL = process.env.VITE_DEV_SERVER_URL || "http://localhost:5173";

// ─── Backend process management ───────────────────────────────────────────────
let backendProc = null;

/**
 * Locate the frozen backend.exe bundled under resources/backend/.
 * In dev mode the Python backend is started manually (run_dev.bat).
 */
function backendExePath() {
  // electron-builder copies extraResources → <app>/resources/
  return path.join(process.resourcesPath, "backend", "backend.exe");
}

function startBackend() {
  if (isDev) return; // dev: user runs run_dev.bat separately

  const exePath = portable ? portablePython : backendExePath();
  if (!fs.existsSync(exePath)) {
    console.error("[main] backend.exe not found at", exePath);
    return;
  }

  console.log("[main] Starting backend:", exePath);
  backendProc = spawn(exePath, portable ? [path.join(portableRoot, "backend", "app.py")] : [], {
    cwd: portable ? portableRoot : path.dirname(exePath),
    env: portable ? { ...process.env, BUDGET3D_INSTANCE: instance, BUDGET3D_PORT: "8643", HF_HUB_CACHE: path.join(dataDir || portableRoot, "hub"),
      ...(preferAMD ? { BUDGET3D_PREFER_ROCM: "1" } : {}),
      ...(modelFolder ? { BUDGET3D_MODELS_DIR: modelFolder } : {}),
      ...(dataDir ? { BUDGET3D_DATA_DIR: dataDir } : {}), HF_HUB_OFFLINE: "1", PYTHONNOUSERSITE: "1", PYTHONPATH: "",
      BUDGET3D_TRELLIS_ROOT: standalone ? portableRoot : path.resolve(process.resourcesPath, "..", "..") } : { ...process.env, BUDGET3D_INSTANCE: instance },
    stdio: "pipe",
    windowsHide: true,
  });

  backendProc.stdout.on("data", (d) => process.stdout.write("[backend] " + d));
  backendProc.stderr.on("data", (d) => process.stderr.write("[backend] " + d));
  backendProc.on("error", (err) => {
    console.error("[main] Backend failed to start", err.message);
    backendProc = null;
  });
  backendProc.on("exit", (code) => {
    console.log("[main] backend exited with code", code);
    backendProc = null;
  });
}

function stopBackend() {
  if (backendProc && !backendProc.killed) {
    console.log("[main] Stopping backend…");
    backendProc.kill("SIGTERM");
    backendProc = null;
  }
}

// ─── Window ──────────────────────────────────────────────────────────────────
let mainWin = null;

async function createWindow() {
  const appIconPath = path.join(
    __dirname,
    process.platform === "win32" ? "icon.ico" : "icon.png"
  );
  mainWin = new BrowserWindow({
    width: 1280,
    height: 820,
    minWidth: 960,
    minHeight: 640,
    title: "Budget3D Studio",
    icon: fs.existsSync(appIconPath) ? appIconPath : undefined,
    backgroundColor: "#0e1014",
    show: false, // show after content loads to avoid white flash
    webPreferences: {
      additionalArguments: standalone ? ["--budget3d-portable", "--studio-storage"] : portable ? ["--budget3d-portable"] : [],
      preload: path.join(__dirname, "preload.cjs"),
      contextIsolation: true,
      nodeIntegration: false,
    },
  });

  mainWin.once("ready-to-show", () => mainWin.show());

  // Open external links in system browser
  mainWin.webContents.setWindowOpenHandler(({ url }) => {
    shell.openExternal(url);
    return { action: "deny" };
  });

  if (isDev) {
    // Dev: load Vite dev server
    mainWin.loadURL(DEV_URL);
    mainWin.webContents.on("did-fail-load", () =>
      setTimeout(() => mainWin.loadURL(DEV_URL), 2000)
    );
  } else {
    // Production: show splash, wait for backend, then load app
    const splashHtml = getSplashHtml();
    mainWin.loadURL("data:text/html;charset=utf-8," + encodeURIComponent(splashHtml));

    console.log("[main] Waiting for backend to be ready…");
    const ready = await waitForBackend(API_URL, backendProc, instance);
    if (!mainWin || mainWin.isDestroyed()) return;
    if (!ready) {
      mainWin.loadURL(
        "data:text/html;charset=utf-8," +
          encodeURIComponent(getErrorHtml("Backend did not start. Close other Studio instances and try again."))
      );
      return;
    }

    // Load the bundled React app (served by backend static or file://)
    const indexPath = path.join(__dirname, "..", "dist", "index.html");
    mainWin.loadFile(indexPath);
  }
}

// ─── Splash / error pages ─────────────────────────────────────────────────────
function getSplashHtml() {
  let logoHtml = "⚡";
  try {
    const pngPath = path.join(__dirname, "icon.png");
    if (fs.existsSync(pngPath)) {
      const b64 = fs.readFileSync(pngPath).toString("base64");
      logoHtml = `<img src="data:image/png;base64,${b64}" alt="" style="width:72px;height:72px;margin-bottom:0.75rem;display:block;" />`;
    }
  } catch {
    // Fallback to text symbol if icon cannot be read
  }
  return `<!DOCTYPE html><html lang="en">
<head><meta charset="utf-8"><title>Budget3D Studio</title><style>
  body{margin:0;background:radial-gradient(ellipse at 50% 30%,#221938,transparent 58%),#0a0b11;
       display:grid;place-items:center;height:100vh;text-align:center;
       font:15px "Segoe UI",sans-serif;color:#f5f4ff}
  h1{font-size:30px;letter-spacing:-1px;margin:0;display:grid;justify-items:center}
  p{color:#c3bdd5;margin:20px auto 10px}
  small{color:#a7a4b9}
  .track{height:3px;width:240px;background:#302940;overflow:hidden;border-radius:4px;margin:28px auto 0}
  .track:before{content:"";display:block;width:55%;height:100%;
    background:linear-gradient(90deg,#ff80c8,#aa86ff,#6be4fd);animation:load 1.6s ease-in-out infinite alternate}
  @keyframes load{to{transform:translateX(82%)}}
  @media(prefers-reduced-motion:reduce){.track:before{animation:none;width:100%}}
</style></head>
<body><main>
  <h1>${logoHtml}Budget3D Studio</h1>
  <div class="track"></div>
  <p role="status">Starting the local AI engine…</p>
  <small>Choose which models to download in Model Management.</small>
</main></body></html>`;
}

function getErrorHtml(msg) {
  return `<!DOCTYPE html><html>
<head><meta charset="utf-8"><style>
  body{margin:0;background:#0e1014;display:flex;flex-direction:column;
       align-items:center;justify-content:center;height:100vh;
       font-family:system-ui,sans-serif;color:#e2e8f0;}
  h1{color:#f87171;}p{color:#94a3b8;max-width:480px;text-align:center;}
</style></head>
<body>
  <h1>⚠️ Startup Error</h1>
  <p>${msg}</p>
</body></html>`;
}

// ─── App lifecycle ────────────────────────────────────────────────────────────
app.whenReady().then(() => {
  if (standalone) {
    const renderer = pathToFileURL(path.join(__dirname, "../dist/index.html")).href;
    let check;
    ipcMain.handle("studio:distribution", async event => {
      if (!event.senderFrame || event.senderFrame !== mainWin?.webContents.mainFrame ||
          event.senderFrame.url !== renderer) throw Error("Unexpected sender");
      const version = app.getVersion();
      const now = Math.floor(Date.now() / 1000);
      if (!check || now - check.time >= 900 || now < check.time) {
        check = { time: now, result: updateStatus(distribution, version, now) };
      }
      const license = await licenseStatus(app.getPath("userData"), distribution.licenseKey, now);
      return { version, license, update: await check.result };
    });
  }
  if (standalone) ipcMain.handle("gpu:prefer-amd", (event, enabled) => {
    if (event.senderFrame !== mainWin?.webContents.mainFrame ||
        !event.senderFrame.url.startsWith("file:")) throw Error("Unexpected sender");
    if (enabled === true) fs.writeFileSync(amdPreference, "1");
    else if (fs.existsSync(amdPreference)) fs.unlinkSync(amdPreference);
    return enabled === true;
  });
  if (standalone) ipcMain.handle("models:choose", async (event, reset) => {
    if (event.senderFrame !== mainWin?.webContents.mainFrame ||
        !event.senderFrame.url.startsWith("file:")) throw Error("Unexpected sender");
    let folder = "";
    if (!reset) {
      const result = await dialog.showOpenDialog(mainWin, {
        title: "Choose model storage (existing files stay in place)",
        properties: ["openDirectory", "createDirectory"],
      });
      if (result.canceled) return null;
      folder = result.filePaths[0];
      fs.accessSync(folder, fs.constants.W_OK);
    }
    fs.mkdirSync(path.dirname(preferences), { recursive: true });
    fs.writeFileSync(preferences, folder, "utf8");
    return folder || "Default location";
  });
  startBackend();
  createWindow();

  app.on("activate", () => {
    if (BrowserWindow.getAllWindows().length === 0) createWindow();
  });
});

app.on("window-all-closed", () => {
  stopBackend();
  if (process.platform !== "darwin") app.quit();
});

app.on("before-quit", stopBackend);
