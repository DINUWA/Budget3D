const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs/promises");
const os = require("node:os");
const path = require("node:path");
const crypto = require("node:crypto");
const { issue } = require("../../scripts/publisher.cjs");
const { activate, licenseStatus } = require("../electron/distribution.cjs");
const { compatible, download, runtime } = require("../electron/updater.cjs");

async function temporary(t) {
  const dir = await fs.mkdtemp(path.join(os.tmpdir(), "budget3d-test-"));
  t.after(() => fs.rm(dir, { recursive: true, force: true }));
  return dir;
}

test("offline issue, activate, renew and preserve on failed import", async t => {
  const dir = await temporary(t);
  const keys = crypto.generateKeyPairSync("ed25519");
  const secret = path.join(dir, "test.pem");
  await fs.writeFile(secret, keys.privateKey.export({ type: "pkcs8", format: "pem" }));
  const key = keys.publicKey.export({ type: "spki", format: "pem" });
  const now = Math.floor(Date.now() / 1000);
  const files = [3600, 7200].map(seconds => {
    const file = path.join(dir, seconds + ".json");
    issue(["license", secret, file, new Date((now + seconds) * 1000).toISOString()]);
    return file;
  });
  for (const file of files) await activate(dir, file, key, now + 5);
  await assert.rejects(activate(dir, files[0], key, now + 5));
  await assert.rejects(activate(dir, files[1], key, now + 7200));
  await assert.rejects(activate(dir, secret, key, now + 5));
  assert.deepEqual(await licenseStatus(dir, key, now + 5), { state: "valid", expires: now + 7200 });
});

test("publisher config includes distinct public keys only", async t => {
  const dir = await temporary(t);
  const files = [];
  for (const purpose of ["license", "update"]) {
    const file = path.join(dir, purpose + ".pem");
    const keys = crypto.generateKeyPairSync("ed25519");
    await fs.writeFile(file, keys.publicKey.export({ type: "spki", format: "pem" }));
    files.push(file);
  }
  const output = path.join(dir, "publisher.json");
  const args = [config.feed, config.thumbprint, "required"];
  assert.throws(() => issue(["config", files[0], output, files[0], ...args]));
  issue(["config", files[0], output, files[1], ...args]);
  const raw = await fs.readFile(output, "utf8");
  assert.ok(!raw.includes("PRIVATE"));
  assert.equal(JSON.parse(raw).requireLicense, true);
});

const config = { feed: "https://example.invalid/release/latest.json", thumbprint: "c".repeat(40) };
const before = "a".repeat(64);
const record = { version: "0.2.0", mode: "desktop-v1", previousSHA256: before,
  desktopSHA256: "b".repeat(64), archiveSHA256: runtime,
  installerSHA256: crypto.createHash("sha256").update("test").digest("hex") };

test("only compatible desktop releases qualify for automatic installation", () => {
  assert.ok(compatible(record, config, before));
  assert.ok(!compatible(record, config, "wrong"));
  assert.ok(!compatible(record, {}, before));
  assert.ok(!compatible({ ...record, archiveSHA256: "0".repeat(64) }, config, before));
  assert.ok(!compatible({ ...record, mode: "full" }, config, before));
});

test("download pins origin, verifies bytes and refuses overwrite", async t => {
  const dir = await temporary(t);
  const serve = async (url, opts) => {
    assert.equal(url.href, "https://example.invalid/release/0.2.0/Budget3D-Preview.exe");
    assert.equal(opts.redirect, "error");
    return new Response("test");
  };
  await download(record, config, dir, serve);
  await assert.rejects(download(record, config, dir, serve));
  assert.equal(await fs.readFile(path.join(dir, "Budget3D-Preview.exe"), "utf8"), "test");
  const other = await temporary(t);
  await assert.rejects(download(record, config, other, async () => new Response("bad")), /digest/);
  assert.deepEqual(await fs.readdir(other), []);
  await assert.rejects(download(record, config, other, async () => new Response(null, { status: 503 })));
  const interrupted = new ReadableStream({
    start(controller) { controller.enqueue(Buffer.from("te")); controller.error(Error("disconnected")); },
  });
  await assert.rejects(download(record, config, other, async () => new Response(interrupted)));
  assert.deepEqual(await fs.readdir(other), []);
  await download(record, config, other, serve);
});
