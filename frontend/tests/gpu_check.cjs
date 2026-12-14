// Run with electron tests/gpu_check.cjs after building the frontend.
const { app, BrowserWindow } = require("electron");
const fs = require("node:fs");
const path = require("node:path");
const assert = require("node:assert/strict");
const dir = fs.mkdtempSync(path.join(app.getPath("temp"), "studio-check-"));
app.setPath("userData", dir);
app.disableHardwareAcceleration();
app.whenReady().then(async () => {
  const win = new BrowserWindow({ show: false, width: 960, height: 640 });
  const page = win.webContents;
  const js = code => page.executeJavaScript(code);
  const wait = async code => {
    for (let n = 0; n < 100; n++) {
      if (await js(code)) return;
      await new Promise(resolve => setTimeout(resolve, 100));
    }
    throw Error("Missing UI " + code);
  };
  page.session.webRequest.onBeforeRequest({urls: ["http://*/*","https://*/*"]},
    (_, callback) => callback({cancel: true}));
  const saved = path.join(dir, "gpu.json");
  const download = new Promise(resolve => {
    page.session.once("will-download", (_, item) => {
      item.setSavePath(saved);
      item.once("done", (_, state) => resolve(state));
    });
  });
  await win.loadFile(path.join(__dirname, "../dist/index.html"));
  await wait('!!document.querySelector(".rail-bottom button")');
  await js('document.querySelector(".rail-bottom button").click()');
  await wait('!!document.querySelector("#gpu-check-target")');
  await js(`{
    const select = document.querySelector("#gpu-check-target");
    select.value = "radeon";
    select.dispatchEvent(new Event("change", { bubbles: true }));
    window.fetch = async (url, opts) => {
      if (!url.endsWith("/api/gpu/check?target=radeon") || opts.method !== "POST") throw Error("wrong endpoint");
      return {ok:true, json:async()=>({target:"radeon", gpu:{available:true, name:"RTX", runtime:"CUDA", vram_gb:12},
        generation:"not_run", status:"expected_rocm", fallback:true})};
    };
    true;
  }`);
  await js('document.querySelector("#gpu-check-target").nextElementSibling.click()');
  await wait('document.body.innerText.includes("Fell back to CUDA")');
  await js('[...document.querySelectorAll("button")].find(b => b.innerText === "Save JSON report").click()');
  assert.equal(await download, "completed");
  const report = JSON.parse(fs.readFileSync(saved, "utf8"));
  assert.equal(report.status, "expected_rocm");
  assert.equal(report.generation, "not_run");
  console.log("Settings, Radeon fallback and JSON download passed");
  app.exit(0);
}).catch(error => { console.error(error); app.exit(1); });
setTimeout(() => app.exit(2), 60000);
