const test = require("node:test");
const assert = require("node:assert/strict");
const path = require("node:path");
const fs = require("node:fs");
const os = require("node:os");
const dataDirectory = require("../electron/storage.cjs");

test("new install, existing Phase 1 data and explicit override", () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "studio-storage-"));
  const env = { LOCALAPPDATA: root };
  assert.equal(dataDirectory(root, env), path.join(root, "Budget3D Studio", "Data"));
  const old = path.join(root, "outputs");
  fs.mkdirSync(old);
  fs.writeFileSync(path.join(old, "old.ply"), "test");
  assert.equal(dataDirectory(root, env), "");
  assert.equal(dataDirectory(root, { ...env, BUDGET3D_DATA_DIR: root }), root);
  fs.unlinkSync(path.join(old, "old.ply"));
  fs.rmdirSync(old);
  fs.rmdirSync(root);
});
