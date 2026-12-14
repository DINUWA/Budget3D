const test = require("node:test");
const assert = require("node:assert/strict");
const { generateKeyPairSync, sign } = require("node:crypto");
const fs = require("node:fs/promises");
const os = require("node:os");
const path = require("node:path");
const { licenseStatus, updateStatus } = require("../electron/distribution.cjs");

const issuer = generateKeyPairSync("ed25519");
const key = issuer.publicKey.export({ type: "spki", format: "pem" });
const now = 100;
const claims = { schema: 1, product: "io.budgetany.studio", issued: 90, expires: 110 };
const release = { ...claims, kind: "update", version: "0.10.0", platform: "win32-x64",
  installerSHA256: "a".repeat(64), archiveSHA256: "b".repeat(64) };
const config = { feed: "https://example.invalid/latest", updateKey: key };
function envelope(data, signer = issuer) {
  const bytes = Buffer.from(JSON.stringify(data));
  return JSON.stringify({ payload: bytes.toString("base64"),
    signature: sign(null, bytes, signer.privateKey).toString("base64") });
}

test("unconfigured preview works offline", async () => {
  assert.equal((await licenseStatus("", null, now)).state, "preview");
  let calls = 0;
  assert.equal((await updateStatus({}, "0.1.0", now, () => calls++)).state, "disabled");
  assert.equal(calls, 0);
});

test("license verification checks issuer, contents, scope and dates", async t => {
  const dir = await fs.mkdtemp(path.join(os.tmpdir(), "budget3d-license-"));
  t.after(() => fs.rm(dir, { recursive: true, force: true }));
  const file = path.join(dir, "license.json");
  const check = () => licenseStatus(dir, key, now);
  const license = { ...claims, kind: "license" };
  assert.equal((await check()).state, "missing");
  await fs.writeFile(file, envelope(license));
  assert.deepEqual(await check(), { state: "valid", expires: 110 });
  assert.equal((await licenseStatus(dir, key, 110)).state, "expired");
  const tampered = JSON.parse(envelope(license));
  tampered.payload = JSON.parse(envelope({ ...license, expires: 1000 })).payload;
  for (const raw of [JSON.stringify(tampered), envelope(license, generateKeyPairSync("ed25519")),
    envelope(release), envelope({ ...license, issued: 101 }), envelope({ ...license, product: "other" }),
    "{}", "x".repeat(17000)]) {
    await fs.writeFile(file, raw);
    assert.equal((await check()).state, "invalid");
  }
});

test("signed Windows feed compares versions numerically and rejects malformed records", async () => {
  const check = data => updateStatus(config, "0.9.0", now, async () => new Response(envelope(data)));
  assert.deepEqual(await check(release), { state: "available", version: "0.10.0" });
  for (const version of ["0.9.0", "0.8.12"]) {
    assert.equal((await check({ ...release, version })).state, "current");
  }
  for (const patch of [{ expires: 100 }, { platform: "linux" }, { version: "latest" },
    { installerSHA256: "bad" }, { archiveSHA256: "" }, { kind: "license" }]) {
    assert.equal((await check({ ...release, ...patch })).state, "invalid");
  }
});

test("no HTTP, redirects, oversized feeds or network errors can offer updates", async () => {
  let calls = 0;
  const response = await updateStatus({ ...config, feed: "http://example.invalid" },
    "0.1.0", now, () => calls++);
  assert.equal(calls, 0);
  assert.equal(response.state, "unavailable");
  let options;
  const big = await updateStatus(config, "0.1.0", now, async (_, init) => {
    options = init;
    return new Response(" ".repeat(17000) + envelope(release));
  });
  assert.equal(options.redirect, "error");
  assert.equal(options.credentials, "omit");
  assert.equal(big.state, "invalid");
  const offline = await updateStatus(config, "0.1.0", now, async () => { throw Error("offline"); });
  assert.equal(offline.state, "unavailable");
});
