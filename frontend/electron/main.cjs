const { app, BrowserWindow, shell, ipcMain, dialog } = require("electron");
const path = require("path");
const { spawn } = require("child_process");
const fs = require("fs");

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
    env: portable ? { ...process.env, BUDGET3D_PORT: "8643", HF_HUB_CACHE: path.join(dataDir || portableRoot, "hub"),
      ...(preferAMD ? { BUDGET3D_PREFER_ROCM: "1" } : {}),
      ...(modelFolder ? { BUDGET3D_MODELS_DIR: modelFolder } : {}),
      ...(dataDir ? { BUDGET3D_DATA_DIR: dataDir } : {}), HF_HUB_OFFLINE: "1", PYTHONNOUSERSITE: "1", PYTHONPATH: "",
      BUDGET3D_TRELLIS_ROOT: standalone ? portableRoot : path.resolve(process.resourcesPath, "..", "..") } : process.env,
    stdio: "pipe",
    windowsHide: true,
  });

  backendProc.stdout.on("data", (d) => process.stdout.write("[backend] " + d));
  backendProc.stderr.on("data", (d) => process.stderr.write("[backend] " + d));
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

// ─── Wait for backend to become ready ────────────────────────────────────────
const http = require("http");

function waitForBackend(retries = 30, delayMs = 1000) {
  return new Promise((resolve) => {
    const attempt = (n) => {
      http.get(`${API_URL}/api/health`, (res) => {
        if (res.statusCode === 200) return resolve(true);
        retry(n);
      }).on("error", () => retry(n));
    };
    const retry = (n) => {
      if (n <= 0) return resolve(false);
      setTimeout(() => attempt(n - 1), delayMs);
    };
    attempt(retries);
  });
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
    const ready = await waitForBackend(40, 500);
    if (!ready) {
      mainWin.loadURL(
        "data:text/html;charset=utf-8," +
          encodeURIComponent(getErrorHtml("Backend failed to start. Please reinstall the app."))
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
  return `<!DOCTYPE html><html>
<head><meta charset="utf-8"><style>
  body{margin:0;background:#0e1014;display:flex;flex-direction:column;
       align-items:center;justify-content:center;height:100vh;
       font-family:system-ui,sans-serif;color:#e2e8f0;}
  h1{font-size:1.8rem;margin:0 0 .5rem;display:flex;flex-direction:column;align-items:center;}
  p{color:#94a3b8;font-size:.95rem;}
  .spinner{width:36px;height:36px;border:4px solid #334155;
           border-top-color:#a855f7;border-radius:50%;
           animation:spin .8s linear infinite;margin-top:1.5rem;}
  @keyframes spin{to{transform:rotate(360deg)}}
</style></head>
<body>
  <h1>${logoHtml}Budget3D Studio</h1>
  <p>AI engine starting…</p>
  <div class="spinner"></div>
</body></html>`;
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
