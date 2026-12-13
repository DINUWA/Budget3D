const { verify, createPublicKey } = require("node:crypto");
const fs = require("node:fs/promises");
const path = require("node:path");

const limit = 16 * 1024;
const product = "io.budgetany.studio";
const digest = /^[a-f0-9]{64}$/i;

function versionParts(version) {
  if (typeof version !== "string" || !/^(0|[1-9]\d{0,7})(\.(0|[1-9]\d{0,7})){2}$/.test(version))
    throw Error("Invalid release version");
  return version.split(".").map(Number);
}

function newer(candidate, current) {
  const installed = versionParts(current);
  const delta = versionParts(candidate).map((part, i) => part - installed[i]);
  return (delta.find(n => n !== 0) || 0) > 0;
}

// Sign the exact decoded payload bytes. Never accept keys from the envelope.
function authenticate(raw, key, kind, now) {
  if (Buffer.byteLength(raw) > limit) throw Error("Oversized envelope");
  const { payload, signature } = JSON.parse(raw);
  if (typeof payload !== "string" || typeof signature !== "string") throw Error("Malformed envelope");
  const bytes = Buffer.from(payload, "base64");
  const sig = Buffer.from(signature, "base64");
  const publicKey = createPublicKey(key);
  if (publicKey.asymmetricKeyType !== "ed25519" || sig.length !== 64 ||
      bytes.toString("base64") !== payload || sig.toString("base64") !== signature ||
      !verify(null, bytes, publicKey, sig)) throw Error("Invalid signature");
  const record = JSON.parse(bytes.toString("utf8"));
  if (record.schema !== 1 || record.product !== product || record.kind !== kind ||
      !Number.isSafeInteger(record.issued) || record.issued < 0 || record.issued > now ||
      !Number.isSafeInteger(record.expires) || record.expires <= record.issued ||
      record.expires > 8640000000000) throw Error("Invalid claims");
  return record;
}

async function licenseStatus(directory, key, now) {
  if (!key) return { state: "preview" };
  let file;
  try {
    file = await fs.open(path.join(directory, "license.json"), "r");
    const buffer = Buffer.alloc(limit + 1);
    const { bytesRead } = await file.read(buffer);
    const record = authenticate(buffer.subarray(0, bytesRead), key, "license", now);
    return { state: record.expires <= now ? "expired" : "valid", expires: record.expires };
  } catch (error) {
    return { state: error.code === "ENOENT" ? "missing" : "invalid" };
  } finally {
    await file?.close();
  }
}

async function updateStatus(config, current, now, request = fetch) {
  if (!config.feed || !config.updateKey) return { state: "disabled" };
  const chunks = [];
  try {
    const url = new URL(config.feed);
    if (url.protocol !== "https:" || url.username || url.password) throw Error("Invalid feed");
    const response = await request(url, {
      redirect: "error", credentials: "omit", signal: AbortSignal.timeout(10000),
    });
    if (!response.ok) return { state: "unavailable" };
    let size = 0;
    for await (const chunk of response.body) {
      size += chunk.length;
      if (size > limit) return { state: "invalid" };
      chunks.push(chunk);
    }
  } catch {
    return { state: "unavailable" };
  }
  try {
    const record = authenticate(Buffer.concat(chunks), config.updateKey, "update", now);
    if (record.expires <= now || record.platform !== "win32-x64" ||
        typeof record.installerSHA256 !== "string" || !digest.test(record.installerSHA256) ||
        typeof record.archiveSHA256 !== "string" || !digest.test(record.archiveSHA256))
      return { state: "invalid" };
    return newer(record.version, current)
      ? { state: "available", version: record.version } : { state: "current" };
  } catch {
    return { state: "invalid" };
  }
}

module.exports = { licenseStatus, updateStatus };
