// Offline issuer. No private material belongs in the build tree.
const fs = require("node:fs");
const path = require("node:path");
const crypto = require("node:crypto");
const { execFileSync } = require("node:child_process");

function signRecord(key, data) {
  if (key.asymmetricKeyType !== "ed25519") throw Error("Expected Ed25519");
  const bytes = Buffer.from(JSON.stringify(data));
  return JSON.stringify({ payload: bytes.toString("base64"),
    signature: crypto.sign(null, bytes, key).toString("base64") });
}

function digest(file) {
  return crypto.createHash("sha256").update(fs.readFileSync(file)).digest("hex");
}

function outsideProject(file) {
  const relative = path.relative(path.resolve(__dirname, ".."), fs.realpathSync(file));
  if (!path.isAbsolute(relative) && !relative.startsWith(".." + path.sep))
    throw Error("Keep publisher secrets outside the repository");
}

function issue([kind, privateFile, output, expiry, ...args]) {
  if (kind === "keys") {
    outsideProject(privateFile);
    const dir = fs.mkdtempSync(path.join(privateFile, "studio-keys-"));
    for (const purpose of ["license", "update"]) {
      const pair = crypto.generateKeyPairSync("ed25519");
      for (const [type, key] of [["pkcs8", pair.privateKey], ["spki", pair.publicKey]]) {
        fs.writeFileSync(path.join(dir, purpose + "-" + type + ".pem"),
          key.export({ type, format: "pem" }), { mode: 0o600, flag: "wx" });
      }
    }
    console.log(dir);
    return;
  }
  if (kind === "config") {
    const [feed, thumbprint, mode] = args;
    const url = new URL(feed);
    if (url.protocol !== "https:" || url.username || url.password || url.search || url.hash ||
        !/^[a-f0-9]{40}$/i.test(thumbprint) || !["required", "optional"].includes(mode))
      throw Error("Expected HTTPS feed, publisher thumbprint and required or optional mode");
    const publicKey = file => {
      const key = crypto.createPublicKey(fs.readFileSync(file));
      if (key.asymmetricKeyType !== "ed25519") throw Error("Expected Ed25519");
      return key.export({ type: "spki", format: "pem" });
    };
    const licenseKey = publicKey(privateFile);
    const updateKey = publicKey(expiry);
    if (licenseKey === updateKey) throw Error("Use separate signing keys");
    fs.writeFileSync(output, JSON.stringify({ licenseKey, updateKey, feed, thumbprint,
      requireLicense: mode === "required" }, null, 2), { flag: "wx" });
    return;
  }
  outsideProject(privateFile);
  const key = crypto.createPrivateKey(fs.readFileSync(privateFile));
  const issued = Math.floor(Date.now() / 1000);
  const expires = Math.floor(Date.parse(expiry) / 1000);
  if (!expiry.endsWith("Z") || !(expires > issued)) throw Error("Provide a future UTC expiry");
  const record = { schema: 1, product: "io.budgetany.studio", kind, issued, expires };
  if (kind === "license") {
    record.id = crypto.randomUUID();
  } else if (kind === "update") {
    const [stage, thumbprint, previous, next] = args;
    if (!/^[a-f0-9]{40}$/i.test(thumbprint)) throw Error("Invalid publisher");
    const report = JSON.parse(execFileSync("powershell.exe", ["-NoProfile", "-NonInteractive",
      "-Command", "& $env:CHECK -Stage $env:STAGE -PublisherThumbprint $env:PIN | ConvertTo-Json -Compress"],
      { encoding: "utf8", windowsHide: true, env: { ...process.env,
        CHECK: path.join(__dirname, "check_release.ps1"), STAGE: stage, PIN: thumbprint } }));
    if (report.Mode !== "Release" || report.Signature !== "Valid" || !report.TimestampPresent)
      throw Error("Expected a signed release");
    const asar = require(path.resolve(__dirname, "../frontend/node_modules/@electron/asar"));
    const pkg = JSON.parse(asar.extractFile(next, "package.json").toString());
    const config = JSON.parse(asar.extractFile(next, "electron/publisher.json").toString());
    if (pkg.name !== "budget3d-studio" || !/^\d+\.\d+\.\d+$/.test(pkg.version) ||
        config.thumbprint?.toLowerCase() !== thumbprint.toLowerCase() ||
        !crypto.createPublicKey(key).equals(crypto.createPublicKey(config.updateKey)))
      throw Error("Next app publisher configuration mismatch");
    Object.assign(record, { platform: "win32-x64", version: pkg.version,
      installerSHA256: report.InstallerSHA256, archiveSHA256: report.ArchiveSHA256 });
    if (previous !== "full") {
      Object.assign(record, { mode: "desktop-v1", previousSHA256: digest(previous), desktopSHA256: digest(next) });
    }
  } else throw Error("Expected keys, config, license or update");
  fs.writeFileSync(output, signRecord(key, record), { flag: "wx" });
}

if (require.main === module) issue(process.argv.slice(2));
module.exports = { issue, signRecord };
