const fs = require("node:fs");
const path = require("node:path");
const { spawn } = require("node:child_process");
const { createHash } = require("node:crypto");

const runtime = "73CAD29DDFBB9D63C4ADDA008E4D99B252B84940C4D082719DF32F35A81F34BC";
const maxSize = 128 * 1024 * 1024;

function compatible(record, config, before) {
  return record?.mode === "desktop-v1" && record.archiveSHA256.toUpperCase() === runtime &&
    /^[a-f0-9]{40}$/i.test(config.thumbprint) && /^[a-f0-9]{64}$/i.test(record.desktopSHA256) &&
    record.previousSHA256 === before && record.desktopSHA256 !== before;
}

async function download(record, config, stage, request = fetch) {
  const url = new URL("./" + record.version + "/Budget3D-Preview.exe", config.feed);
  if (url.protocol !== "https:" || url.username || url.password) throw Error("Invalid origin");
  const response = await request(url, {
    redirect: "error", credentials: "omit", signal: AbortSignal.timeout(180000),
  });
  if (response.status !== 200 || Number(response.headers.get("content-length")) > maxSize)
    throw Error("Invalid installer response");
  const final = path.join(stage, "Budget3D-Preview.exe");
  const part = final + ".part";
  const file = await fs.promises.open(part, "wx");
  const hash = createHash("sha256");
  let size = 0;
  try {
    for await (const chunk of response.body) {
      size += chunk.length;
      if (size > maxSize) throw Error("Installer exceeds limit");
      hash.update(chunk);
      await file.writeFile(chunk);
    }
    await file.sync();
    if (!size || hash.digest("hex") !== record.installerSHA256.toLowerCase())
      throw Error("Installer digest mismatch");
    await file.close();
    await fs.promises.link(part, final);
  } finally {
    await file.close();
    await fs.promises.unlink(part);
  }
}

function installedDigest() {
  // Electron's patched fs treats app.asar as a directory.
  return createHash("sha256").update(require("original-fs").readFileSync(
    path.join(process.resourcesPath, "app.asar"))).digest("hex");
}

async function stageUpdate(record, config) {
  if (!compatible(record, config, installedDigest())) throw Error("Incompatible update");
  const root = path.dirname(process.execPath);
  const stage = await fs.promises.mkdtemp(path.join(root, ".studio-update-"));
  await download(record, config, stage);
  if (record.expires <= Date.now() / 1000) throw Error("Offer expired");
  const helper = fs.readFileSync(path.join(__dirname, "update.ps1"), "utf8");
  const command = Buffer.from(helper + "\nStart-DesktopUpdate", "utf16le").toString("base64");
  await new Promise((resolve, reject) => {
    const child = spawn(path.join(process.env.SystemRoot, "System32/WindowsPowerShell/v1.0/powershell.exe"),
      ["-NoProfile", "-NonInteractive", "-EncodedCommand", command], {
        detached: true, windowsHide: true, cwd: root, stdio: ["ignore", "pipe", "ignore"],
        env: { ...process.env, STUDIO_ROOT: root, STUDIO_STAGE: stage, STUDIO_PARENT: String(process.pid),
          STUDIO_BEFORE: record.previousSHA256, STUDIO_AFTER: record.desktopSHA256,
          STUDIO_INSTALLER: record.installerSHA256, STUDIO_PUBLISHER: config.thumbprint },
      });
    child.on("error", reject);
    child.once("close", () => reject(Error("Update verification failed")));
    let output = "";
    child.stdout.on("data", data => {
      output += data;
      if (output.includes("STAGED")) {
        child.stdout.destroy();
        child.unref();
        resolve();
      }
    });
  });
}

module.exports = { compatible, installedDigest, stageUpdate, download, runtime };
