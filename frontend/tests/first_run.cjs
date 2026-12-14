// Run with Electron after building the renderer. All backend replies are local fixtures.
const { app, BrowserWindow, session, ipcMain } = require("electron");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
app.setPath("userData", fs.mkdtempSync(path.join(app.getPath("temp"), "studio-setup-")));
app.disableHardwareAcceleration();

app.whenReady().then(async () => {
  let available = true;
  let installed = false;
  let mesh = false;
  const mutations = [];
  const preferences = [];
  const calls = [];
  ipcMain.handle("studio:distribution", (_, action) => {
    if (action) calls.push(action);
    return { version: "0.1.0", license: { state: calls.includes("activate") ? "valid" : "missing" },
      update: { state: "available", version: "0.2.0", installable: true } };
  });
  ipcMain.handle("gpu:prefer-amd", (_, value) => {
    preferences.push(value);
    return value;
  });
  session.defaultSession.protocol.handle("http", request => {
    const route = new URL(request.url).pathname;
    if (request.method !== "GET") mutations.push(route);
    const replies = {
      "/api/health": { ok: true, repo_ok: true, engines: { trellis2: { runtime_ready: mesh } } },
      "/api/gpu": { available, name: "Test GPU", error: "private-message", runtime: "CUDA", vram_gb: 4,
        recommended_preset: "low", engines: { budget3d: { enabled: available }, trellis2: { enabled: mesh } } },
      "/api/assets": { assets: [] },
      "/api/models": { models: [
        { id: "trellis2", name: "TRELLIS.2" },
        { id: "budget3d_turbo", name: "Idol-Turbo", path: "private-folder", installed, download_estimate: 2 ** 32, free_bytes: 2 ** 30 },
      ] },
    };
    return new Response(JSON.stringify(replies[route] || {}), {
      headers: { "Access-Control-Allow-Origin": "*", "Content-Type": "application/json" },
    });
  });
  const win = new BrowserWindow({ show: false, width: 960, height: 640,
    webPreferences: { backgroundThrottling: false, additionalArguments: ["--studio-storage"], preload: path.join(__dirname, "../electron/preload.cjs") } });
  const page = win.webContents;
  const js = code => page.executeJavaScript(code);
  const wait = async code => {
    for (let n = 0; n < 100; n++) {
      if (await js(code)) return;
      await new Promise(resolve => setTimeout(resolve, 60));
    }
    throw Error("Missing " + code + " / " + await js("document.body.innerText.slice(-400)"));
  };
  const load = () => win.loadFile(path.resolve(process.env.STUDIO_TEST_DIST || path.join(__dirname, "../dist"), "index.html"));
  const click = selector => js("document.querySelector(" + JSON.stringify(selector) + ").click()");
  const shot = async name => {
    if (process.env.STUDIO_TEST_SHOTS) {
      // Hidden Electron windows can return the previous frame on first capture.
      await page.capturePage();
      await new Promise(resolve => setTimeout(resolve, 300));
      fs.writeFileSync(path.join(process.env.STUDIO_TEST_SHOTS, name + ".png"), (await page.capturePage()).toPNG());
    }
  };
  const primary = ".studio-setup .btn-cosmic";
  await load();
  await wait("document.querySelector('dialog[open] .setup-device')?.innerText.includes('Test GPU')");
  await shot("welcome");
  await click(".setup-language button:last-child");
  await wait("document.documentElement.lang === 'si'");
  await click(primary);
  await wait("document.querySelector('.setup-warning')?.innerText.includes('4.00 GiB')");
  await shot("models");
  await click(primary);
  await wait("document.querySelector('.model-card-title')?.innerText.includes('Idol-Turbo')");
  assert.equal(await js("document.querySelector('.rail-btn.active').innerText.includes('3DGS')"), true);
  await load();
  await wait("!!document.querySelector('.rail-bottom button')");
  assert.equal(await js("document.querySelector('dialog') === null"), true);
  assert.equal(await js("document.documentElement.lang"), "si");
  await click(".rail-bottom button");
  await click(".prop-list > button.btn-ghost");
  await wait("!!document.querySelector('dialog[open]')");
  await click(".studio-setup footer button:first-child");
  await js("localStorage.removeItem('budget3d_setup_v1')");
  available = false;
  await load();
  await wait("document.querySelector('.setup-device')?.innerText.includes('driver')");
  await click(primary);
  await wait("!!document.querySelector('#gpu-check-target')");
  await js("localStorage.removeItem('budget3d_setup_v1')");
  available = true;
  installed = true;
  await load();
  await wait("!!document.querySelector('.studio-setup .btn-cosmic:enabled')");
  await click(primary);
  await wait("document.querySelector('.studio-setup section')?.innerText.includes('ස්ථාපනය')");
  await click(primary);
  await wait("!document.querySelector('dialog[open], .settings-modal-card')");
  await js("localStorage.removeItem('budget3d_setup_v1')");
  mesh = true;
  await load();
  await wait("!!document.querySelector('.studio-setup .btn-cosmic:enabled')");
  await click(primary);
  await wait("document.querySelectorAll('.setup-choices button').length === 2");
  await click(".studio-setup footer button:first-child");
  await wait("!!document.querySelector('.setup-language')");
  await click(primary);
  await click(primary);
  await wait("document.querySelector('.model-card-title')?.innerText.includes('TRELLIS.2')");
  await click(".settings-cat-btn");
  await wait("!!document.querySelector('#save-diagnostics:enabled')");
  await wait("document.querySelector('#distribution-status')?.innerText.includes('0.2.0')");
  for (const id of ["activate-license", "refresh-update", "install-update"]) {
    await wait("!!document.querySelector('#" + id + ":enabled')");
    await click("#" + id);
  }
  await wait("!!document.querySelector('#install-update:enabled')");
  assert.deepEqual(calls, ["activate", "refresh", "install"]);
  const saved = path.join(app.getPath("userData"), "diagnostics.json");
  const download = new Promise(resolve => {
    page.session.once("will-download", (_, item) => {
      item.setSavePath(saved);
      item.once("done", (_, state) => resolve(state));
    });
  });
  await click("#save-diagnostics");
  assert.equal(await download, "completed");
  const raw = fs.readFileSync(saved, "utf8");
  assert(!raw.includes("private-"));
  const report = JSON.parse(raw);
  assert.equal(report.gpu.name, "Test GPU");
  assert.equal(report.models.find(m => m.id === "budget3d_turbo").installed, true);
  await js("localStorage.setItem('keep-me','value')");
  await click("#reset-preferences");
  await click("#cancel-reset");
  assert.deepEqual(preferences, []);
  assert.equal(await js("document.documentElement.lang"), "si");
  await click("#reset-preferences");
  await click("#confirm-reset");
  await wait("!!document.querySelector('dialog[open]') && document.documentElement.lang === 'en'");
  assert.equal(await js("localStorage.getItem('budget3d_setup_v1')"), null);
  assert.equal(await js("localStorage.getItem('keep-me')"), "value");
  assert.deepEqual(preferences, [false]);
  assert.deepEqual(mutations, []);
  console.log("Diagnostics, cancel and confirmed reset passed");
  console.log("First launch, language, space warning, manual models, reopen, unavailable GPU and installed model passed");
  app.exit(0);
}).catch(error => { console.error(error); app.exit(1); });
setTimeout(() => app.exit(2), 45000);
